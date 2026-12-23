"""배추 이물검출 도메인 서비스 — 판정 규칙 · 검사 실행(I-01) · 교대 인수인계 집계(H-01)."""

import logging
import mimetypes
import re
import time
import uuid
from collections import Counter
from pathlib import Path

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import F, Prefetch
from django.utils import timezone

from .ai_client import AIServerError, call_fastapi_predict
from .pipeline_log import log_event, ms_since
from .shifts import filter_by_shift
from .models import (
    STORE_THRESHOLD,
    AIModel,
    DecisionRule,
    DetectionClass,
    DetectionResult,
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
)

logger = logging.getLogger("kimchi.services")


def evaluate_detections(raw_detections, rule, classes_by_id, details=None):
    """검출 목록과 품질 지표를 활성 DecisionRule 기준으로 평가하여 판정(OK/NG/UNKNOWN)을 내린다."""
    details = details or {}
    quality_reasons = []
    mean_brightness = details.get("mean_brightness")
    blur_score = details.get("blur_score")
    if mean_brightness is not None and float(mean_brightness) < 30:
        quality_reasons.append(f"IMAGE_TOO_DARK: 조명 어두움 (mean_brightness={mean_brightness})")
    if mean_brightness is not None and float(mean_brightness) > 225:
        quality_reasons.append(f"IMAGE_TOO_BRIGHT: 빛 반사/과노출 (mean_brightness={mean_brightness})")
    if blur_score is not None and float(blur_score) < 50:
        quality_reasons.append(f"IMAGE_BLURRY: 초점 흐림 (blur_score={blur_score})")

    storable = [d for d in raw_detections if float(d["confidence"]) >= STORE_THRESHOLD]
    if storable:
        top = max(storable, key=lambda d: float(d["confidence"]))
        top_confidence = float(top["confidence"])
        predicted_label = classes_by_id[top["class_id"]].class_name
    else:
        top_confidence = None
        predicted_label = "normal"

    confirmed_ng = [
        d
        for d in storable
        if classes_by_id[d["class_id"]].is_defect
        and classes_by_id[d["class_id"]].is_enabled
        and float(d["confidence"]) >= rule.ng_threshold
    ]
    disabled_hits = [d for d in storable if not classes_by_id[d["class_id"]].is_enabled]
    borderline = [
        d
        for d in storable
        if classes_by_id[d["class_id"]].is_defect
        and classes_by_id[d["class_id"]].is_enabled
        and rule.review_threshold <= float(d["confidence"]) < rule.ng_threshold
    ]

    if confirmed_ng:
        decision = InferenceEvent.Decision.NG
        reasons = [
            f"{classes_by_id[d['class_id']].class_label_ko} {float(d['confidence']):.2f}"
            for d in sorted(confirmed_ng, key=lambda x: -float(x["confidence"]))
        ]
    elif disabled_hits or borderline or quality_reasons:
        decision = InferenceEvent.Decision.UNKNOWN
        reasons = []
        for d in disabled_hits:
            cls = classes_by_id[d["class_id"]]
            reasons.append(f"{cls.class_label_ko} {float(d['confidence']):.2f} (미사용 클래스)")
        for d in borderline:
            cls = classes_by_id[d["class_id"]]
            reasons.append(f"{cls.class_label_ko} {float(d['confidence']):.2f} (판정보류 구간)")
        reasons.extend(quality_reasons)
    else:
        decision = InferenceEvent.Decision.OK
        reasons = []

    return decision, predicted_label, top_confidence, reasons, storable


# ── 검사 사진 보관 (MEDIA_ROOT/inspect/) ──────────────
INSPECT_IMAGE_DIR = "inspect"


def save_inspection_image(device, file_bytes, original_name):
    """업로드된 검사 사진을 MEDIA_ROOT/inspect/ 에 저장하고 input_ref(MEDIA_ROOT 기준 경로)를 돌려준다.

    파일명은 서버가 만든다 (장치 ID · 시각 · 난수) — 사용자 파일명을 경로로 쓰지 않는다.
    """
    ext = Path(original_name or "").suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,5}", ext):
        ext = ".jpg"
    stamp = f"{timezone.localtime():%Y%m%d-%H%M%S}"
    name = f"{INSPECT_IMAGE_DIR}/{device.device_id}_{stamp}_{uuid.uuid4().hex[:6]}{ext}"
    return default_storage.save(name, ContentFile(file_bytes))


def read_inspection_image(input_ref):
    """Django 가 저장한 검사 사진을 읽는다. 없거나 MEDIA_ROOT 밖을 가리키면 None."""
    name = (input_ref or "").strip()
    if name.startswith("media/"):
        name = name[len("media/"):]
    if not name:
        return None
    try:
        if not default_storage.exists(name):
            return None
        with default_storage.open(name, "rb") as f:
            return f.read()
    except (SuspiciousFileOperation, OSError):
        return None


def _fail_job(job, message, timings=None):
    job.status = InspectionJob.Status.FAILED
    job.error_message = message
    fields = ["status", "error_message"]
    if timings:
        job.durations_ms = {**(job.durations_ms or {}), **timings}
        fields.append("durations_ms")
    job.save(update_fields=fields)
    log_event(logger, "inspection.failed", logging.WARNING, job_id=job.id, status=job.status,
              error=message.split(":", 1)[0], run_ms=(timings or {}).get("run"))
    return job, None


def execute_inspection(
    device,
    input_ref,
    user=None,
    job=None,
    raw_detections=None,
    details=None,
    ai_http_ms=None,
    simulate_error=None,
    image_bytes=None,
    image_filename=None,
    image_content_type=None,
    timings=None,
    experiment=None,
    raise_retryable=False,
):
    """InspectionJob 생성/갱신 및 추론 결과(InferenceEvent · DetectionResult) 저장.

    동기 모드에서는 View 가 직접 호출하고, 비동기 모드에서는 Celery Task(kimchi.tasks.run_inspection_job)가
    호출한다. 이 함수의 FastAPI 호출 · 판정 · 저장 규칙은 그대로 재사용한다.
    timings: 호출한 쪽이 잰 구간 시간(ms) — 예: {"queue_wait": 35.2}. 끝나면 Job.durations_ms 에 함께 저장한다.
    experiment: 모니터링 실험용 지연 · 강제 오류 (kimchi/experiment.py). 평소 None.
    raise_retryable: 다시 시도할 수 있는 AI 오류면 FAILED 로 저장하지 않고 AIServerError 를 그대로 올린다 (Worker 전용).

    raw_detections 가 None 이면 실제 AI 경로: 이미지(image_bytes, 없으면 input_ref 의 저장 파일)를
    FastAPI 로 보내 검출 결과를 받는다. 이미지가 없거나 AI 호출이 실패하면 Job 을 FAILED 로 남기고
    Event 를 만들지 않는다 (OK/NG 로 저장하거나 Mock 결과로 대체하지 않음).
    raw_detections 가 주어지면(테스트·시뮬레이터 전용, AI_ALLOW_MANUAL_DETECTIONS) 그 값으로 판정한다.

    트랜잭션 범위: Job 의 RUNNING/FAILED 상태는 바로 저장(커밋)하고, FastAPI 호출은 트랜잭션 밖에서
    기다린다. 추론(수 초) 동안 DB 쓰기 잠금을 잡고 있으면 SQLite 에서 다른 검사·로그인·조치 저장이
    막히기 때문이다. 결과 저장(Event · DetectionResult · Job SUCCESS)만 하나의 트랜잭션으로 묶는다.
    """
    t_run = time.perf_counter()
    timings = dict(timings or {})
    if job is None:
        job = InspectionJob.objects.create(
            device=device,
            user=user,
            status=InspectionJob.Status.RUNNING,
            input_ref=input_ref,
        )
    elif job.status != InspectionJob.Status.RUNNING:
        job.status = InspectionJob.Status.RUNNING
        job.save(update_fields=["status"])
    log_event(logger, "inspection.run.start", job_id=job.id, device=device.device_id, status=job.status)

    if simulate_error:
        return _fail_job(job, simulate_error, {**timings, "run": ms_since(t_run)})

    # 실제 AI 추론 경로 — 이미지 → FastAPI(/predict) → 기존 판정 규칙
    model_ref = None   # FastAPI 가 알려 준 실제 추론 모델 (수동 입력이면 None)
    if raw_detections is None:
        if image_bytes is None:
            image_bytes = read_inspection_image(input_ref)
        if image_bytes is None:
            return _fail_job(job, f"IMAGE_NOT_FOUND: {input_ref}", {**timings, "run": ms_since(t_run)})
        filename = image_filename or Path(input_ref).name or "image.jpg"
        content_type = image_content_type or mimetypes.guess_type(filename)[0] or "image/jpeg"
        try:
            raw_detections, details, ai_http_ms, model_ref = call_fastapi_predict(
                file_bytes=image_bytes,
                filename=filename,
                content_type=content_type,
                job_id=str(job.id),
                experiment=experiment,
            )
        except AIServerError as exc:
            if raise_retryable and exc.retryable:
                raise
            return _fail_job(job, f"{exc.code}: {exc.message}", {**timings, "run": ms_since(t_run)})

    t_db = time.perf_counter()
    try:
        job, event = _save_inspection_result(device, job, raw_detections, details, ai_http_ms, model_ref)
    except Exception as exc:
        # 결과 저장 트랜잭션은 롤백됐다 — Job 이 RUNNING 으로 멈춰 있지 않도록 FAILED 로 남긴다.
        _fail_job(job, f"SAVE_ERROR: {exc}", {**timings, "run": ms_since(t_run)})
        raise

    # 커밋까지 끝난 뒤 구간 시간을 기록한다 (저장 시간은 커밋 후에야 알 수 있어 한 번 더 갱신).
    timings.update(db_save=ms_since(t_db), total=ms_since(t_run))
    job.durations_ms = {**(job.durations_ms or {}), **timings}
    InspectionJob.objects.filter(pk=job.pk).update(durations_ms=job.durations_ms)
    log_event(
        logger, "db.save.done", job_id=job.id, event_id=event.event_id, decision=event.decision,
        detections=getattr(event, "saved_detection_count", None),
        db_save_ms=timings["db_save"], run_ms=timings["total"],
    )
    return job, event


def _resolve_ai_model(model_ref, job_id):
    """결과에 기록할 AIModel 을 고른다.

    FastAPI 응답이 있으면 그 응답의 (model_key, model_version) 행을 쓴다 — DB 의 활성 모델과 FastAPI 가
    실제로 띄운 모델이 다르면, 활성 모델로 기록할 경우 결과와 모델별 집계(D-07)가 틀린 모델 이름으로 남기 때문.
    DB 에 없는 모델이면 지어내지 않고 NULL(Mart 에서 "unknown")로 두고 경고 로그를 남긴다. 검사는 실패시키지 않는다.
    model_ref 가 없으면(테스트 · 시뮬레이터 수동 입력) 예전처럼 활성 모델을 쓴다.
    """
    if model_ref is None:
        return AIModel.objects.filter(is_active=True).first()
    key, version = model_ref["model_key"], model_ref["model_version"]
    ai_model = AIModel.objects.filter(model_key=key, version=version).first()
    if ai_model is None:
        log_event(logger, "ai_model.unregistered", logging.WARNING, job_id=job_id, model=f"{key}:{version}",
                  reason="FastAPI 모델이 AIModel 에 없음 → ai_model NULL 로 저장")
    elif not ai_model.is_active:
        log_event(logger, "ai_model.not_active", logging.WARNING, job_id=job_id, model=f"{key}:{version}",
                  reason="FastAPI 모델이 DB 활성 모델과 다름 → 실제 추론 모델로 저장")
    return ai_model


@transaction.atomic
def _save_inspection_result(device, job, raw_detections, details, ai_http_ms, model_ref=None):
    """판정 후 InferenceEvent · DetectionResult 저장 및 Job SUCCESS 처리 (하나의 트랜잭션)."""
    rule = DecisionRule.objects.get(is_active=True)
    ai_model = _resolve_ai_model(model_ref, job.id)
    classes_by_id = {c.class_id: c for c in DetectionClass.objects.all()}

    raw_detections = raw_detections or []
    # 시간을 모르면(테스트 · 시뮬레이터 입력) 지어내지 않고 비워 둔다. 예전 기본값(inference 25 · ai_http 120ms)은
    # 대시보드 평균(KPI-08)에 실제 측정값처럼 섞였다. 비운 값은 Mart 집계에서 건수 · 평균에서 빠진다.
    details = details if details is not None else {}

    decision, predicted_label, top_confidence, reasons, storable = evaluate_detections(
        raw_detections, rule, classes_by_id, details=details
    )

    now = timezone.now()
    event_id = f"{device.device_id}-{timezone.localtime(now):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    event = InferenceEvent.objects.create(
        event_id=event_id,
        job=job,
        ai_model=ai_model,
        source_mode=InferenceEvent.SourceMode.CONVEYOR_SIM,
        predicted_label=predicted_label,
        confidence=top_confidence,
        decision=decision,
        decision_rule=rule,
        reasons=reasons,
        details=details,
        captured_at=now,
        recorded_at=now,
    )

    det_objs = []
    for d in storable:
        bbox = d["bbox"]
        det_objs.append(
            DetectionResult(
                inference_event=event,
                detection_class=classes_by_id[d["class_id"]],
                confidence=float(d["confidence"]),
                bbox_x1=float(bbox[0]),
                bbox_y1=float(bbox[1]),
                bbox_x2=float(bbox[2]),
                bbox_y2=float(bbox[3]),
            )
        )
    if det_objs:
        DetectionResult.objects.bulk_create(det_objs)
    event.saved_detection_count = len(det_objs)   # 로그용 (DB 컬럼 아님)

    job.status = InspectionJob.Status.SUCCESS
    # total(전체 처리 시간)은 커밋 후 execute_inspection 이 실제 측정값으로 채운다 (예전: ai_http + 15 추정값)
    job.durations_ms = {**(job.durations_ms or {})}
    if ai_http_ms is not None:
        job.durations_ms["ai_http"] = ai_http_ms
    job.save(update_fields=["status", "durations_ms"])

    device.last_seen_at = now
    device.save(update_fields=["last_seen_at"])
    return job, event


def build_handover_report(target_date, shift, line_name):
    """운영 DB 에서 해당 날짜(KST)·교대·라인의 인수인계 보고서(H-01)를 직접 집계한다."""
    line_devices = list(Device.objects.filter(line_name=line_name).order_by("id"))

    # 그 교대의 KST 8시간 범위만 DB 에서 읽는다 (라인 전체 이력을 읽지 않음)
    shift_events = list(
        filter_by_shift(
            InferenceEvent.objects.select_related("job__device", "reviewed_by").filter(
                job__device__line_name=line_name
            ),
            "captured_at", target_date, shift,
        )
    )
    shift_jobs = list(
        filter_by_shift(
            InspectionJob.objects.select_related("device")
            .prefetch_related(Prefetch("retries", queryset=InspectionJob.objects.select_related("user")))
            .filter(device__line_name=line_name),
            "created_at", target_date, shift,
        )
    )

    ok_cnt = sum(1 for ev in shift_events if ev.decision == InferenceEvent.Decision.OK)
    ng_cnt = sum(1 for ev in shift_events if ev.decision == InferenceEvent.Decision.NG)
    unk_cnt = sum(1 for ev in shift_events if ev.decision == InferenceEvent.Decision.UNKNOWN)
    failed_cnt = sum(1 for j in shift_jobs if j.status == InspectionJob.Status.FAILED)

    denom = ok_cnt + ng_cnt
    ng_rate_pct = round(ng_cnt / denom * 100, 1) if denom else None

    event_ids = [ev.id for ev in shift_events]
    defect_counter = Counter()
    if event_ids:
        confirmed_dets = DetectionResult.objects.select_related("detection_class").filter(
            inference_event_id__in=event_ids,
            detection_class__is_defect=True,
            detection_class__is_enabled=True,
            confidence__gte=F("inference_event__decision_rule__ng_threshold"),
        )
        for det in confirmed_dets:
            cls = det.detection_class
            defect_counter[(cls.class_id, cls.class_label_ko)] += 1

    top_defects = [
        {"class_id": cid, "class_label_ko": label, "count": cnt}
        for (cid, label), cnt in defect_counter.most_common(3)
    ]

    # 특이사항은 교대 기록이라 AI 판정 · 실패 그대로 남기고, 관리자가 이미 처리했는지(status)를 같이 보여 준다.
    # OPEN = 아직 처리 안 함 · REVIEWED = 판정 검토로 최종 확정(result = OK/NG) · RETRIED = 재시도함(result = 새 Job 상태)
    issues = []
    for ev in shift_events:
        if ev.decision == InferenceEvent.Decision.UNKNOWN:
            msg = "; ".join(ev.reasons) if ev.reasons else "판정보류"
            reviewed = ev.final_decision is not None
            issues.append(
                {
                    "time": timezone.localtime(ev.captured_at).strftime("%H:%M"),
                    "type": "UNKNOWN",
                    "device_id": ev.job.device.device_id,
                    "message": msg,
                    "status": "REVIEWED" if reviewed else "OPEN",
                    "result": ev.final_decision,
                    "handled_by": ev.reviewed_by.username if reviewed and ev.reviewed_by else None,
                }
            )
    for j in shift_jobs:
        if j.status == InspectionJob.Status.FAILED:
            retry = next(iter(j.retries.all()), None)   # 재시도는 Job 당 1번 (R-03 409 ALREADY_RETRIED)
            issues.append(
                {
                    "time": timezone.localtime(j.created_at).strftime("%H:%M"),
                    "type": "FAILED",
                    "device_id": j.device.device_id,
                    "message": j.error_message or "FAILED",
                    "status": "RETRIED" if retry else "OPEN",
                    "result": retry.status if retry else None,
                    "handled_by": retry.user.username if retry and retry.user else None,
                }
            )
    issues.sort(key=lambda x: (x["time"], x["type"]))
    open_cnt = {kind: sum(1 for i in issues if i["type"] == kind and i["status"] == "OPEN") for kind in ("UNKNOWN", "FAILED")}

    note_obj = (
        HandoverNote.objects.select_related("written_by", "confirmed_by")
        .filter(date=target_date, shift=shift, device__in=line_devices)
        .order_by("-written_at")
        .first()
    )
    note_data = None
    if note_obj is not None:
        note_data = {
            "id": note_obj.id,
            "text": note_obj.note,
            "written_by": note_obj.written_by.username if note_obj.written_by else None,
            "written_at": note_obj.written_at.isoformat(),
            "confirmed_by": note_obj.confirmed_by.username if note_obj.confirmed_by else None,
            "confirmed_at": note_obj.confirmed_at.isoformat() if note_obj.confirmed_at else None,
        }

    return {
        "date": target_date.isoformat(),
        "shift": shift,
        "line": line_name,
        "cards": {
            "total": len(shift_events),
            "ok": ok_cnt,
            "ng": ng_cnt,
            "unknown": unk_cnt,
            "unknown_open": open_cnt["UNKNOWN"],     # 판정보류 중 아직 검토 안 한 건수
            "ng_rate_pct": ng_rate_pct,
            "failed_job": failed_cnt,
            "failed_open": open_cnt["FAILED"],       # 실패 중 아직 재시도 안 한 건수
        },
        "top_defects": top_defects,
        "issues": issues,
        "note": note_data,
    }
