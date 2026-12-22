"""모니터링 실험 옵션(요청별 지연 · 강제 오류) 테스트.

- 허용하지 않은 서버(기본값)는 400 으로 거절하고 Job 을 만들지 않는다
- 허용한 서버는 옵션을 View → Task → FastAPI 헤더까지 그대로 넘긴다
- 일반 검사는 큐 메시지 · FastAPI 헤더에 실험 값이 들어가지 않는다
"""
import json
import shutil
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Device, InspectionJob, User
from .testing import login_jwt

TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="kimchi_test_experiment_")
PREDICT_BODY = {
    "model_key": "yolo11s_cabbage", "model_version": "exp050", "detections": [],
    "details": {"inference_ms": 40.0, "mean_brightness": 130.0, "blur_score": 300.0},
}


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(PREDICT_BODY).encode("utf-8")


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT, AI_ALLOW_MANUAL_DETECTIONS=False, INSPECTION_ASYNC=True,
                   AI_ALLOW_EXPERIMENT_OPTIONS=True)
class ExperimentOptionsTest(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        admin = User.objects.create_user(
            username="exp_admin", password="password123!", is_active=True, is_staff=True,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        self.device = Device.objects.filter(is_active=True).first()
        login_jwt(self.client, admin)

    def _post(self, **headers):
        return self.client.post(
            "/api/v1/inspections/",
            {"device_id": self.device.device_id, "input_ref": "a.jpg",
             "file": SimpleUploadedFile("a.jpg", b"\xff\xd8img", content_type="image/jpeg")},
            format="multipart", headers=headers,
        )

    def _sent_headers(self, **headers):
        """검사 1건을 끝까지 실행하고 FastAPI 로 보낸 X-Experiment-* 헤더를 돌려준다."""
        with patch("kimchi.ai_client.urllib.request.urlopen", return_value=FakeResponse()) as mock_open:
            r = self._post(**headers)
        self.assertEqual(r.status_code, 202, r.data)
        sent = mock_open.call_args.args[0]
        return {k.lower(): v for k, v in sent.header_items() if k.lower().startswith("x-experiment")}

    @override_settings(AI_ALLOW_EXPERIMENT_OPTIONS=False)
    def test_rejected_when_not_allowed(self):
        for headers in ({"X-Experiment-Delay-Ms": "2000"}, {"X-Experiment-Force-Error": "1"}):
            r = self._post(**headers)
            self.assertEqual(r.status_code, 400)
            self.assertEqual(r.data["code"], "EXPERIMENT_DISABLED")
        self.assertEqual(InspectionJob.objects.count(), 0)

    def test_invalid_values_rejected(self):
        for headers in ({"X-Experiment-Delay-Ms": "5001"}, {"X-Experiment-Delay-Ms": "-1"},
                        {"X-Experiment-Delay-Ms": "abc"}, {"X-Experiment-Delay-Ms": ""},
                        {"X-Experiment-Force-Error": "yes"}):
            r = self._post(**headers)
            self.assertEqual(r.status_code, 400, headers)
            self.assertEqual(r.data["code"], "INVALID_EXPERIMENT")
        self.assertEqual(InspectionJob.objects.count(), 0)

    def test_options_reach_fastapi(self):
        self.assertEqual(
            self._sent_headers(**{"X-Experiment-Delay-Ms": "2000", "X-Experiment-Force-Error": "1"}),
            {"x-experiment-delay-ms": "2000", "x-experiment-force-error": "1"},
        )

    def test_force_error_only_does_not_send_delay(self):
        """지연을 지정하지 않으면 AI 서버 전체 설정값(AI_SIMULATE_DELAY_SECONDS)을 덮어쓰지 않는다."""
        self.assertEqual(self._sent_headers(**{"X-Experiment-Force-Error": "1"}), {"x-experiment-force-error": "1"})

    def test_normal_inspection_sends_no_experiment_values(self):
        self.assertEqual(self._sent_headers(), {})
        with patch("kimchi.tasks.run_inspection_job.apply_async") as mock_enqueue:
            self._post()
        self.assertEqual(mock_enqueue.call_args.kwargs["kwargs"], {})
