"""STEP 07 검증 숫자를 실제 DB·Mart 코드로 다시 확인한다.

python manage.py test kimchi
"""

from django.db import IntegrityError, transaction
from django.test import TestCase

from .marts import build_marts
from .models import DetectionClass, DetectionResult, Device, InferenceEvent
from .sample_data import load_step07_sample


class SeedTest(TestCase):
    def test_detection_classes(self):
        self.assertEqual(DetectionClass.objects.count(), 7)
        self.assertTrue(DetectionClass.objects.filter(is_defect=False).count() == 0)
        disabled = list(DetectionClass.objects.filter(is_enabled=False).values_list("class_id", flat=True))
        self.assertEqual(disabled, [4])

    def test_devices(self):
        self.assertTrue(Device.objects.filter(device_id__in=["WEB-01", "LINE2-CAM02"]).count() == 2)


class ConstraintTest(TestCase):
    def test_detection_below_store_threshold_rejected(self):
        ev = InferenceEvent.objects.create(
            event_id="X1", device=Device.objects.first(), input_ref="x.jpg", decision="OK"
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            DetectionResult.objects.create(
                inference_event=ev, detection_class_id=0, confidence=0.2,
                bbox_x1=0, bbox_y1=0, bbox_x2=0.1, bbox_y2=0.1,
            )

    def test_bad_decision_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            InferenceEvent.objects.create(
                event_id="X2", device=Device.objects.first(), input_ref="x.jpg", decision="MAYBE"
            )


class Step07ScenarioTest(TestCase):
    def setUp(self):
        load_step07_sample()
        self.marts, self.summary = build_marts()

    def test_kpi(self):
        s = self.summary
        self.assertEqual((s["job_count"], s["event_count"]), (6, 6))
        self.assertEqual(s["job_failure_rate"], 16.67)
        self.assertEqual(s["ng_rate"], 66.67)
        self.assertEqual(s["unknown_rate"], 50.0)
        self.assertEqual(s["confirmed_defect_count"], 3)
        self.assertEqual(s["avg_ai_http_ms"], 125.0)
        self.assertEqual(DetectionResult.objects.count(), 5)   # 저장 5행, 확정 3개

    def test_mart_shift(self):
        rows = {r["shift"]: r for r in self.marts["mart_shift"]}
        pick = lambda r: (r["ok_count"], r["ng_count"], r["unknown_count"], r["event_count"],
                          r["job_count"], r["failed_job_count"])
        self.assertEqual(pick(rows["OFF_SHIFT"]), (0, 1, 0, 1, 0, 0))
        self.assertEqual(pick(rows["DAY"]), (1, 1, 1, 3, 4, 1))
        self.assertEqual(pick(rows["NIGHT"]), (0, 0, 2, 2, 2, 0))

    def test_mart_device_and_model_sum_to_events(self):
        by_dev = {}
        for r in self.marts["mart_device"]:
            by_dev[r["device_id"]] = by_dev.get(r["device_id"], 0) + r["event_count"]
        self.assertEqual(by_dev, {"WEB-01": 3, "LINE2-CAM02": 3})
        models = {(r["model_key"], r["version"]): r["event_count"] for r in self.marts["mart_model"]}
        self.assertEqual(models, {("yolo_cabbage", "v1.0"): 5, ("unknown", "unknown"): 1})

    def test_rubber_glove_not_counted(self):
        class_ids = [r["class_id"] for r in self.marts["mart_defect_type"]]
        self.assertNotIn(4, class_ids)
        self.assertEqual(sum(r["detection_count"] for r in self.marts["mart_defect_type"]), 3)
