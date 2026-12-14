"""STEP 09 Lakehouse · Data Mart 생성 (D-01 POST /api/v1/marts/refresh/).

    운영 DB(PostgreSQL)
      └─① Bronze  ORM 으로 원본 추출 → bronze_events.jsonl · bronze_jobs.jsonl · bronze_detections.jsonl
         └─② Silver  Bronze 파일을 다시 읽어 정제 (KST 날짜 · 교대, 자료형, 중복 제거) → silver_*.parquet
            └─③ Gold  Silver 파일을 읽어 집계 → mart_shift · mart_defect_type · mart_device · mart_model (.parquet)
                                                + gold_summary.json
               └─④ 기록  정합성 검증 통과 시 MartSnapshot 1행 (generated_at · source_count · output_dir · summary)

단계마다 앞 단계 '파일'을 읽으므로 Bronze 만 남아 있어도 Silver · Gold 를 다시 만들 수 있다.

집계 기준 (STEP 05-2 Data Mart 설계서 · STEP 03 KPI)
- 판정은 AI 판정 decision 기준 (final_decision 은 KPI-11 용, 여기서는 쓰지 않음)
- 결과의 날짜 · 교대 = Event.captured_at (KST), 작업 실패의 날짜 · 교대 = Job.created_at (KST)
- 장치는 Event → Job → Device 로 찾는다 (Event 에 장치 FK 없음)
- 확정 이물 = conf ≥ 판정 당시 규칙 ng_threshold AND is_defect AND is_enabled
- 분모가 0 인 비율은 None (API 에서 null → 화면 N/A)
- 시험용 장치(TEST-CAM*)의 Job · Event · 검출은 Silver 에서 뺀다 (Bronze 는 원본 그대로)
- KPI-11 판정 정정률 · KPI-12 NG 조치율은 Silver 의 final_decision · action_type 으로 D-03 에서 계산한다
"""
import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import DetectionClass, DetectionResult, InferenceEvent, InspectionJob, MartSnapshot
from .shifts import KST, SHIFT_ORDER, TEST_DEVICE_PREFIX

MART_NAMES = ["mart_shift", "mart_defect_type", "mart_device", "mart_model"]

EVENT_COLS = [
    "id", "event_id", "job_id", "task", "decision", "final_decision", "action_type", "confidence", "captured_at",
    "device_code", "line_name", "model_key", "model_version", "rule_version", "ng_threshold",
    "ai_http_ms", "inference_ms",
]
JOB_COLS = ["id", "task", "status", "created_at", "device_code", "line_name", "retry_of", "error_message"]
DET_COLS = ["id", "inference_event_id", "class_id", "confidence", "class_name", "class_label_ko",
            "is_defect", "is_enabled"]


class MartValidationError(Exception):
    """운영 DB 건수와 Mart 합계가 맞지 않을 때."""


# ───────────────────────── ① Bronze ─────────────────────────


def _jsonl(path: Path, rows):
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
            n += 1
    return n


def extract_bronze(out: Path) -> dict:
    """운영 DB → 원본 그대로(JSONL). 장치 · 모델 정보도 함께 꺼낸다 (device_id · ai_model_id 누락 주의)."""
    events = (
        InferenceEvent.objects.order_by("id")
        .values(
            "id", "event_id", "job_id", "task", "decision", "final_decision", "action_type", "confidence",
            "captured_at", "recorded_at", "details",
            "job__device__device_id", "job__device__line_name", "job__durations_ms",
            "ai_model__model_key", "ai_model__version",
            "decision_rule__version", "decision_rule__ng_threshold",
        )
        .iterator()
    )
    jobs = (
        InspectionJob.objects.order_by("created_at")
        .values("id", "task", "status", "created_at", "device__device_id", "device__line_name",
                "retry_of", "error_message", "durations_ms")
        .iterator()
    )
    dets = (
        DetectionResult.objects.order_by("id")
        .values("id", "inference_event_id", "detection_class_id", "confidence")
        .iterator()
    )
    classes = list(DetectionClass.objects.order_by("class_id").values())
    counts = {
        "events": _jsonl(out / "bronze_events.jsonl", events),
        "jobs": _jsonl(out / "bronze_jobs.jsonl", jobs),
        "detections": _jsonl(out / "bronze_detections.jsonl", dets),
        "classes": _jsonl(out / "bronze_classes.jsonl", classes),
    }
    return counts


# ───────────────────────── ② Silver ─────────────────────────


def _read_jsonl(path: Path) -> pd.DataFrame:
    if path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_json(path, lines=True, dtype=False)


def _kst_date_shift(series: pd.Series):
    ts = pd.to_datetime(series, utc=True, format="ISO8601")
    local = ts.dt.tz_convert(KST)
    hour = local.dt.hour
    shift = pd.Series("OFF_SHIFT", index=series.index)
    shift[(hour >= 8) & (hour < 16)] = "DAY"
    shift[hour >= 16] = "NIGHT"
    return ts, local.dt.date, shift


def _json_num(series: pd.Series, key: str) -> pd.Series:
    return pd.to_numeric(series.map(lambda d: d.get(key) if isinstance(d, dict) else None), errors="coerce")


def build_silver(out: Path) -> dict:
    """Bronze 파일 → 정제(Parquet). 컬럼 이름을 분석용으로 정리하고 KST 날짜 · 교대를 붙인다."""
    ev = _read_jsonl(out / "bronze_events.jsonl")
    n_ev_raw = len(ev)
    if ev.empty:
        ev = pd.DataFrame(columns=EVENT_COLS + ["date", "shift"])
    else:
        ev = ev.drop_duplicates("event_id", keep="last")
        ev = ev[~ev["job__device__device_id"].str.startswith(TEST_DEVICE_PREFIX)]
        ev["captured_at"], ev["date"], ev["shift"] = _kst_date_shift(ev["captured_at"])
        ev = ev.rename(columns={
            "job__device__device_id": "device_code", "job__device__line_name": "line_name",
            "ai_model__model_key": "model_key", "ai_model__version": "model_version",
            "decision_rule__version": "rule_version", "decision_rule__ng_threshold": "ng_threshold",
        })
        ev["model_key"] = ev["model_key"].fillna("unknown")
        ev["model_version"] = ev["model_version"].fillna("unknown")
        ev["ai_http_ms"] = _json_num(ev["job__durations_ms"], "ai_http")
        ev["inference_ms"] = _json_num(ev["details"], "inference_ms")
        ev["confidence"] = pd.to_numeric(ev["confidence"], errors="coerce")
        ev["ng_threshold"] = ev["ng_threshold"].astype(float)
        ev = ev[EVENT_COLS + ["date", "shift"]]

    jobs = _read_jsonl(out / "bronze_jobs.jsonl")
    n_job_raw = len(jobs)
    if jobs.empty:
        jobs = pd.DataFrame(columns=JOB_COLS + ["date", "shift"])
    else:
        jobs = jobs.drop_duplicates("id", keep="last")
        jobs = jobs[~jobs["device__device_id"].str.startswith(TEST_DEVICE_PREFIX)]
        jobs["created_at"], jobs["date"], jobs["shift"] = _kst_date_shift(jobs["created_at"])
        jobs = jobs.rename(columns={"device__device_id": "device_code", "device__line_name": "line_name"})
        jobs = jobs[JOB_COLS + ["date", "shift"]]

    dets = _read_jsonl(out / "bronze_detections.jsonl")
    classes = _read_jsonl(out / "bronze_classes.jsonl")
    if not dets.empty:
        dets = dets[dets["inference_event_id"].isin(set(ev["id"]))]
    if dets.empty:
        dets = pd.DataFrame(columns=DET_COLS)
    else:
        dets = dets.rename(columns={"detection_class_id": "class_id"}).merge(
            classes[["class_id", "class_name", "class_label_ko", "is_defect", "is_enabled"]],
            on="class_id", how="left",
        )[DET_COLS]

    excluded = {"events": n_ev_raw - len(ev), "jobs": n_job_raw - len(jobs)}
    for name, df in [("silver_events", ev), ("silver_jobs", jobs), ("silver_detections", dets)]:
        df.to_parquet(out / f"{name}.parquet", index=False)
    return {"events": len(ev), "jobs": len(jobs), "detections": len(dets), "excluded_test": excluded}


# ───────────────────────── ③ Gold (Data Mart) ─────────────────────────


def _rate(num, den):
    return None if not den else round(num / den * 100, 1)


def _counts_by_decision(ev: pd.DataFrame, keys: list) -> pd.DataFrame:
    if ev.empty:
        return pd.DataFrame(columns=keys + ["ok_count", "ng_count", "unknown_count", "total_count"])
    g = (
        ev.assign(n=1).pivot_table(index=keys, columns="decision", values="n", aggfunc="sum", fill_value=0)
        .reindex(columns=["OK", "NG", "UNKNOWN"], fill_value=0)
        .rename(columns={"OK": "ok_count", "NG": "ng_count", "UNKNOWN": "unknown_count"})
        .reset_index()
    )
    g.columns.name = None
    g["total_count"] = g["ok_count"] + g["ng_count"] + g["unknown_count"]
    return g


def build_gold(out: Path) -> dict:
    ev = pd.read_parquet(out / "silver_events.parquet")
    jobs = pd.read_parquet(out / "silver_jobs.parquet")
    dets = pd.read_parquet(out / "silver_detections.parquet")
    int_cols = ["ok_count", "ng_count", "unknown_count", "total_count", "finished_job_count", "failed_job_count"]

    # mart_shift — 날짜 + 교대 + 검사 종류 (KPI-01 ~ 07)
    res = _counts_by_decision(ev, ["date", "shift", "task"])
    if jobs.empty:
        jb = pd.DataFrame(columns=["date", "shift", "task", "finished_job_count", "failed_job_count"])
    else:
        jb = (
            jobs.assign(
                finished=jobs["status"].isin(["SUCCESS", "FAILED"]).astype(int),
                failed=(jobs["status"] == "FAILED").astype(int),
            )
            .groupby(["date", "shift", "task"], as_index=False)[["finished", "failed"]].sum()
            .rename(columns={"finished": "finished_job_count", "failed": "failed_job_count"})
        )
    ms = res.merge(jb, on=["date", "shift", "task"], how="outer")
    for c in int_cols:
        ms[c] = ms[c].fillna(0).astype(int)
    ms["ng_rate_pct"] = [_rate(n, o + n) for o, n in zip(ms["ok_count"], ms["ng_count"])]
    ms["job_fail_rate_pct"] = [_rate(f, t) for f, t in zip(ms["failed_job_count"], ms["finished_job_count"])]
    ms["_s"] = ms["shift"].map(SHIFT_ORDER.index)
    ms = ms.sort_values(["date", "_s", "task"]).drop(columns="_s").reset_index(drop=True)

    # mart_defect_type — 날짜 + 교대 + 클래스, 확정 이물만 (대시보드 차트 2)
    if dets.empty or ev.empty:
        mdt = pd.DataFrame(columns=["date", "shift", "class_id", "class_name", "class_label_ko", "detection_count"])
    else:
        d = dets.merge(ev[["id", "date", "shift", "ng_threshold"]], left_on="inference_event_id", right_on="id",
                       suffixes=("", "_ev"))
        d = d[(d["confidence"] >= d["ng_threshold"]) & d["is_defect"].astype(bool) & d["is_enabled"].astype(bool)]
        mdt = (
            d.groupby(["date", "shift", "class_id", "class_name", "class_label_ko"], as_index=False)
            .size().rename(columns={"size": "detection_count"})
        )
    # mart_device — 날짜 + 교대 + 장치 (KPI-09)
    mdev = _counts_by_decision(ev, ["date", "shift", "device_code", "line_name"])
    mdev = mdev.rename(columns={"device_code": "device_id"}).drop(columns=["ok_count"], errors="ignore")

    # mart_model — 날짜 + 모델 버전 (KPI-08 · 10)
    if ev.empty:
        mm = pd.DataFrame(columns=["date", "model_key", "model_version", "event_count", "sum_ai_http_ms",
                                   "ai_http_count", "avg_ai_http_ms", "sum_inference_ms", "inference_count",
                                   "avg_inference_ms"])
    else:
        mm = ev.groupby(["date", "model_key", "model_version"], as_index=False).agg(
            event_count=("id", "size"),
            sum_ai_http_ms=("ai_http_ms", "sum"), ai_http_count=("ai_http_ms", "count"),
            sum_inference_ms=("inference_ms", "sum"), inference_count=("inference_ms", "count"),
        )
        mm["avg_ai_http_ms"] = [None if not c else round(s / c, 1) for s, c in zip(mm["sum_ai_http_ms"], mm["ai_http_count"])]
        mm["avg_inference_ms"] = [None if not c else round(s / c, 1) for s, c in zip(mm["sum_inference_ms"], mm["inference_count"])]

    marts = {"mart_shift": ms, "mart_defect_type": mdt, "mart_device": mdev, "mart_model": mm}
    for name, df in marts.items():
        df.to_parquet(out / f"{name}.parquet", index=False)

    tot = {c: int(ms[c].sum()) for c in int_cols}
    dates = sorted(ev["date"].unique()) if not ev.empty else []
    summary = {
        "range": {"from": str(dates[0]) if dates else None, "to": str(dates[-1]) if dates else None},
        "totals": {
            "total": tot["total_count"], "ok": tot["ok_count"], "ng": tot["ng_count"],
            "unknown": tot["unknown_count"],
            "ng_rate_pct": _rate(tot["ng_count"], tot["ok_count"] + tot["ng_count"]),
            "unknown_rate_pct": _rate(tot["unknown_count"], tot["total_count"]),
            "finished_job_count": tot["finished_job_count"], "failed_job_count": tot["failed_job_count"],
            "job_fail_rate_pct": _rate(tot["failed_job_count"], tot["finished_job_count"]),
        },
        "rows": {k: len(v) for k, v in marts.items()},
        "checks": {
            "silver_event_count": len(ev),
            "mart_shift_total": tot["total_count"],
            "mart_device_total": int(mdev["total_count"].sum()) if len(mdev) else 0,
            "mart_model_total": int(mm["event_count"].sum()) if len(mm) else 0,
            "silver_job_count": len(jobs),
        },
    }
    (out / "gold_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


# ───────────────────────── ④ 검증 · 기록 ─────────────────────────


def validate(bronze: dict, silver: dict, summary: dict):
    """Bronze − 시험 장치 = Silver = 각 Mart 합계 인지 확인한다."""
    c = summary["checks"]
    problems = []
    n_events = bronze["events"] - silver["excluded_test"]["events"]
    n_jobs = bronze["jobs"] - silver["excluded_test"]["jobs"]
    if not (n_events == c["silver_event_count"] == c["mart_shift_total"]
            == c["mart_device_total"] == c["mart_model_total"]):
        problems.append(
            f"Event 수 불일치: Bronze(시험 장치 제외) {n_events} · Silver {c['silver_event_count']} · "
            f"mart_shift {c['mart_shift_total']} · mart_device {c['mart_device_total']} · "
            f"mart_model {c['mart_model_total']}"
        )
    t = summary["totals"]
    if t["ok"] + t["ng"] + t["unknown"] != t["total"]:
        problems.append("OK + NG + 판정보류 ≠ 전체")
    if c["silver_job_count"] != n_jobs:
        problems.append(f"Job 수 불일치: Bronze(시험 장치 제외) {n_jobs} · Silver {c['silver_job_count']}")
    if problems:
        raise MartValidationError(" / ".join(problems))


def lakehouse_root() -> Path:
    return Path(getattr(settings, "LAKEHOUSE_DIR", settings.BASE_DIR / "lakehouse"))


def refresh_marts() -> MartSnapshot:
    """D-01: Bronze → Silver → Gold → 검증 → MartSnapshot 1행."""
    started = timezone.now()
    out = lakehouse_root() / started.astimezone(KST).strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True, exist_ok=False)

    # 추출 중에 새 결과가 들어와도 검증은 층(Bronze→Silver→Gold)끼리 같은 파일을 비교하므로 어긋나지 않는다
    with transaction.atomic():
        bronze = extract_bronze(out)
    silver = build_silver(out)
    summary = build_gold(out)
    validate(bronze, silver, summary)

    summary["layers"] = {"bronze": bronze, "silver": silver}
    summary["files"] = sorted(p.name for p in out.iterdir())
    summary["elapsed_ms"] = round((timezone.now() - started).total_seconds() * 1000, 1)
    clear_mart_cache()
    return MartSnapshot.objects.create(
        source_count=silver["events"],
        output_dir=str(out.relative_to(settings.BASE_DIR)) if out.is_relative_to(settings.BASE_DIR) else str(out),
        summary=summary,
    )


def snapshot_dir(snapshot: MartSnapshot) -> Path:
    p = Path(snapshot.output_dir)
    return p if p.is_absolute() else settings.BASE_DIR / p


@lru_cache(maxsize=32)
def _read_parquet_cached(path_str: str, columns: tuple[str, ...] | None) -> pd.DataFrame:
    df = pd.read_parquet(path_str, columns=list(columns) if columns else None)
    if "date" in df.columns and len(df):
        df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def clear_mart_cache() -> None:
    """스냅샷 Parquet 읽기 캐시를 비운다 (새 스냅샷 생성 시 이전 스냅샷 메모리 정리)."""
    _read_parquet_cached.cache_clear()


def read_mart(snapshot: MartSnapshot, name: str, columns=None) -> pd.DataFrame:
    """Gold Mart 4개 또는 silver_events 를 읽는다 (date 는 datetime.date 로).

    스냅샷 폴더(output_dir)는 refresh_marts() 가 매번 새로 만들므로 불변이다.
    같은 스냅샷 · 파일 · 열 조합은 메모리 캐시에서 바로 꺼내 디스크 재읽기를 줄인다.
    columns: 필요한 열만 읽는다 (Parquet 은 열 단위 저장이라 안 읽은 열은 디스크에서 꺼내지 않는다).
    """
    if name not in MART_NAMES + ["silver_events"]:
        raise ValueError(name)
    path_str = str((snapshot_dir(snapshot) / f"{name}.parquet").resolve())
    cols_key = tuple(columns) if columns else None
    return _read_parquet_cached(path_str, cols_key).copy(deep=False)


def parse_date(s):
    return datetime.strptime(s, "%Y-%m-%d").date() if s else None
