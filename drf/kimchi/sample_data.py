"""STEP 07 검증 시나리오 (7-1 샘플 데이터) — 요청 6건, 결과 6건.

요청과 결과가 6 = 6 이지만 같은 6건이 아니다:
  J004 는 실패라 결과 없음(−1), E006 은 Edge 직접 전송이라 요청 없음(+1).

| 건   | 장치         | 시각(KST)        | 내용                              | 판정    |
| J001 | WEB-01       | 12/03 09:00      | 검출 없음                         | OK      |
| J002 | WEB-01       | 12/03 09:10      | 확정 이물 2개                     | NG      |
| J003 | WEB-01       | 12/03 09:20      | 경계 구간 0.41                    | UNKNOWN |
| J004 | WEB-01       | 12/03 09:30      | AI 서버 오류                      | (실패)  |
| J005 | LINE2-CAM02  | 12/03 16:00      | 어두운 사진                       | UNKNOWN |
| J006 | LINE2-CAM02  | 12/03 17:20      | 고무장갑(Class 4) 0.60            | UNKNOWN |
| E006 | LINE2-CAM02  | 12/03 07:50 촬영  | Edge, 파·고추 0.78, 모델 정보 없음 | NG      |
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from .models import AIModel, DetectionResult, Device, InferenceEvent, InspectionJob

KST = ZoneInfo("Asia/Seoul")


def kst(hh, mm):
    return datetime(2026, 12, 3, hh, mm, tzinfo=KST)


def load_step07_sample():
    web = Device.objects.get(device_id="WEB-01")
    cam = Device.objects.get(device_id="LINE2-CAM02")
    model = AIModel.objects.get(model_key="yolo_cabbage", version="v1.0")

    def job(t, device, status="SUCCESS", ai_http=None, error=None):
        return InspectionJob.objects.create(
            device=device, status=status, created_at=t,
            durations_ms={"ai_http": ai_http} if ai_http is not None else {}, error_message=error,
        )

    def event(eid, j, device, t, decision, source="upload", ai_model=model, dets=()):
        ev = InferenceEvent.objects.create(
            event_id=eid, job=j, device=device, ai_model=ai_model, source_mode=source,
            input_ref=f"samples/{eid}.jpg", decision=decision, captured_at=t, recorded_at=t,
        )
        for class_id, conf in dets:
            DetectionResult.objects.create(
                inference_event=ev, detection_class_id=class_id, confidence=conf,
                bbox_x1=0.1, bbox_y1=0.1, bbox_x2=0.3, bbox_y2=0.3,
            )
        return ev

    # 주간(DAY) — 웹 업로드
    event("E001", job(kst(9, 0), web, ai_http=110), web, kst(9, 0), "OK")
    event("E002", job(kst(9, 10), web, ai_http=130), web, kst(9, 10), "NG", dets=[(0, 0.85), (3, 0.72)])
    event("E003", job(kst(9, 20), web, ai_http=120), web, kst(9, 20), "UNKNOWN", dets=[(1, 0.41)])
    job(kst(9, 30), web, status="FAILED", error="AI server timeout")   # J004: 결과 없음

    # 야간(NIGHT) — 컨베이어 카메라
    event("E004", job(kst(16, 0), cam, ai_http=125), cam, kst(16, 0), "UNKNOWN", source="conveyor_sim")
    event("E005", job(kst(17, 20), cam, ai_http=140), cam, kst(17, 20), "UNKNOWN",
          source="conveyor_sim", dets=[(4, 0.60)])                    # 고무장갑: 저장되지만 집계 제외

    # 교대 외(OFF_SHIFT) — Edge 직접 전송 (요청 없음, 모델 정보 없음 → 'unknown')
    event("E006", None, cam, kst(7, 50), "NG", source="edge_push", ai_model=None, dets=[(6, 0.78)])
