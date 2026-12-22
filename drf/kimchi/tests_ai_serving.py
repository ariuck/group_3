"""Django ↔ FastAPI AI 서빙 연동 및 오류 처리 검증 테스트.

검사 요청은 202 접수 → Celery Task 실행 흐름이다. 테스트에서는 CELERY_TASK_ALWAYS_EAGER 로
Task 가 바로 실행되므로, 접수 응답 뒤 작업 상태 API(I-05)와 결과 API(I-04)로 최종 결과를 확인한다.
"""
import io
import json
import shutil
import tempfile
from unittest.mock import patch

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .ai_client import AIServerError
from .testing import login_jwt
from .models import DetectionResult, Device, InferenceEvent, InspectionJob, User

# FastAPI /predict 가 알려 주는 실제 추론 모델 (call_fastapi_predict 의 4번째 반환값)
MODEL_REF = {"model_key": "yolo11s_cabbage", "model_version": "exp050"}

TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="kimchi_test_media_")


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT, AI_ALLOW_MANUAL_DETECTIONS=False)
class AIServingIntegrationTest(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.admin = User.objects.create_user(
            username="ai_admin",
            password="password123!",
            is_active=True,
            is_staff=True,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        self.device = Device.objects.filter(is_active=True).first()
        login_jwt(self.client, self.admin)

    def _inspect(self, filename, content, content_type="image/jpeg", input_ref=None):
        """검사 접수(202) → 작업 상태 조회 → (있으면) 결과 조회. (job, event) 를 돌려준다."""
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": input_ref or filename,
             "file": SimpleUploadedFile(filename, content, content_type=content_type)},
            format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_202_ACCEPTED, r.data)
        self.assertEqual(r.data["status_url"], f"/api/v1/jobs/{r.data['job_id']}/")
        job = self.client.get(r.data["status_url"]).data
        event = self.client.get(f"/api/v1/events/{job['event_id']}/").data if job["event_id"] else None
        return job, event

    @patch("kimchi.services.call_fastapi_predict")
    def test_multipart_upload_calls_fastapi_and_saves_ng(self, mock_predict):
        mock_predict.return_value = (
            [{"class_id": 3, "class_name": "insect", "confidence": 0.91, "bbox": [0.1, 0.2, 0.3, 0.4]}],
            {"image_width": 640, "image_height": 640, "inference_ms": 42.5, "mean_brightness": 130.0, "blur_score": 120.0},
            55.2,
            MODEL_REF,
        )
        job, event = self._inspect("bug.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg", input_ref="media/inspect/bug.jpg")
        self.assertEqual(job["status"], "SUCCESS")
        self.assertEqual(event["decision"], "NG")
        self.assertEqual(len(event["detections"]), 1)
        self.assertEqual(DetectionResult.objects.count(), 1)
        mock_predict.assert_called_once()

    @patch("kimchi.services.call_fastapi_predict")
    def test_three_detections_save_one_event_and_three_details(self, mock_predict):
        """검출 3개 고정 응답 → 검사 결과(Event) 1건 · 검출 상세(DetectionResult) 3건이 한 Job 에 연결돼 저장된다."""
        detections = [
            {"class_id": 1, "class_name": "plastic_stone_metal", "confidence": 0.88, "bbox": [0.10, 0.10, 0.15, 0.15]},
            {"class_id": 2, "class_name": "branch", "confidence": 0.74, "bbox": [0.40, 0.50, 0.48, 0.53]},
            {"class_id": 6, "class_name": "green_onion_pepper", "confidence": 0.66, "bbox": [0.70, 0.30, 0.76, 0.36]},
        ]
        mock_predict.return_value = (
            detections,
            {"image_width": 4848, "image_height": 2704, "inference_ms": 120.0, "mean_brightness": 140.0, "blur_score": 150.0},
            130.0,
            MODEL_REF,
        )
        job, event = self._inspect("three.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg", input_ref="three.jpg")
        self.assertEqual(job["status"], "SUCCESS")
        self.assertEqual(event["decision"], "NG")
        self.assertEqual(len(event["detections"]), 3)

        self.assertEqual(InspectionJob.objects.count(), 1)
        self.assertEqual(InferenceEvent.objects.count(), 1)
        event = InferenceEvent.objects.get()
        self.assertEqual(event.job_id, InspectionJob.objects.get().pk)
        details = DetectionResult.objects.filter(inference_event=event)
        self.assertEqual(details.count(), 3)
        self.assertEqual(DetectionResult.objects.count(), 3)
        self.assertEqual(sorted(details.values_list("detection_class_id", flat=True)), [1, 2, 6])

    @patch("kimchi.services.call_fastapi_predict")
    def test_multipart_upload_empty_detections_saves_ok(self, mock_predict):
        mock_predict.return_value = (
            [],
            {"image_width": 640, "image_height": 640, "inference_ms": 38.0, "mean_brightness": 135.0, "blur_score": 140.0},
            44.0,
            MODEL_REF,
        )
        job, event = self._inspect("clean.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg", input_ref="media/inspect/clean.jpg")
        self.assertEqual(job["status"], "SUCCESS")
        self.assertEqual(event["decision"], "OK")
        self.assertEqual(DetectionResult.objects.count(), 0)

    @patch("kimchi.services.call_fastapi_predict")
    def test_fastapi_unavailable_marks_job_failed_not_ok_or_ng(self, mock_predict):
        mock_predict.side_effect = AIServerError("AI_SERVER_UNAVAILABLE", "연결 거부")
        job, event = self._inspect("down.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg", input_ref="media/inspect/down.jpg")
        self.assertEqual(job["status"], "FAILED")
        self.assertIsNone(event)
        self.assertIn("AI_SERVER_UNAVAILABLE", job["error_message"])
        self.assertEqual(InferenceEvent.objects.count(), 0)
        self.assertEqual(InspectionJob.objects.filter(status=InspectionJob.Status.FAILED).count(), 1)

    @patch("kimchi.services.call_fastapi_predict")
    def test_fastapi_invalid_image_marks_job_failed(self, mock_predict):
        mock_predict.side_effect = AIServerError("AI_INVALID_IMAGE", "유효한 이미지 파일이 아닙니다.")
        job, event = self._inspect("broken.txt", b"not-image", content_type="text/plain", input_ref="media/inspect/broken.txt")
        self.assertEqual(job["status"], "FAILED")
        self.assertIsNone(event)
        self.assertIn("AI_INVALID_IMAGE", job["error_message"])

    # ── Mock 경로 차단 · 이미지 보관 · 재시도 · 응답 검증 ──────────
    @patch("kimchi.services.call_fastapi_predict")
    def test_no_image_is_rejected_and_never_saved_as_ok(self, mock_predict):
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "media/inspect/none.jpg"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(r.data["code"], "IMAGE_REQUIRED")
        self.assertEqual(InspectionJob.objects.count(), 0)
        self.assertEqual(InferenceEvent.objects.count(), 0)
        mock_predict.assert_not_called()

    @patch("kimchi.services.call_fastapi_predict")
    def test_manual_detections_are_rejected_outside_tests(self, mock_predict):
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "x.jpg", "detections": []},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(r.data["code"], "MANUAL_INPUT_DISABLED")
        self.assertEqual(InferenceEvent.objects.count(), 0)
        mock_predict.assert_not_called()

    @patch("kimchi.services.call_fastapi_predict")
    def test_uploaded_image_is_stored_and_retry_resends_same_image(self, mock_predict):
        image = b"\xff\xd8\xff\xe0kimchi-image-bytes"
        mock_predict.side_effect = AIServerError("AI_SERVER_UNAVAILABLE", "연결 거부")
        job, _ = self._inspect("cabbage.jpg", image)
        self.assertEqual(job["status"], "FAILED")
        failed = InspectionJob.objects.get(id=job["id"])
        # 서버가 만든 이름으로 MEDIA_ROOT/inspect/ 에 실제 파일이 남는다
        self.assertTrue(failed.input_ref.startswith("inspect/"))
        self.assertTrue(failed.input_ref.endswith(".jpg"))
        self.assertTrue(default_storage.exists(failed.input_ref))

        # R-03 재시도: 저장된 같은 이미지를 FastAPI 로 다시 보내 실제 판정
        mock_predict.side_effect = None
        mock_predict.return_value = (
            [{"class_id": 1, "class_name": "plastic_stone_metal", "confidence": 0.88, "bbox": [0.1, 0.1, 0.2, 0.2]}],
            {"inference_ms": 37.0, "mean_brightness": 130.0, "blur_score": 300.0},
            80.0,
            MODEL_REF,
        )
        r_retry = self.client.post(f"/api/v1/jobs/{failed.id}/retry/")
        self.assertEqual(r_retry.status_code, status.HTTP_202_ACCEPTED)
        new_job = InspectionJob.objects.get(retry_of=failed)
        self.assertEqual(new_job.status, InspectionJob.Status.SUCCESS)
        self.assertEqual(new_job.input_ref, failed.input_ref)
        self.assertEqual(mock_predict.call_args.kwargs["file_bytes"], image)
        self.assertEqual(InferenceEvent.objects.get(job=new_job).decision, InferenceEvent.Decision.NG)

    @patch("kimchi.services.call_fastapi_predict")
    def test_retry_without_stored_image_fails_instead_of_mock_ok(self, mock_predict):
        failed = InspectionJob.objects.create(
            device=self.device, user=self.admin, status=InspectionJob.Status.FAILED,
            input_ref="media/inspect/missing.jpg", error_message="AI_TIMEOUT",
        )
        r = self.client.post(f"/api/v1/jobs/{failed.id}/retry/")
        self.assertEqual(r.status_code, status.HTTP_202_ACCEPTED)
        new_job = InspectionJob.objects.get(retry_of=failed)
        self.assertEqual(new_job.status, InspectionJob.Status.FAILED)
        self.assertTrue(new_job.error_message.startswith("IMAGE_NOT_FOUND"))
        self.assertEqual(InferenceEvent.objects.count(), 0)
        mock_predict.assert_not_called()

    @patch("kimchi.services.call_fastapi_predict")
    def test_retry_twice_is_rejected(self, mock_predict):
        """같은 FAILED Job 을 두 번 재시도하면(더블클릭) 두 번째는 409 이고 AI 호출도 한 번뿐이다."""
        default_storage.save("inspect/retry_twice.jpg", io.BytesIO(b"\xff\xd8img"))
        failed = InspectionJob.objects.create(
            device=self.device, user=self.admin, status=InspectionJob.Status.FAILED,
            input_ref="inspect/retry_twice.jpg", error_message="AI_TIMEOUT",
        )
        mock_predict.return_value = ([], {"inference_ms": 30.0, "mean_brightness": 130.0, "blur_score": 300.0}, 50.0, MODEL_REF)
        r1 = self.client.post(f"/api/v1/jobs/{failed.id}/retry/")
        r2 = self.client.post(f"/api/v1/jobs/{failed.id}/retry/")
        self.assertEqual(r1.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(r2.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(r2.data["code"], "ALREADY_RETRIED")
        self.assertEqual(InspectionJob.objects.filter(retry_of=failed).count(), 1)
        mock_predict.assert_called_once()

    @patch("kimchi.services.call_fastapi_predict")
    def test_fastapi_call_runs_outside_db_transaction(self, mock_predict):
        """FastAPI 를 기다리는 동안 트랜잭션(쓰기 잠금)을 잡지 않고, Job 은 이미 RUNNING 으로 저장돼 있다."""
        from django.db import connection

        base_depth = len(connection.savepoint_ids)   # TestCase 자체가 여는 트랜잭션 깊이
        seen = {}

        def fake_predict(**kwargs):
            seen["depth"] = len(connection.savepoint_ids)
            seen["status"] = InspectionJob.objects.get(id=kwargs["job_id"]).status
            return [], {"inference_ms": 30.0, "mean_brightness": 130.0, "blur_score": 300.0}, 50.0, MODEL_REF

        mock_predict.side_effect = fake_predict
        job, _ = self._inspect("t.jpg", b"\xff\xd8img")
        self.assertEqual(job["status"], "SUCCESS")
        self.assertEqual(seen["depth"], base_depth)
        self.assertEqual(seen["status"], InspectionJob.Status.RUNNING)

    def test_save_error_marks_job_failed_not_running(self):
        """결과 저장 중 오류가 나면 Event 는 롤백되고 Job 은 RUNNING 이 아니라 FAILED 로 남는다."""
        from .models import DecisionRule
        from .services import execute_inspection

        DecisionRule.objects.update(is_active=False)   # 활성 규칙 없음 → 저장 단계에서 예외
        with self.assertRaises(DecisionRule.DoesNotExist):
            execute_inspection(device=self.device, input_ref="x.jpg", user=self.admin, raw_detections=[])
        job = InspectionJob.objects.get()
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        self.assertTrue(job.error_message.startswith("SAVE_ERROR"))
        self.assertEqual(InferenceEvent.objects.count(), 0)

    def _post_with_fastapi_body(self, body: bytes):
        with patch("kimchi.ai_client.urllib.request.urlopen", return_value=io.BytesIO(body)):
            return self._inspect("a.jpg", b"\xff\xd8img")

    def test_bad_fastapi_response_marks_job_failed(self):
        ok_det = [{"class_id": 1, "confidence": 0.9, "bbox": [0.1, 0.1, 0.2, 0.2]}]
        bad_bodies = [   # 모델 정보는 정상으로 넣어, 각 줄이 자기 이유로 거부되는지 본다
            {**MODEL_REF, "detections": [{"class_id": 9, "confidence": 0.9, "bbox": [0.1, 0.1, 0.2, 0.2]}]},   # 없는 Class
            {**MODEL_REF, "detections": [{"class_id": 1, "confidence": 1.7, "bbox": [0.1, 0.1, 0.2, 0.2]}]},   # 확신도 범위 밖
            {**MODEL_REF, "detections": [{"class_id": 1, "confidence": 0.9, "bbox": [100, 150, 200, 250]}]},   # 픽셀 좌표
            {**MODEL_REF, "result": []},                                                                       # detections 없음
            {"detections": ok_det},                                                     # 모델 정보 없음
            {"model_key": "yolo11s_cabbage", "model_version": "", "detections": ok_det},   # 모델 버전 빈 값
            {"model_key": 7, "model_version": "exp050", "detections": ok_det},             # 모델 키가 문자열 아님
        ]
        for body in bad_bodies:
            job, event = self._post_with_fastapi_body(json.dumps(body).encode())
            self.assertEqual(job["status"], "FAILED", body)
            self.assertIsNone(event)
            self.assertTrue(job["error_message"].startswith("AI_BAD_RESPONSE"), body)
        job, _ = self._post_with_fastapi_body(b"<html>502 Bad Gateway</html>")
        self.assertTrue(job["error_message"].startswith("AI_BAD_RESPONSE"))
        self.assertEqual(InferenceEvent.objects.count(), 0)

    def test_valid_fastapi_response_is_judged_and_saved(self):
        body = {
            "model_key": "yolo11s_cabbage", "model_version": "exp050",
            "detections": [{"class_id": 6, "class_name": "green_onion_pepper", "confidence": 0.913,
                            "bbox": [0.2908, 0.3456, 0.3076, 0.4123]}],
            "details": {"image_width": 4848, "image_height": 2704, "inference_ms": 37.2,
                        "mean_brightness": 128.4, "blur_score": 412.7},
        }
        job, event = self._post_with_fastapi_body(json.dumps(body).encode())
        self.assertEqual(job["status"], "SUCCESS")
        self.assertEqual(event["decision"], "NG")
        det = DetectionResult.objects.get()
        self.assertEqual(det.detection_class_id, 6)
        self.assertAlmostEqual(det.bbox_x1, 0.2908)
        self.assertEqual(event["ai_model"], "yolo11s_cabbage:exp050")

    def _fastapi_body(self, model_key, model_version):
        return json.dumps({
            "model_key": model_key, "model_version": model_version,
            "detections": [{"class_id": 1, "class_name": "plastic_stone_metal", "confidence": 0.9,
                            "bbox": [0.1, 0.1, 0.2, 0.2]}],
            "details": {"inference_ms": 30.0, "mean_brightness": 130.0, "blur_score": 300.0},
        }).encode()

    def test_event_records_model_that_fastapi_actually_ran(self):
        """DB 활성 모델(exp050)과 FastAPI 가 띄운 모델(exp051)이 다르면, 실제 추론한 exp051 로 기록한다."""
        from .models import AIModel
        other = AIModel.objects.create(model_key="yolo11s_cabbage", version="exp051", name="v2", is_active=False)
        with self.assertLogs("kimchi.services", level="WARNING") as logs:
            job, event = self._post_with_fastapi_body(self._fastapi_body("yolo11s_cabbage", "exp051"))
        self.assertEqual(job["status"], "SUCCESS")
        self.assertEqual(event["ai_model"], "yolo11s_cabbage:exp051")
        self.assertEqual(InferenceEvent.objects.get().ai_model, other)
        self.assertTrue(any("ai_model.not_active" in line for line in logs.output))

    def test_unregistered_fastapi_model_is_saved_as_null_not_active_model(self):
        """AIModel 에 없는 모델이면 활성 모델 이름을 빌려 쓰지 않고 NULL 로 둔다 (검사 자체는 성공)."""
        with self.assertLogs("kimchi.services", level="WARNING") as logs:
            job, event = self._post_with_fastapi_body(self._fastapi_body("yolo11s_cabbage", "exp999"))
        self.assertEqual(job["status"], "SUCCESS")
        self.assertIsNone(event["ai_model"])
        self.assertIsNone(InferenceEvent.objects.get().ai_model_id)
        self.assertTrue(any("ai_model.unregistered" in line and "exp999" in line for line in logs.output))

    def test_input_ref_outside_media_root_is_not_read(self):
        from .services import read_inspection_image
        self.assertIsNone(read_inspection_image("../../mysite/settings.py"))
        self.assertIsNone(read_inspection_image("/etc/passwd"))


class FastAPIErrorLogTest(APITestCase):
    """FastAPI 호출 실패도 다른 파이프라인 로그처럼 event=fastapi.error 한 줄로 남는다 (job_id · error_code 로 검색)."""

    def _call(self, side_effect):
        import urllib.error  # noqa: F401  (side_effect 생성용)
        from .ai_client import call_fastapi_predict
        with patch("kimchi.ai_client.urllib.request.urlopen", side_effect=side_effect), \
                self.assertLogs("kimchi.ai_client", level="WARNING") as logs, \
                self.assertRaises(AIServerError) as ctx:
            call_fastapi_predict(b"\xff\xd8img", job_id="job-err-1")
        line = logs.output[-1]
        return ctx.exception.code, line

    def test_each_failure_is_logged_as_fastapi_error_with_same_code(self):
        import urllib.error
        cases = [
            (TimeoutError(), "AI_TIMEOUT", "timeout_s="),
            (urllib.error.URLError(TimeoutError()), "AI_TIMEOUT", "timeout_s="),
            (urllib.error.URLError("Connection refused"), "AI_SERVER_UNAVAILABLE", "reason=Connection refused"),
            (urllib.error.HTTPError("http://ai/predict", 503, "x", {}, io.BytesIO(b'{"detail": "model\\nnot ready"}')),
             "AI_MODEL_NOT_READY", "http_status=503"),
            (RuntimeError("boom"), "AI_SERVER_ERROR", "detail=RuntimeError: boom"),
        ]
        for side_effect, code, field in cases:
            raised, line = self._call(side_effect)
            self.assertEqual(raised, code)
            self.assertIn("event=fastapi.error job_id=job-err-1", line)
            self.assertIn(f"code={code}", line)
            self.assertIn(field, line)
            self.assertIn("ai_http_ms=", line)
        # 서버가 준 detail 의 줄바꿈은 한 줄로 합쳐져 key=value 형식이 깨지지 않는다
        _, line = self._call(urllib.error.HTTPError("http://ai/predict", 503, "x", {},
                                                    io.BytesIO(b'{"detail": "model\\nnot ready"}')))
        self.assertIn("detail=model not ready", line.splitlines()[0])