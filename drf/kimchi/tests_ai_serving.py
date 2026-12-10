"""7회차 Django ↔ FastAPI AI 서빙 연동 및 오류 처리 검증 테스트."""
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
from .models import DetectionResult, Device, InferenceEvent, InspectionJob, User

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
        self.client.force_login(self.admin)

    @patch("kimchi.services.call_fastapi_predict")
    def test_multipart_upload_calls_fastapi_and_saves_ng(self, mock_predict):
        mock_predict.return_value = (
            [{"class_id": 3, "class_name": "insect", "confidence": 0.91, "bbox": [0.1, 0.2, 0.3, 0.4]}],
            {"image_width": 640, "image_height": 640, "inference_ms": 42.5, "mean_brightness": 130.0, "blur_score": 120.0},
            55.2,
        )
        f = SimpleUploadedFile("bug.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg")
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "media/inspect/bug.jpg", "file": f},
            format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["status"], "SUCCESS")
        self.assertEqual(r.data["event"]["decision"], "NG")
        self.assertEqual(len(r.data["event"]["detections"]), 1)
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
        )
        f = SimpleUploadedFile("three.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg")
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "three.jpg", "file": f},
            format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["status"], "SUCCESS")
        self.assertEqual(r.data["event"]["decision"], "NG")
        self.assertEqual(len(r.data["event"]["detections"]), 3)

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
        )
        f = SimpleUploadedFile("clean.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg")
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "media/inspect/clean.jpg", "file": f},
            format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["status"], "SUCCESS")
        self.assertEqual(r.data["event"]["decision"], "OK")
        self.assertEqual(DetectionResult.objects.count(), 0)

    @patch("kimchi.services.call_fastapi_predict")
    def test_fastapi_unavailable_marks_job_failed_not_ok_or_ng(self, mock_predict):
        mock_predict.side_effect = AIServerError("AI_SERVER_UNAVAILABLE", "연결 거부")
        f = SimpleUploadedFile("down.jpg", b"\xff\xd8\xff\xe0fakejpeg", content_type="image/jpeg")
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "media/inspect/down.jpg", "file": f},
            format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["status"], "FAILED")
        self.assertIsNone(r.data["event"])
        self.assertIn("AI_SERVER_UNAVAILABLE", r.data["error_message"])
        self.assertEqual(InferenceEvent.objects.count(), 0)
        self.assertEqual(InspectionJob.objects.filter(status=InspectionJob.Status.FAILED).count(), 1)

    @patch("kimchi.services.call_fastapi_predict")
    def test_fastapi_invalid_image_marks_job_failed(self, mock_predict):
        mock_predict.side_effect = AIServerError("AI_INVALID_IMAGE", "유효한 이미지 파일이 아닙니다.")
        f = SimpleUploadedFile("broken.txt", b"not-image", content_type="text/plain")
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "media/inspect/broken.txt", "file": f},
            format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["status"], "FAILED")
        self.assertIsNone(r.data["event"])
        self.assertIn("AI_INVALID_IMAGE", r.data["error_message"])

    # ── 7회차 보완: Mock 경로 차단 · 이미지 보관 · 재시도 · 응답 검증 ──────────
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
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "cabbage.jpg",
             "file": SimpleUploadedFile("cabbage.jpg", image, content_type="image/jpeg")},
            format="multipart",
        )
        self.assertEqual(r.data["status"], "FAILED")
        failed = InspectionJob.objects.get(id=r.data["job_id"])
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
        mock_predict.return_value = ([], {"inference_ms": 30.0, "mean_brightness": 130.0, "blur_score": 300.0}, 50.0)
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
            return [], {"inference_ms": 30.0, "mean_brightness": 130.0, "blur_score": 300.0}, 50.0

        mock_predict.side_effect = fake_predict
        r = self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "t.jpg",
             "file": SimpleUploadedFile("t.jpg", b"\xff\xd8img", content_type="image/jpeg")},
            format="multipart",
        )
        self.assertEqual(r.data["status"], "SUCCESS")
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
            return self.client.post(
                "/api/v1/inspections/",
                {"device_id": self.device.device_id, "input_ref": "a.jpg",
                 "file": SimpleUploadedFile("a.jpg", b"\xff\xd8img", content_type="image/jpeg")},
                format="multipart",
            )

    def test_bad_fastapi_response_marks_job_failed(self):
        bad_bodies = [
            {"detections": [{"class_id": 9, "confidence": 0.9, "bbox": [0.1, 0.1, 0.2, 0.2]}]},   # 없는 Class
            {"detections": [{"class_id": 1, "confidence": 1.7, "bbox": [0.1, 0.1, 0.2, 0.2]}]},   # 신뢰도 범위 밖
            {"detections": [{"class_id": 1, "confidence": 0.9, "bbox": [100, 150, 200, 250]}]},   # 픽셀 좌표
            {"result": []},                                                                       # detections 없음
        ]
        for body in bad_bodies:
            r = self._post_with_fastapi_body(json.dumps(body).encode())
            self.assertEqual(r.status_code, status.HTTP_201_CREATED)
            self.assertEqual(r.data["status"], "FAILED", body)
            self.assertTrue(r.data["error_message"].startswith("AI_BAD_RESPONSE"), body)
        r = self._post_with_fastapi_body(b"<html>502 Bad Gateway</html>")
        self.assertTrue(r.data["error_message"].startswith("AI_BAD_RESPONSE"))
        self.assertEqual(InferenceEvent.objects.count(), 0)

    def test_valid_fastapi_response_is_judged_and_saved(self):
        body = {
            "model_key": "yolo11s_cabbage", "model_version": "exp050",
            "detections": [{"class_id": 6, "class_name": "green_onion_pepper", "confidence": 0.913,
                            "bbox": [0.2908, 0.3456, 0.3076, 0.4123]}],
            "details": {"image_width": 4848, "image_height": 2704, "inference_ms": 37.2,
                        "mean_brightness": 128.4, "blur_score": 412.7},
        }
        r = self._post_with_fastapi_body(json.dumps(body).encode())
        self.assertEqual(r.data["status"], "SUCCESS")
        self.assertEqual(r.data["event"]["decision"], "NG")
        det = DetectionResult.objects.get()
        self.assertEqual(det.detection_class_id, 6)
        self.assertAlmostEqual(det.bbox_x1, 0.2908)

    def test_input_ref_outside_media_root_is_not_read(self):
        from .services import read_inspection_image
        self.assertIsNone(read_inspection_image("../../mysite/settings.py"))
        self.assertIsNone(read_inspection_image("/etc/passwd"))
