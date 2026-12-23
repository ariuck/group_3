"""저장 후 응답을 만드는 API 의 쿼리 수 고정 (docs/05 1-3 ⑥ 추가 최적화, 2026-12-14).

R-02 판정 검토 · H-03 인수인계 확인은 저장한 뒤 refresh_from_db() 로 다시 읽어, 응답을 만들며 연관 객체를
하나씩 다시 조회했다 (R-02 11개 · H-03 6개). 저장 뒤 select_related · prefetch 로 한 번에 읽는다.
"""
from datetime import date

from django.utils import timezone
from rest_framework.test import APITestCase

from .models import (
    AIModel,
    DecisionRule,
    DetectionClass,
    DetectionResult,
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
    User,
)


class SaveThenRespondQueryCountTest(APITestCase):
    def setUp(self):
        self.device = Device.objects.order_by("id").first()
        self.admin = User.objects.create_user("qc_admin", password="x", is_staff=True, approval_status="APPROVED")
        self.writer = User.objects.create_user("qc_writer", password="x", approval_status="APPROVED")
        self.client.force_authenticate(self.admin)

    def _unknown_event(self, n_detections):
        job = InspectionJob.objects.create(device=self.device, status="SUCCESS", input_ref="qc/1.jpg")
        ev = InferenceEvent.objects.create(
            event_id=f"QC-{n_detections}", job=job, ai_model=AIModel.objects.filter(is_active=True).first(),
            decision_rule=DecisionRule.objects.get(is_active=True), decision="UNKNOWN", reasons=["qc"],
        )
        classes = list(DetectionClass.objects.order_by("class_id"))
        for i in range(n_detections):
            DetectionResult.objects.create(
                inference_event=ev, detection_class=classes[i % len(classes)], confidence=0.3,
                bbox_x1=0.1, bbox_y1=0.1, bbox_x2=0.2, bbox_y2=0.2,
            )
        return ev

    def test_review_query_count_does_not_grow_with_detections(self):
        # 있는지 확인 1 · 저장(UPDATE) 1 · 결과+연관 1 · 검출+클래스 1 — 검출이 1개든 5개든 4개
        for n in (1, 5):
            ev = self._unknown_event(n)
            with self.assertNumQueries(4):
                r = self.client.post(f"/api/v1/events/{ev.pk}/review/",
                                     {"final_decision": "NG", "review_reason": "확인"}, format="json")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.data["final_decision"], "NG")
            self.assertEqual(r.data["reviewed_by"], "qc_admin")
            self.assertEqual(r.data["device_id"], self.device.device_id)
            self.assertEqual(len(r.data["detections"]), n)

    def test_event_detail_query_count_does_not_grow_with_detections(self):
        # Event + 관련 기준정보, DetectionResult + DetectionClass를 미리 읽는다.
        # 검출 객체가 1개든 5개든 상세 API의 쿼리 수는 고정이어야 한다.
        for n in (1, 5):
            ev = self._unknown_event(n)
            with self.subTest(detections=n), self.assertNumQueries(3):
                response = self.client.get(f"/api/v1/events/{ev.event_id}/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.data["detections"]), n)
            self.assertTrue(all("display_status" in d for d in response.data["detections"]))

    def test_handover_confirm_query_count(self):
        note = HandoverNote.objects.create(date=date(2026, 12, 14), shift="DAY", device=self.device, note="qc",
                                           written_by=self.writer, written_at=timezone.now())
        with self.assertNumQueries(3):   # 있는지 확인 · 저장(UPDATE) · 메모+장치+작성자+확인자
            r = self.client.post(f"/api/v1/handover/{note.pk}/confirm/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["confirmed_by"], "qc_admin")
        self.assertEqual(r.data["written_by"], "qc_writer")
        self.assertEqual(r.data["line"], self.device.line_name)
