"""10회차 검수에서 찾은 예외 상황 테스트 — 활성 기준 전환 · 동시 재시도 · 멈춘 Job 정리."""
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase, override_settings, skipUnlessDBFeature
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import AIModel, DecisionRule, Device, InspectionJob, User
from .tasks import run_inspection_job
from .testing import login_jwt


class ActivateWithListFilterTest(TestCase):
    """관리 화면 목록에 '사용 중' 필터를 건 채 전환해도 활성 행은 항상 1개다."""

    def setUp(self):
        self.client.force_login(User.objects.create_superuser("filter_admin", password="password123!"))

    def _activate(self, model, action, obj, active_filter):
        url = reverse(f"admin:kimchi_{model._meta.model_name}_changelist")
        r = self.client.post(f"{url}?is_active__exact={active_filter}", {"action": action, "_selected_action": [obj.pk]})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(list(model.objects.filter(is_active=True)), [obj])

    def test_activate_current_one_with_active_filter(self):
        self._activate(DecisionRule, "activate_rule", DecisionRule.objects.get(is_active=True), 1)
        self._activate(AIModel, "activate_model", AIModel.objects.get(is_active=True), 1)

    def test_activate_new_one_with_inactive_filter(self):
        rule = DecisionRule.objects.create(version="v-new", is_active=False)
        model = AIModel.objects.create(model_key="yolo11s_cabbage", version="exp-new", name="new", is_active=False)
        self._activate(DecisionRule, "activate_rule", rule, 0)
        self._activate(AIModel, "activate_model", model, 0)


@override_settings(INSPECTION_ASYNC=True)
class RetryAndStuckJobTest(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="recovery_admin", password="password123!", is_active=True, is_staff=True,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        self.device = Device.objects.filter(is_active=True).first()
        login_jwt(self.client, self.admin)

    def _job(self, status, minutes_ago=60):
        return InspectionJob.objects.create(
            device=self.device, status=status, input_ref="inspect/x.jpg",
            created_at=timezone.now() - timedelta(minutes=minutes_ago),
        )

    def _run(self, *args, active=()):
        out = StringIO()
        with patch("kimchi.management.commands.fail_stuck_jobs.active_job_ids", return_value=set(active)):
            call_command("fail_stuck_jobs", *args, stdout=out)
        return out.getvalue()

    def _retry(self, job):
        with patch("kimchi.tasks.run_inspection_job.apply_async"):
            return self.client.post(f"/api/v1/jobs/{job.id}/retry/")

    def test_second_retry_is_rejected(self):
        job = self._job("FAILED")
        self.assertEqual(self._retry(job).status_code, 202)
        r = self._retry(job)
        self.assertEqual((r.status_code, r.data["code"]), (409, "ALREADY_RETRIED"))
        self.assertEqual(job.retries.count(), 1)

    @skipUnlessDBFeature("has_select_for_update")
    def test_retry_locks_original_job(self):
        """동시 재시도는 원래 Job 행 잠금으로 막는다 (PostgreSQL)."""
        job = self._job("FAILED")
        with CaptureQueriesContext(connection) as queries:
            self._retry(job)
        self.assertTrue(any("FOR UPDATE" in q["sql"] for q in queries.captured_queries))

    def test_stuck_running_job_can_be_retried_after_cleanup(self):
        job = self._job("RUNNING")
        self.assertEqual(self._retry(job).data["code"], "NOT_RETRYABLE")
        self._run()
        job.refresh_from_db()
        self.assertEqual(job.status, "FAILED")
        self.assertTrue(job.error_message.startswith("STUCK_JOB"))
        listed = self.client.get("/api/v1/review/?type=failed").data["results"]
        self.assertIn(str(job.id), [str(row["id"]) for row in listed])
        self.assertEqual(self._retry(job).status_code, 202)

    def test_cleanup_skips_active_recent_pending_and_dry_run(self):
        active, recent, pending = self._job("RUNNING"), self._job("RUNNING", 5), self._job("PENDING")
        self._run(active=[str(active.id)])
        self._run("--include-pending", "--dry-run")
        for job, expected in ((active, "RUNNING"), (recent, "RUNNING"), (pending, "PENDING")):
            job.refresh_from_db()
            self.assertEqual(job.status, expected)

    @patch("kimchi.services.call_fastapi_predict")
    def test_cleaned_pending_job_is_not_run_by_late_message(self, mock_predict):
        job = self._job("PENDING")
        self._run("--include-pending")
        run_inspection_job(str(job.id))   # 늦게 도착한 큐 메시지
        job.refresh_from_db()
        self.assertEqual(job.status, "FAILED")
        mock_predict.assert_not_called()

    def test_cleanup_stops_when_worker_state_is_unknown(self):
        job = self._job("RUNNING")
        with patch("kimchi.management.commands.fail_stuck_jobs.active_job_ids", side_effect=OSError("redis down")):
            with self.assertRaises(CommandError):
                call_command("fail_stuck_jobs", stdout=StringIO())
        job.refresh_from_db()
        self.assertEqual(job.status, "RUNNING")
