"""7회차 Django ↔ FastAPI AI 서빙 연동 및 오류 처리 검증 테스트."""
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from .ai_client import AIServerError
from .models import DetectionResult, Device, InferenceEvent, InspectionJob, User


class AIServingIntegrationTest(APITestCase):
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
