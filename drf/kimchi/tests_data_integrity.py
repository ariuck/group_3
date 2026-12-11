"""기록이 사실대로 남는지 확인 — 지어낸 시간값 없음(R-6), 검토 · 확인 기록 덮어쓰기 방지(R-7), 판정 기준 작성자(created_by)."""
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib import admin
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from . import api_views
from .lakehouse import read_mart, refresh_marts
from .models import DecisionRule, Device, HandoverNote, InferenceEvent, InspectionJob, User
from .sample_data import load_step07_sample
from .services import execute_inspection
from .testing import login_jwt


class NoMadeUpTimingTest(TestCase):
    """R-6: 시간을 모르는 검사는 시간을 비워 두고, 대시보드 평균에서 빠진다."""

    def setUp(self):
        self.device = Device.objects.get(device_id="LINE1-CAM01")

    def test_manual_input_without_times_stores_no_times(self):
        job, event = execute_inspection(self.device, "manual/no-times.jpg", raw_detections=[])
        self.assertEqual(job.status, InspectionJob.Status.SUCCESS)
        job.refresh_from_db()
        event.refresh_from_db()
        self.assertNotIn("ai_http", job.durations_ms)      # 예전: 120 (지어낸 값)
        self.assertNotIn("inference_ms", event.details)    # 예전: 25.0 (지어낸 값)
        self.assertIn("total", job.durations_ms)            # 실제로 잰 처리 시간은 그대로 남는다

    def test_measured_times_are_kept(self):
        job, event = execute_inspection(
            self.device, "manual/with-times.jpg", raw_detections=[],
            details={"inference_ms": 40.0}, ai_http_ms=300.0,
        )
        job.refresh_from_db()
        event.refresh_from_db()
        self.assertEqual(job.durations_ms["ai_http"], 300.0)
        self.assertEqual(event.details["inference_ms"], 40.0)

    def test_dashboard_average_uses_only_measured_times(self):
        execute_inspection(self.device, "manual/a.jpg", raw_detections=[], details={"inference_ms": 40.0}, ai_http_ms=300.0)
        execute_inspection(self.device, "manual/b.jpg", raw_detections=[])   # 시간 모름
        with tempfile.TemporaryDirectory() as tmp, override_settings(LAKEHOUSE_DIR=Path(tmp)):
            snap = refresh_marts()
            mm = read_mart(snap, "mart_model")
        row = mm.iloc[0]
        self.assertEqual(int(row["event_count"]), 2)
        self.assertEqual(int(row["ai_http_count"]), 1)
        self.assertEqual(float(row["avg_ai_http_ms"]), 300.0)          # 예전: (300 + 120) / 2 = 210
        self.assertEqual(float(row["avg_inference_ms"]), 40.0)         # 예전: (40 + 25) / 2 = 32.5


class WriteOnceReviewAndConfirmTest(APITestCase):
    """R-7: 검토(R-02) · 인수인계 확인(H-03)은 한 번만 기록된다. 다시 보내면 409, 처음 기록은 그대로."""

    def setUp(self):
        load_step07_sample()
        self.admin1 = User.objects.create_superuser(username="admin1", password="Password123!")
        self.admin2 = User.objects.create_superuser(username="admin2", password="Password123!")
        self.e004 = InferenceEvent.objects.get(event_id="E004")   # UNKNOWN · 검토 전

    def _review(self, user, decision, reason):
        login_jwt(self.client, user)
        return self.client.post(f"/api/v1/events/{self.e004.id}/review/",
                                {"final_decision": decision, "review_reason": reason}, format="json")

    def test_second_review_is_rejected_and_first_is_kept(self):
        self.assertEqual(self._review(self.admin1, "OK", "정상 배추").status_code, status.HTTP_200_OK)
        r = self._review(self.admin2, "NG", "다시 보니 이물")
        self.assertEqual(r.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(r.data["code"], "ALREADY_REVIEWED")
        self.e004.refresh_from_db()
        self.assertEqual((self.e004.final_decision, self.e004.review_reason, self.e004.reviewed_by.username),
                         ("OK", "정상 배추", "admin1"))

    def test_review_landing_in_between_is_not_overwritten(self):
        """화면을 연 뒤 저장 직전에 다른 관리자가 먼저 검토한 경우 — 확인과 저장이 UPDATE 한 번이라 덮어쓰지 않는다."""
        real_get = api_views.get_object_or_404

        def get_then_other_admin_reviews(*args, **kwargs):
            obj = real_get(*args, **kwargs)
            InferenceEvent.objects.filter(pk=obj.pk).update(
                final_decision="NG", review_reason="먼저 저장", reviewed_by=self.admin2, reviewed_at=timezone.now())
            return obj   # 뷰는 아직 '검토 전' 상태의 객체를 들고 있다

        with patch.object(api_views, "get_object_or_404", get_then_other_admin_reviews):
            r = self._review(self.admin1, "OK", "늦게 저장")
        self.assertEqual(r.status_code, status.HTTP_409_CONFLICT)
        self.e004.refresh_from_db()
        self.assertEqual((self.e004.final_decision, self.e004.reviewed_by.username), ("NG", "admin2"))

    def test_second_confirm_is_rejected_and_first_is_kept(self):
        note = HandoverNote.objects.filter(confirmed_at__isnull=True).first()
        login_jwt(self.client, self.admin1)
        self.assertEqual(self.client.post(f"/api/v1/handover/{note.id}/confirm/").status_code, status.HTTP_200_OK)
        note.refresh_from_db()
        first_at = note.confirmed_at
        login_jwt(self.client, self.admin2)
        r = self.client.post(f"/api/v1/handover/{note.id}/confirm/")
        self.assertEqual(r.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(r.data["code"], "ALREADY_CONFIRMED")
        note.refresh_from_db()
        self.assertEqual((note.confirmed_by.username, note.confirmed_at), ("admin1", first_at))

    def test_admin_site_can_still_correct(self):
        """정정 경로: Admin 에서 검토 결과 · 확인 기록을 고칠 수 있다 (읽기 전용 칸이 아님)."""
        request = RequestFactory().get("/admin/")
        request.user = self.admin1
        ev_admin = admin.site._registry[InferenceEvent]
        note_admin = admin.site._registry[HandoverNote]
        self.assertNotIn("final_decision", ev_admin.get_readonly_fields(request, self.e004))
        self.assertNotIn("confirmed_by", note_admin.get_readonly_fields(request))


class DecisionRuleAuthorTest(TestCase):
    """⑤ created_by: Admin 에서 판정 기준을 만들면 만든 관리자가 기록되고, 다른 관리자가 고쳐도 바뀌지 않는다."""

    def setUp(self):
        self.admin1 = User.objects.create_superuser(username="rule_admin1", password="Password123!")
        self.admin2 = User.objects.create_superuser(username="rule_admin2", password="Password123!")

    def _post(self, user, url, version):
        self.client.force_login(user)
        r = self.client.post(url, {"version": version, "ng_threshold": "0.5", "review_threshold": "0.25"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["adminform"].form.errors)

    def test_creator_is_recorded_and_kept_on_edit(self):
        self._post(self.admin1, reverse("admin:kimchi_decisionrule_add"), "v-test")
        rule = DecisionRule.objects.get(version="v-test")
        self.assertEqual(rule.created_by, self.admin1)
        self._post(self.admin2, reverse("admin:kimchi_decisionrule_change", args=[rule.pk]), "v-test-2")
        rule.refresh_from_db()
        self.assertEqual((rule.version, rule.created_by), ("v-test-2", self.admin1))
