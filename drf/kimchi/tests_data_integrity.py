"""기록이 사실대로 남는지 확인 — 지어낸 시간값 없음(R-6), 검토 · 확인 기록 덮어쓰기 방지(R-7), 판정 기준 작성자(created_by)."""
import tempfile
from pathlib import Path

from django.test import TestCase, override_settings

from .lakehouse import read_mart, refresh_marts
from .models import Device, InferenceEvent, InspectionJob, User
from .services import execute_inspection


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
