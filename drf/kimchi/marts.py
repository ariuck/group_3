"""STEP 09 Lakehouse(Bronze·Silver·Gold) & Data Mart 집계 (v1.1).

운영 DB(원본) → Bronze(JSONL 원본) → Silver(CSV 정제) → Gold(Mart 4개 + summary JSON) → MartSnapshot.
  mart_shift       : 날짜(KST) + 교대 + 검사 종류
  mart_defect_type : 날짜(KST) + 교대 + 클래스 (0~3, 5, 6 확정 이물)
  mart_device      : 날짜(KST) + 교대 + 장치 (Job 경유 조회)
  mart_model       : 날짜(KST) + 모델(model_key) + 버전

시간 기준 (KST): DAY 08~16, NIGHT 16~24, OFF_SHIFT 00~08
  - Event(결과)는 captured_at, Job(요청)은 created_at 기준으로 나눈다.
  - KPI-01~06은 AI 원판정(decision) 기준, 사람 정정은 KPI-11(review_correction_rate)로 분리한다.
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

from django.db.models import F
from django.utils import timezone

from .models import DetectionResult, InferenceEvent, InspectionJob, MartSnapshot

TEST_DEVICE_PREFIX = "TEST-CAM"

MART_FIELDNAMES = {
    "mart_shift": [
        "date", "shift", "task",
        "ok_count", "ng_count", "unknown_count", "event_count",
        "finished_job_count", "failed_job_count",
    ],
    "mart_defect_type": [
        "date", "shift", "class_id", "class_name", "class_label_ko", "detection_count",
    ],
    "mart_device": [
        "date", "shift", "device_id", "line_name",
        "event_count", "ok_count", "ng_count", "unknown_count",
    ],
    "mart_model": [
        "date", "model_key", "model_version", "event_count",
        "ai_http_ms_sum", "ai_http_ms_n", "avg_ai_http_ms",
        "inference_ms_sum", "inference_ms_n", "avg_inference_ms",
    ],
}

SILVER_EVENT_FIELDNAMES = [
    "date", "shift", "event_id", "job_id", "device_id", "line_name",
    "model_key", "model_version", "decision", "final_decision",
    "action_type", "confidence", "ai_http_ms", "inference_ms",
]

SILVER_DETECTION_FIELDNAMES = [
    "date", "shift", "event_id", "class_id", "class_name", "class_label_ko",
    "is_defect", "is_enabled", "confidence", "is_confirmed",
    "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2",
]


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


def _iso(dt):
    return dt.isoformat() if dt is not None else None


def _write_csv(path, fieldnames, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        if rows:
            writer.writerows(rows)


def _write_jsonl(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def _collect_lakehouse_data():
    """원본 테이블을 읽어 Lakehouse 계층(Bronze·Silver·Gold Mart)과 요약 KPI 를 생성한다."""
    jobs = list(
        InspectionJob.objects.select_related("device", "user")
        .exclude(device__device_id__startswith=TEST_DEVICE_PREFIX)
        .order_by("created_at", "id")
    )
    events = list(
        InferenceEvent.objects.select_related("job__device", "ai_model", "decision_rule")
        .exclude(job__device__device_id__startswith=TEST_DEVICE_PREFIX)
        .order_by("captured_at", "id")
    )
    detections = list(
        DetectionResult.objects.select_related("inference_event__decision_rule", "detection_class")
        .exclude(inference_event__job__device__device_id__startswith=TEST_DEVICE_PREFIX)
        .order_by("inference_event_id", "id")
    )

    shift_rows = defaultdict(
        lambda: {**_decision_counts(), "finished_job_count": 0, "failed_job_count": 0}
    )
    device_rows = defaultdict(lambda: {"line_name": "", **_decision_counts()})
    model_rows = defaultdict(
        lambda: {
            "event_count": 0,
            "ai_http_ms_sum": 0.0,
            "ai_http_ms_n": 0,
            "inference_ms_sum": 0.0,
            "inference_ms_n": 0,
        }
    )
    defect_rows = defaultdict(lambda: {"class_name": "", "class_label_ko": "", "detection_count": 0})

    reviewed_count = 0
    corrected_count = 0
    ng_total = 0
    ng_actioned_count = 0

    bronze_jobs = [
        {
            "id": str(job.id),
            "user_id": job.user_id,
            "device_id": job.device.device_id,
            "task": job.task,
            "status": job.status,
            "input_ref": job.input_ref,
            "request_id": str(job.request_id),
            "durations_ms": job.durations_ms,
            "error_message": job.error_message,
            "retry_of_id": str(job.retry_of_id) if job.retry_of_id else None,
            "created_at": _iso(job.created_at),
        }
        for job in jobs
    ]

    bronze_events = []
    silver_events = []

    for ev in events:
        day, shift = shift_of(ev.captured_at)
        dev = ev.job.device
        model_key = ev.ai_model.model_key if ev.ai_model else "unknown"
        model_version = ev.ai_model.version if ev.ai_model else "unknown"
        ai_http = (ev.job.durations_ms or {}).get("ai_http")
        inf_ms = (ev.details or {}).get("inference_ms")

        _add_decision(shift_rows[(day, shift, ev.task)], ev.decision)

        d_row = device_rows[(day, shift, dev.device_id)]
        d_row["line_name"] = dev.line_name
        _add_decision(d_row, ev.decision)

        m = model_rows[(day, model_key, model_version)]
        m["event_count"] += 1
        if ai_http is not None:
            m["ai_http_ms_sum"] += ai_http
            m["ai_http_ms_n"] += 1
        if inf_ms is not None:
            m["inference_ms_sum"] += inf_ms
            m["inference_ms_n"] += 1

        if ev.final_decision is not None:
            reviewed_count += 1
            if ev.final_decision != ev.decision:
                corrected_count += 1
        if ev.decision == InferenceEvent.Decision.NG:
            ng_total += 1
            if ev.action_type is not None:
                ng_actioned_count += 1

        bronze_events.append(
            {
                "event_id": ev.event_id,
                "job_id": str(ev.job_id),
                "device_id": dev.device_id,
                "ai_model_key": model_key,
                "ai_model_version": model_version,
                "decision_rule_version": ev.decision_rule.version,
                "task": ev.task,
                "source_mode": ev.source_mode,
                "predicted_label": ev.predicted_label,
                "expected_label": ev.expected_label,
                "confidence": ev.confidence,
                "decision": ev.decision,
                "final_decision": ev.final_decision,
                "reviewed_at": _iso(ev.reviewed_at),
                "review_reason": ev.review_reason,
                "action_type": ev.action_type,
                "action_at": _iso(ev.action_at),
                "reasons": ev.reasons,
                "details": ev.details,
                "captured_at": _iso(ev.captured_at),
                "recorded_at": _iso(ev.recorded_at),
            }
        )
        silver_events.append(
            {
                "date": day.isoformat(),
                "shift": shift,
                "event_id": ev.event_id,
                "job_id": str(ev.job_id),
                "device_id": dev.device_id,
                "line_name": dev.line_name,
                "model_key": model_key,
                "model_version": model_version,
                "decision": ev.decision,
                "final_decision": ev.final_decision or "",
                "action_type": ev.action_type or "",
                "confidence": ev.confidence if ev.confidence is not None else "",
                "ai_http_ms": ai_http if ai_http is not None else "",
                "inference_ms": inf_ms if inf_ms is not None else "",
            }
        )

    for job in jobs:
        if job.status in (InspectionJob.Status.SUCCESS, InspectionJob.Status.FAILED):
            day, shift = shift_of(job.created_at)
            row = shift_rows[(day, shift, job.task)]
            row["finished_job_count"] += 1
            if job.status == InspectionJob.Status.FAILED:
                row["failed_job_count"] += 1

    silver_detections = []
    for det in detections:
        ev = det.inference_event
        cls = det.detection_class
        day, shift = shift_of(ev.captured_at)
        is_confirmed = bool(
            cls.is_defect and cls.is_enabled and det.confidence >= ev.decision_rule.ng_threshold
        )
        silver_detections.append(
            {
                "date": day.isoformat(),
                "shift": shift,
                "event_id": ev.event_id,
                "class_id": cls.class_id,
                "class_name": cls.class_name,
                "class_label_ko": cls.class_label_ko,
                "is_defect": cls.is_defect,
                "is_enabled": cls.is_enabled,
                "confidence": det.confidence,
                "is_confirmed": is_confirmed,
                "bbox_x1": det.bbox_x1,
                "bbox_y1": det.bbox_y1,
                "bbox_x2": det.bbox_x2,
                "bbox_y2": det.bbox_y2,
            }
        )

    confirmed_qs = (
        DetectionResult.objects.select_related(
            "inference_event__decision_rule", "detection_class"
        )
        .exclude(inference_event__job__device__device_id__startswith=TEST_DEVICE_PREFIX)
        .filter(
            detection_class__is_defect=True,
            detection_class__is_enabled=True,
            confidence__gte=F("inference_event__decision_rule__ng_threshold"),
        )
    )
    for det in confirmed_qs:
        day, shift = shift_of(det.inference_event.captured_at)
        cls = det.detection_class
        df_row = defect_rows[(day, shift, cls.class_id)]
        df_row["class_name"] = cls.class_name
        df_row["class_label_ko"] = cls.class_label_ko
        df_row["detection_count"] += 1

    mart_model_rows = []
    for (d, k, ver), v in sorted(model_rows.items()):
        avg_http = round(v["ai_http_ms_sum"] / v["ai_http_ms_n"], 1) if v["ai_http_ms_n"] else None
        avg_inf = round(v["inference_ms_sum"] / v["inference_ms_n"], 1) if v["inference_ms_n"] else None
        mart_model_rows.append(
            {
                "date": d,
                "model_key": k,
                "model_version": ver,
                **v,
                "avg_ai_http_ms": avg_http,
                "avg_inference_ms": avg_inf,
            }
        )

    marts = {
        "mart_shift": [
            {"date": d, "shift": s, "task": t, **v} for (d, s, t), v in sorted(shift_rows.items())
        ],
        "mart_defect_type": [
            {"date": d, "shift": s, "class_id": cid, **v}
            for (d, s, cid), v in sorted(defect_rows.items())
        ],
        "mart_device": [
            {"date": d, "shift": s, "device_id": dev, **v}
            for (d, s, dev), v in sorted(device_rows.items())
        ],
        "mart_model": mart_model_rows,
    }
    extra_stats = {
        "total_job_count": len(jobs),
        "reviewed_count": reviewed_count,
        "corrected_count": corrected_count,
        "ng_total": ng_total,
        "ng_actioned_count": ng_actioned_count,
    }
    summary = summarize(marts, extra_stats)
    return {
        "bronze_jobs": bronze_jobs,
        "bronze_events": bronze_events,
        "silver_events": silver_events,
        "silver_detections": silver_detections,
        "marts": marts,
        "summary": summary,
    }


def build_marts():
    """원본 테이블을 읽어 Mart 4개(list[dict])와 요약(KPI)을 만든다."""
    data = _collect_lakehouse_data()
    return data["marts"], data["summary"]


def summarize(marts, extra_stats=None):
    """대시보드 요약 KPI (Mart 합산 + 검토/조치 통계 → 원본과 정합)."""
    extra_stats = extra_stats or {}
    tot = defaultdict(int)
    for row in marts["mart_shift"]:
        for k in ("ok_count", "ng_count", "unknown_count", "event_count", "finished_job_count", "failed_job_count"):
            tot[k] += row[k]
    http_sum = sum(r["ai_http_ms_sum"] for r in marts["mart_model"])
    http_n = sum(r["ai_http_ms_n"] for r in marts["mart_model"])

    def pct(a, b):
        return round(a / b * 100, 2) if b else None

    finished_jobs = tot["finished_job_count"]
    job_count = extra_stats.get("total_job_count", finished_jobs)
    reviewed_count = extra_stats.get("reviewed_count", 0)
    corrected_count = extra_stats.get("corrected_count", 0)
    ng_total = extra_stats.get("ng_total", tot["ng_count"])
    ng_actioned_count = extra_stats.get("ng_actioned_count", 0)

    return {
        "job_count": job_count,
        "finished_job_count": finished_jobs,
        "failed_job_count": tot["failed_job_count"],
        "event_count": tot["event_count"],
        "job_failure_rate": pct(tot["failed_job_count"], finished_jobs),
        "ng_rate": pct(tot["ng_count"], tot["ok_count"] + tot["ng_count"]),
        "unknown_rate": pct(tot["unknown_count"], tot["event_count"]),
        "confirmed_defect_count": sum(r["detection_count"] for r in marts["mart_defect_type"]),
        "avg_ai_http_ms": round(http_sum / http_n, 1) if http_n else None,
        "review_correction_rate": pct(corrected_count, reviewed_count),
        "ng_action_rate": pct(ng_actioned_count, ng_total),
    }


def write_marts(output_dir):
    """Bronze(JSONL) → Silver(CSV) → Gold(Mart 4개 CSV + summary JSON) 를 쓰고 MartSnapshot 1줄을 남긴다."""
    data = _collect_lakehouse_data()
    marts = data["marts"]
    summary = data["summary"]

    out = Path(output_dir)
    bronze_dir = out / "bronze"
    silver_dir = out / "silver"
    gold_dir = out / "gold"
    bronze_dir.mkdir(parents=True, exist_ok=True)
    silver_dir.mkdir(parents=True, exist_ok=True)
    gold_dir.mkdir(parents=True, exist_ok=True)

    _write_jsonl(bronze_dir / "bronze_jobs.jsonl", data["bronze_jobs"])
    _write_jsonl(bronze_dir / "bronze_events.jsonl", data["bronze_events"])

    _write_csv(silver_dir / "silver_events.csv", SILVER_EVENT_FIELDNAMES, data["silver_events"])
    _write_csv(silver_dir / "silver_detections.csv", SILVER_DETECTION_FIELDNAMES, data["silver_detections"])

    for name, rows in marts.items():
        _write_csv(gold_dir / f"{name}.csv", MART_FIELDNAMES[name], rows)

    with open(gold_dir / "gold_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    snapshot = MartSnapshot.objects.create(
        source_count=summary["event_count"], output_dir=str(out), summary=summary
    )
    return snapshot, marts
