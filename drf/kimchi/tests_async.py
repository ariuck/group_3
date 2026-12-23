"""비동기 AI 검사 파이프라인 테스트 (Redis · Worker 없이 확인 가능한 규칙).

- 접수: Job 을 PENDING 으로 커밋한 뒤 큐에 등록하고 202 + job_id 를 돌려준다 (FastAPI 는 View 에서 부르지 않음)
- 큐 등록 실패(Redis 중지): 202 가 아니라 503, Job 은 FAILED(QUEUE_ERROR), 결과 없음
- Worker 중지: Job 은 PENDING 으로 남고, Worker 가 다시 실행하면 처리된다
- 같은 Task 가 두 번 실행돼도 결과 · 검출 상세는 한 번만 저장된다
- 로그: 같은 job_id 로 View → Task → FastAPI 호출 → 저장까지 이어진다
실제 Redis · Worker · FastAPI 를 켠 검증은 docs/06 1-5 에 남긴다.
"""
import http.client
import shutil
import tempfile
import urllib.error
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError as DBOperationalError
from django.test import SimpleTestCase, override_settings
from kombu.exceptions import OperationalError
from rest_framework import status
from rest_framework.test import APITestCase

from .ai_client import AIServerError, call_fastapi_predict
from .testing import login_jwt
from .models import DetectionResult, Device, InferenceEvent, InspectionJob, User
from .tasks import run_inspection_job

TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="kimchi_test_async_")
NG_RESULT = (
    [{"class_id": 3, "class_name": "insect", "confidence": 0.91, "bbox": [0.1, 0.2, 0.3, 0.4]}],
    {"inference_ms": 40.0, "mean_brightness": 130.0, "blur_score": 300.0},
    55.0,
    {"model_key": "yolo11s_cabbage", "model_version": "exp050"},
)


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT, AI_ALLOW_MANUAL_DETECTIONS=False, INSPECTION_ASYNC=True)
class AsyncInspectionTest(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.admin = User.objects.create_user(
            username="async_admin", password="password123!", is_active=True, is_staff=True,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        self.device = Device.objects.filter(is_active=True).first()
        login_jwt(self.client, self.admin)

    def _post(self, name="a.jpg"):
        return self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": name,
             "file": SimpleUploadedFile(name, b"\xff\xd8img", content_type="image/jpeg")},
            format="multipart",
        )

    @patch("kimchi.services.call_fastapi_predict")
    def test_accept_commits_pending_job_before_enqueue_and_returns_202(self, mock_predict):
        """View 는 Job(PENDING)을 먼저 저장하고, job_id 만 큐에 보낸 뒤 바로 202 로 응답한다."""
        seen = {}

        def fake_apply_async(args, task_id, **kwargs):
            job = InspectionJob.objects.get(id=args[0])   # 큐 등록 시점에 이미 DB 에 있어야 한다
            seen.update(status=job.status, args=args, task_id=task_id)

        with patch("kimchi.tasks.run_inspection_job.apply_async", side_effect=fake_apply_async):
            r = self._post()
        self.assertEqual(r.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(r.data["status"], "PENDING")
        self.assertEqual(seen["status"], InspectionJob.Status.PENDING)
        self.assertEqual(seen["args"], [r.data["job_id"]])        # 큐에는 job_id 문자열만
        self.assertEqual(seen["task_id"], r.data["job_id"])       # Celery task_id = job_id
        job = InspectionJob.objects.get(id=r.data["job_id"])
        self.assertEqual(str(job.request_id), r.data["request_id"])
        mock_predict.assert_not_called()                          # View 에서는 FastAPI 를 부르지 않는다
        self.assertEqual(InferenceEvent.objects.count(), 0)

    @patch("kimchi.services.call_fastapi_predict")
    def test_queue_failure_returns_503_and_marks_job_failed(self, mock_predict):
        """Redis 가 꺼져 큐 등록에 실패하면 접수 성공(202)으로 응답하지 않는다."""
        with patch("kimchi.tasks.run_inspection_job.apply_async",
                   side_effect=OperationalError("Error 111 connecting to 127.0.0.1:6379")):
            r = self._post()
        self.assertEqual(r.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(r.data["code"], "QUEUE_UNAVAILABLE")
        job = InspectionJob.objects.get(id=r.data["job_id"])
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        self.assertTrue(job.error_message.startswith("QUEUE_ERROR"))
        self.assertEqual(InferenceEvent.objects.count(), 0)
        mock_predict.assert_not_called()

    @patch("kimchi.services.call_fastapi_predict")
    def test_worker_down_keeps_job_pending_then_processes_on_restart(self, mock_predict):
        """Worker 가 꺼져 있으면 Job 은 PENDING 으로 남고(화면은 '대기 중'), Worker 가 실행하면 끝까지 처리된다."""
        mock_predict.return_value = NG_RESULT
        with patch("kimchi.tasks.run_inspection_job.apply_async"):   # 큐에는 들어갔지만 실행할 Worker 가 없음
            r = self._post()
        job_id = r.data["job_id"]
        self.assertEqual(self.client.get(f"/api/v1/jobs/{job_id}/").data["status"], "PENDING")

        run_inspection_job(job_id)   # Worker 재시작 후 같은 메시지를 처리
        job = self.client.get(f"/api/v1/jobs/{job_id}/").data
        self.assertEqual(job["status"], "SUCCESS")
        self.assertIsNotNone(job["event_id"])
        for key in ("queue_wait", "ai_http", "db_save", "total"):
            self.assertIn(key, job["durations_ms"])

    @patch("kimchi.services.call_fastapi_predict")
    def test_same_task_twice_saves_result_once(self, mock_predict):
        """같은 job_id 가 두 번 실행돼도(메시지 중복 · 수동 재실행) FastAPI 호출 · 결과 저장은 한 번뿐이다."""
        mock_predict.return_value = NG_RESULT
        with patch("kimchi.tasks.run_inspection_job.apply_async"):
            job_id = self._post().data["job_id"]
        run_inspection_job(job_id)
        run_inspection_job(job_id)
        mock_predict.assert_called_once()
        self.assertEqual(InferenceEvent.objects.filter(job_id=job_id).count(), 1)
        self.assertEqual(DetectionResult.objects.count(), 1)

    def _pending_job(self):
        with patch("kimchi.tasks.run_inspection_job.apply_async"):
            return InspectionJob.objects.get(id=self._post().data["job_id"])

    @patch("kimchi.services.call_fastapi_predict")
    def test_ai_server_down_goes_back_to_pending_then_succeeds(self, mock_predict):
        """AI 서버가 꺼져 있으면 FAILED 가 아니라 PENDING 으로 되돌리고, 기다렸다 다시 시도해 한 번만 저장한다."""
        mock_predict.side_effect = [AIServerError("AI_SERVER_UNAVAILABLE", "down", retryable=True), NG_RESULT]
        job = self._pending_job()
        with patch("kimchi.tasks.run_inspection_job.apply_async") as again:
            run_inspection_job(str(job.id))
        job.refresh_from_db()
        self.assertEqual(job.status, InspectionJob.Status.PENDING)
        self.assertEqual(again.call_args.kwargs["countdown"], 5)
        self.assertEqual(again.call_args.kwargs["task_id"], str(job.id))
        queue_wait = job.durations_ms["queue_wait"]

        run_inspection_job(*again.call_args.kwargs["args"], **again.call_args.kwargs["kwargs"])
        job.refresh_from_db()
        self.assertEqual(job.status, InspectionJob.Status.SUCCESS)
        self.assertEqual(job.durations_ms["queue_wait"], queue_wait)   # 처음 큐에서 기다린 시간을 유지
        self.assertEqual(InferenceEvent.objects.filter(job=job).count(), 1)

    @patch("kimchi.services.call_fastapi_predict")
    def test_ai_server_down_for_long_ends_in_failed(self, mock_predict):
        """정한 횟수를 모두 실패하면 FAILED. 끝없이 다시 시도하지 않는다 (처음 1번 + 재시도 6번)."""
        mock_predict.side_effect = AIServerError("AI_SERVER_UNAVAILABLE", "down", retryable=True)
        job = self._pending_job()
        run_inspection_job(str(job.id))   # 테스트에서는 apply_async 가 기다리지 않고 바로 실행된다
        job.refresh_from_db()
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        self.assertTrue(job.error_message.startswith("AI_SERVER_UNAVAILABLE"))
        self.assertEqual(mock_predict.call_count, 7)

    @patch("kimchi.services.call_fastapi_predict")
    def test_other_ai_errors_fail_without_retry(self, mock_predict):
        mock_predict.side_effect = AIServerError("AI_TIMEOUT", "slow")
        job = self._pending_job()
        run_inspection_job(str(job.id))
        job.refresh_from_db()
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        mock_predict.assert_called_once()

    @patch("kimchi.services.call_fastapi_predict", return_value=NG_RESULT)
    def test_db_connection_failure_at_start_is_retried(self, _):
        """작업을 꺼낸 순간 DB 에 연결하지 못해도 메시지를 잃지 않는다 (PENDING 에 멈추지 않음)."""
        job = self._pending_job()
        real_filter, calls = InspectionJob.objects.filter, []

        def fail_first(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise DBOperationalError("too many clients already")
            return real_filter(*args, **kwargs)

        with patch.object(InspectionJob.objects, "filter", side_effect=fail_first):
            run_inspection_job.apply(args=[str(job.id)], throw=False)   # 실제 Worker 처럼 재시도 신호를 처리한다
        job.refresh_from_db()
        self.assertEqual(job.status, InspectionJob.Status.SUCCESS)
        self.assertGreater(len(calls), 1)

    @patch("kimchi.services.call_fastapi_predict")
    def test_retry_publish_failure_marks_job_failed(self, mock_predict):
        """다시 등록하지 못하면(Redis 중지) PENDING 에 멈추지 않고 FAILED 로 끝난다."""
        mock_predict.side_effect = AIServerError("AI_SERVER_UNAVAILABLE", "down", retryable=True)
        job = self._pending_job()
        with patch("kimchi.tasks.run_inspection_job.apply_async", side_effect=OperationalError("down")):
            run_inspection_job(str(job.id))
        job.refresh_from_db()
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        self.assertTrue(job.error_message.startswith("QUEUE_ERROR"))

    def test_task_with_unknown_job_id_is_skipped(self):
        run_inspection_job("00000000-0000-0000-0000-000000000000")   # 예외 없이 건너뛴다
        self.assertEqual(InspectionJob.objects.count(), 0)

    @patch("kimchi.services.call_fastapi_predict")
    def test_retry_uses_queue_and_reports_queue_failure(self, mock_predict):
        failed = InspectionJob.objects.create(
            device=self.device, user=self.admin, status=InspectionJob.Status.FAILED,
            input_ref="inspect/x.jpg", error_message="AI_TIMEOUT",
        )
        with patch("kimchi.tasks.run_inspection_job.apply_async", side_effect=OperationalError("down")):
            r = self.client.post(f"/api/v1/jobs/{failed.id}/retry/")
        self.assertEqual(r.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(InspectionJob.objects.get(retry_of=failed).status, InspectionJob.Status.FAILED)
        mock_predict.assert_not_called()

    @override_settings(INSPECTION_ASYNC=False)
    @patch("kimchi.services.call_fastapi_predict")
    def test_sync_mode_still_returns_result_directly(self, mock_predict):
        """INSPECTION_ASYNC=0 (동기 방식): 비교 측정용으로 요청 안에서 추론 · 저장하고 201 로 결과를 준다."""
        mock_predict.return_value = NG_RESULT
        with patch("kimchi.tasks.run_inspection_job.apply_async") as mock_enqueue:
            r = self._post()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["event"]["decision"], "NG")
        mock_enqueue.assert_not_called()

    @patch("kimchi.services.call_fastapi_predict")
    def test_logs_follow_one_job_id_from_view_to_save(self, mock_predict):
        mock_predict.return_value = NG_RESULT
        with self.assertLogs("kimchi", level="INFO") as logs:
            r = self._post()
        job_id = r.data["job_id"]
        events = [line.split("event=")[1].split()[0] for line in logs.output if f"job_id={job_id}" in line]
        for expected in ("job.created", "queue.publish.ok", "task.start", "inspection.run.start",
                         "db.save.done", "task.done", "inspection.accepted"):
            self.assertIn(expected, events)
        self.assertFalse(any("password" in line.lower() for line in logs.output))


class RetryableErrorTest(SimpleTestCase):
    """자동 재시도 대상은 '서버가 꺼졌거나 준비 중' 인 오류뿐이다."""

    def _error(self, exc):
        with patch("kimchi.ai_client.urllib.request.urlopen", side_effect=exc), self.assertRaises(AIServerError) as ctx:
            call_fastapi_predict(b"img")
        return ctx.exception.code, ctx.exception.retryable

    def test_which_errors_are_retryable(self):
        http_error = lambda code: urllib.error.HTTPError("http://ai", code, "err", {}, None)
        cases = [
            (urllib.error.URLError(ConnectionRefusedError(111, "refused")), ("AI_SERVER_UNAVAILABLE", True)),
            (http.client.RemoteDisconnected("closed"), ("AI_SERVER_UNAVAILABLE", True)),
            (http.client.IncompleteRead(b""), ("AI_SERVER_UNAVAILABLE", True)),
            (http_error(503), ("AI_MODEL_NOT_READY", True)),
            (http_error(500), ("AI_SERVER_ERROR", False)),
            (http_error(400), ("AI_INVALID_IMAGE", False)),
            (TimeoutError(), ("AI_TIMEOUT", False)),
            (urllib.error.URLError(TimeoutError()), ("AI_TIMEOUT", False)),
        ]
        for exc, expected in cases:
            with self.subTest(exc=repr(exc)):
                self.assertEqual(self._error(exc), expected)
