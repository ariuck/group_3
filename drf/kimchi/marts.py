"""STEP 09 Data Mart 집계 — 운영 DB(원본) → Mart 4개.

Mart 는 DB 테이블이 아니라 집계 결과(CSV)다. FK 대신 '한 줄 기준(Grain)' 컬럼 조합이 키다.
  mart_shift       : 날짜 + 교대 + 검사 종류
  mart_defect_type : 날짜 + 교대 + 클래스
  mart_device      : 날짜 + 교대 + 장치
  mart_model       : 날짜 + 모델(model_key) + 버전

시간 기준 (KST): DAY 08~16, NIGHT 16~24, OFF_SHIFT 00~08
  - Event(결과)는 captured_at(촬영 시각), Job(요청)은 created_at(요청 시각)으로 나눈다.
비율은 저장하지 않고 건수만 저장한다 (하루·한 달 통계는 합산으로 만든다).
"""

import csv
from collections import defaultdict
from pathlib import Path

from django.utils import timezone

from .models import NG_THRESHOLD, DetectionResult, InferenceEvent, InspectionJob, MartSnapshot


def shift_of(dt):
    """aware datetime → (KST 날짜, 교대)."""
    local = timezone.localtime(dt)
    if 8 <= local.hour < 16:
        shift = "DAY"
    elif local.hour >= 16:
        shift = "NIGHT"
    else:
        shift = "OFF_SHIFT"
    return local.date(), shift


def _decision_counts():
    return {"ok_count": 0, "ng_count": 0, "unknown_count": 0, "event_count": 0}


def _add_decision(row, decision):
    row[{"OK": "ok_count", "NG": "ng_count", "UNKNOWN": "unknown_count"}[decision]] += 1
    row["event_count"] += 1


def build_marts():
    """원본 테이블을 읽어 Mart 4개(list[dict])와 요약(KPI)을 만든다."""
    shift_rows = defaultdict(lambda: {**_decision_counts(), "job_count": 0, "failed_job_count": 0})
    device_rows = defaultdict(_decision_counts)
    model_rows = defaultdict(lambda: {"event_count": 0, "ai_http_ms_sum": 0, "ai_http_ms_n": 0})
    defect_rows = defaultdict(int)

    events = InferenceEvent.objects.select_related("device", "ai_model", "job")
    for ev in events:
        day, shift = shift_of(ev.captured_at)
        _add_decision(shift_rows[(day, shift, ev.task)], ev.decision)
        _add_decision(device_rows[(day, shift, ev.device.device_id)], ev.decision)

        key = (ev.ai_model.model_key, ev.ai_model.version) if ev.ai_model else ("unknown", "unknown")
        m = model_rows[(day, *key)]
        m["event_count"] += 1
        ai_http = (ev.job.durations_ms or {}).get("ai_http") if ev.job else None
        if ai_http is not None:
            m["ai_http_ms_sum"] += ai_http
            m["ai_http_ms_n"] += 1

    for job in InspectionJob.objects.all():
        day, shift = shift_of(job.created_at)
        row = shift_rows[(day, shift, job.task)]
        row["job_count"] += 1
        if job.status == InspectionJob.Status.FAILED:
            row["failed_job_count"] += 1

    confirmed = DetectionResult.objects.select_related("inference_event").filter(
        detection_class__is_defect=True,
        detection_class__is_enabled=True,
        confidence__gte=NG_THRESHOLD,
    )
    for det in confirmed:
        day, shift = shift_of(det.inference_event.captured_at)
        defect_rows[(day, shift, det.detection_class_id)] += 1

    marts = {
        "mart_shift": [
            {"date": d, "shift": s, "task": t, **v} for (d, s, t), v in sorted(shift_rows.items())
        ],
        "mart_defect_type": [
            {"date": d, "shift": s, "class_id": c, "detection_count": n}
            for (d, s, c), n in sorted(defect_rows.items())
        ],
        "mart_device": [
            {"date": d, "shift": s, "device_id": dev, **v} for (d, s, dev), v in sorted(device_rows.items())
        ],
        "mart_model": [
            {"date": d, "model_key": k, "version": ver, **v} for (d, k, ver), v in sorted(model_rows.items())
        ],
    }
    return marts, summarize(marts)


def summarize(marts):
    """대시보드 요약 KPI (Mart 합산으로 계산 → 원본과 합계가 같아야 함)."""
    tot = defaultdict(int)
    for row in marts["mart_shift"]:
        for k in ("ok_count", "ng_count", "unknown_count", "event_count", "job_count", "failed_job_count"):
            tot[k] += row[k]
    http_sum = sum(r["ai_http_ms_sum"] for r in marts["mart_model"])
    http_n = sum(r["ai_http_ms_n"] for r in marts["mart_model"])

    def pct(a, b):
        return round(a / b * 100, 2) if b else None

    return {
        "job_count": tot["job_count"],
        "event_count": tot["event_count"],
        "job_failure_rate": pct(tot["failed_job_count"], tot["job_count"]),
        "ng_rate": pct(tot["ng_count"], tot["ok_count"] + tot["ng_count"]),
        "unknown_rate": pct(tot["unknown_count"], tot["event_count"]),
        "confirmed_defect_count": sum(r["detection_count"] for r in marts["mart_defect_type"]),
        "avg_ai_http_ms": round(http_sum / http_n, 1) if http_n else None,
    }


def write_marts(output_dir):
    """Mart 4개를 CSV 로 쓰고 MartSnapshot 1줄을 남긴다 (D2)."""
    marts, summary = build_marts()
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in marts.items():
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            if rows:
                writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
    snapshot = MartSnapshot.objects.create(
        source_count=summary["event_count"], output_dir=str(out), summary=summary
    )
    return snapshot, marts
