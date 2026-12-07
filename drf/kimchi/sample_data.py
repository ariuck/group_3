"""STEP 07 검증 시나리오 (Figma v1.1, 2026-12-03 기준: Job 6건 + Event 5건 + 검토 1건 + 조치 1건).

- J001/E001: LINE1-CAM01 09:10 DAY    | SUCCESS 110ms | OK
- J002/E002: LINE1-CAM01 10:20 DAY    | SUCCESS 130ms | NG (벌레 0.91, 플라스틱 0.84) + REMOVED
- J003/E003: LINE1-CAM01 11:05 DAY    | SUCCESS 120ms | UNKNOWN (벌레 0.41) → 검토 정정 NG
- J004     : LINE1-CAM01 14:30 DAY    | FAILED        | AI_TIMEOUT (5000ms) (Event 없음)
- J005/E004: LINE2-CAM02 16:00 NIGHT  | SUCCESS 125ms | UNKNOWN (암부 mean_brightness=18.0)
- J006/E005: LINE2-CAM02 17:20 NIGHT  | SUCCESS 140ms | UNKNOWN (고무장갑 Class 4 0.60, 미집계)
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.db import transaction

from .models import (
    AIModel,
    DecisionRule,
    DetectionResult,
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
    User,
)

KST = ZoneInfo("Asia/Seoul")


def kst(hh, mm):
    return datetime(2026, 12, 3, hh, mm, tzinfo=KST)


@transaction.atomic
def load_step07_sample():
    """STEP 07 v1.1 샘플 적재 (이미 E001 이 있으면 고아 Job 없이 건너뛰고 False 반환)."""
    if InferenceEvent.objects.filter(event_id="E001").exists():
        return False

    cam1 = Device.objects.get(device_id="LINE1-CAM01")
    cam2 = Device.objects.get(device_id="LINE2-CAM02")
    model = AIModel.objects.get(model_key="yolo11s_cabbage", version="exp050")
    rule = DecisionRule.objects.get(is_active=True)

    def make_job(t, device, input_ref, status="SUCCESS", ai_http=None, error=None):
        return InspectionJob.objects.create(
            device=device,
            status=status,
            input_ref=input_ref,
            created_at=t,
            durations_ms={"ai_http": ai_http} if ai_http is not None else {},
            error_message=error,
        )

    def make_event(
        eid,
        job,
        t,
        decision,
        dets=(),
        details=None,
        final_decision=None,
        reviewed_at=None,
        review_reason=None,
        action_type=None,
        action_at=None,
    ):
        ev = InferenceEvent.objects.create(
            event_id=eid,
            job=job,
            ai_model=model,
            source_mode=InferenceEvent.SourceMode.CONVEYOR_SIM,
            decision=decision,
            decision_rule=rule,
            final_decision=final_decision,
            reviewed_at=reviewed_at,
            review_reason=review_reason,
            action_type=action_type,
            action_at=action_at,
            details=details or {},
            captured_at=t,
            recorded_at=t,
        )
        for class_id, conf in dets:
            DetectionResult.objects.create(
                inference_event=ev,
                detection_class_id=class_id,
                confidence=conf,
                bbox_x1=0.1,
                bbox_y1=0.1,
                bbox_x2=0.3,
                bbox_y2=0.3,
            )
        return ev

    # 주간 (DAY) — LINE1-CAM01
    make_event(
        "E001",
        make_job(kst(9, 10), cam1, "samples/E001.jpg", ai_http=110),
        kst(9, 10),
        "OK",
        details={"inference_ms": 22.0},
    )
    make_event(
        "E002",
        make_job(kst(10, 20), cam1, "samples/E002.jpg", ai_http=130),
        kst(10, 20),
        "NG",
        dets=[(3, 0.91), (1, 0.84)],
        details={"inference_ms": 28.0},
        action_type=InferenceEvent.ActionType.REMOVED,
        action_at=kst(10, 22),
    )
    make_event(
        "E003",
        make_job(kst(11, 5), cam1, "samples/E003.jpg", ai_http=120),
        kst(11, 5),
        "UNKNOWN",
        dets=[(3, 0.41)],
        details={"inference_ms": 25.0},
        final_decision="NG",
        reviewed_at=kst(11, 30),
        review_reason="육안 확인 결과 벌레 확정",
    )
    make_job(
        kst(14, 30),
        cam1,
        "samples/J004.jpg",
        status=InspectionJob.Status.FAILED,
        error="AI_TIMEOUT (5000ms)",
    )

    # 야간 (NIGHT) — LINE2-CAM02
    make_event(
        "E004",
        make_job(kst(16, 0), cam2, "samples/E004.jpg", ai_http=125),
        kst(16, 0),
        "UNKNOWN",
        details={"mean_brightness": 18.0, "inference_ms": 24.0},
    )
    make_event(
        "E005",
        make_job(kst(17, 20), cam2, "samples/E005.jpg", ai_http=140),
        kst(17, 20),
        "UNKNOWN",
        dets=[(4, 0.60)],
        details={"inference_ms": 26.0},
    )

    # v1.1: 메모 작성자(written_by)는 NOT NULL · PROTECT → 샘플 작업자 계정으로 남긴다 (로그인 불가)
    writer, created = User.objects.get_or_create(username="sample_worker")
    if created:
        writer.set_unusable_password()
        writer.save(update_fields=["password"])
    HandoverNote.objects.get_or_create(
        date=date(2026, 12, 3),
        shift=HandoverNote.Shift.DAY,
        device=cam1,
        defaults={"note": "LINE1 카메라 렌즈 점검 완료", "written_by": writer},
    )
    return True
