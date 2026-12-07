"""STEP 08 DB(v1.1) + STEP 09 Lakehouse·Data Mart·Admin 종합 검증 테스트.

python manage.py test kimchi
"""

import csv
import json
import tempfile
from datetime import date
from pathlib import Path

from django.contrib.admin.sites import site as admin_site
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase

from .admin import AIModelAdmin, DecisionRuleAdmin, KimchiUserAdmin
from .marts import MART_FIELDNAMES, build_marts, write_marts
from .models import (
    AIModel,
    DecisionRule,
    DetectionClass,
    DetectionResult,
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
    MartSnapshot,
    User,
    UserLine,
)
from .sample_data import load_step07_sample


class SeedTest(TestCase):
    def test_detection_classes(self):
        self.assertEqual(DetectionClass.objects.count(), 7)
        self.assertEqual(DetectionClass.objects.filter(is_defect=False).count(), 0)
        disabled = list(DetectionClass.objects.filter(is_enabled=False).values_list("class_id", flat=True))
        self.assertEqual(disabled, [4])

    def test_devices_model_and_rule(self):
        self.assertEqual(Device.objects.filter(device_id__in=["LINE1-CAM01", "LINE2-CAM02"]).count(), 2)
        active_model = AIModel.objects.get(is_active=True)
        self.assertEqual((active_model.model_key, active_model.version), ("yolo11s_cabbage", "exp050"))
        active_rule = DecisionRule.objects.get(is_active=True)
        self.assertEqual((active_rule.version, active_rule.ng_threshold, active_rule.review_threshold), ("v1.0", 0.50, 0.25))


class ConstraintTest(TestCase):
    def setUp(self):
        self.device = Device.objects.get(device_id="LINE1-CAM01")
        self.rule = DecisionRule.objects.get(is_active=True)
        self.job = InspectionJob.objects.create(device=self.device, input_ref="x.jpg", status="SUCCESS")

    def test_detection_below_store_threshold_rejected(self):
        ev = InferenceEvent.objects.create(
            event_id="X1", job=self.job, decision="OK", decision_rule=self.rule
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            DetectionResult.objects.create(
                inference_event=ev,
                detection_class_id=0,
                confidence=0.20,
                bbox_x1=0,
                bbox_y1=0,
                bbox_x2=0.1,
                bbox_y2=0.1,
            )

    def test_bad_decision_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            InferenceEvent.objects.create(
                event_id="X2", job=self.job, decision="MAYBE", decision_rule=self.rule
            )

    def test_invalid_rule_thresholds_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            DecisionRule.objects.create(version="bad", review_threshold=0.60, ng_threshold=0.50, is_active=False)

    def test_single_active_aimodel_and_rule_enforced(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            AIModel.objects.create(model_key="yolo11s_cabbage", version="exp051", name="dup", is_active=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            DecisionRule.objects.create(version="v2.0", is_active=True)

    def test_duplicate_userline_and_handover_rejected(self):
        user = User.objects.create_user(username="worker1", password="pw")
        UserLine.objects.create(user=user, device=self.device)
        with self.assertRaises(IntegrityError), transaction.atomic():
            UserLine.objects.create(user=user, device=self.device)

        HandoverNote.objects.create(date=date(2026, 12, 3), shift="DAY", device=self.device, note="first")
        with self.assertRaises(IntegrityError), transaction.atomic():
            HandoverNote.objects.create(date=date(2026, 12, 3), shift="DAY", device=self.device, note="dup")


class EmptyMartAndIdempotencyTest(TestCase):
    def test_empty_marts_always_write_csv_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap, marts = write_marts(tmp)
            self.assertEqual(snap.source_count, 0)
            out = Path(tmp)
            self.assertTrue((out / "bronze" / "bronze_jobs.jsonl").exists())
            self.assertTrue((out / "bronze" / "bronze_events.jsonl").exists())
            self.assertTrue((out / "silver" / "silver_events.csv").exists())
            self.assertTrue((out / "silver" / "silver_detections.csv").exists())
            self.assertTrue((out / "gold" / "gold_summary.json").exists())

            for name, expected_cols in MART_FIELDNAMES.items():
                csv_path = out / "gold" / f"{name}.csv"
                self.assertGreater(csv_path.stat().st_size, 0)
                with open(csv_path, encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    self.assertEqual(reader.fieldnames, expected_cols)
                    self.assertEqual(list(reader), [])

    def test_load_step07_sample_is_idempotent(self):
        self.assertTrue(load_step07_sample())
        self.assertFalse(load_step07_sample())
        self.assertEqual(InspectionJob.objects.count(), 6)
        self.assertEqual(InferenceEvent.objects.count(), 5)


class Step07ScenarioV11Test(TestCase):
    def setUp(self):
        load_step07_sample()
        self.marts, self.summary = build_marts()

    def test_kpi(self):
        s = self.summary
        self.assertEqual(s["job_count"], 6)
        self.assertEqual(s["finished_job_count"], 6)
        self.assertEqual(s["failed_job_count"], 1)
        self.assertEqual(s["event_count"], 5)
        self.assertEqual(s["job_failure_rate"], 16.67)
        self.assertEqual(s["ng_rate"], 50.0)
        self.assertEqual(s["unknown_rate"], 60.0)
        self.assertEqual(s["confirmed_defect_count"], 2)
        self.assertEqual(s["avg_ai_http_ms"], 125.0)
        self.assertEqual(s["review_correction_rate"], 100.0)
        self.assertEqual(s["ng_action_rate"], 100.0)
        self.assertEqual(DetectionResult.objects.count(), 4)

    def test_mart_shift(self):
        rows = {r["shift"]: r for r in self.marts["mart_shift"]}
        pick = lambda r: (
            r["ok_count"],
            r["ng_count"],
            r["unknown_count"],
            r["event_count"],
            r["finished_job_count"],
            r["failed_job_count"],
        )
        self.assertEqual(pick(rows["DAY"]), (1, 1, 1, 3, 4, 1))
        self.assertEqual(pick(rows["NIGHT"]), (0, 0, 2, 2, 2, 0))

    def test_mart_device_and_model(self):
        by_dev = {r["device_id"]: r["event_count"] for r in self.marts["mart_device"]}
        self.assertEqual(by_dev, {"LINE1-CAM01": 3, "LINE2-CAM02": 2})

        models = {(r["model_key"], r["model_version"]): (r["event_count"], r["avg_ai_http_ms"]) for r in self.marts["mart_model"]}
        self.assertEqual(models, {("yolo11s_cabbage", "exp050"): (5, 125.0)})

    def test_rubber_glove_and_boundary_not_counted(self):
        by_cls = {r["class_id"]: r["detection_count"] for r in self.marts["mart_defect_type"]}
        self.assertNotIn(4, by_cls)
        self.assertEqual(by_cls, {1: 1, 3: 1})

    def test_write_marts_lakehouse_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap, _ = write_marts(tmp)
            self.assertEqual(snap.source_count, 5)
            out = Path(tmp)
            jobs_lines = (out / "bronze" / "bronze_jobs.jsonl").read_text(encoding="utf-8").splitlines()
            events_lines = (out / "bronze" / "bronze_events.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(jobs_lines), 6)
            self.assertEqual(len(events_lines), 5)

            with open(out / "silver" / "silver_events.csv", encoding="utf-8") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 5)
            with open(out / "silver" / "silver_detections.csv", encoding="utf-8") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 4)

            gold_summary = json.loads((out / "gold" / "gold_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(gold_summary, self.summary)
            self.assertEqual(MartSnapshot.objects.count(), 1)


    def test_test_cam_excluded_from_marts(self):
        test_dev = Device.objects.create(
            device_id="TEST-CAM01", name="테스트 카메라", line_name="TEST", is_active=True
        )
        rule = DecisionRule.objects.get(is_active=True)
        ai_model = AIModel.objects.get(is_active=True)
        job = InspectionJob.objects.create(
            device=test_dev,
            input_ref="test/001.jpg",
            status=InspectionJob.Status.SUCCESS,
            durations_ms={"ai_http": 50.0, "total": 65.0},
        )
        ev = InferenceEvent.objects.create(
            event_id="TEST-CAM01-20261203-100000-0001",
            job=job,
            ai_model=ai_model,
            decision_rule=rule,
            decision=InferenceEvent.Decision.NG,
            predicted_label="worm",
            confidence=0.95,
            captured_at=job.created_at,
        )
        DetectionResult.objects.create(
            inference_event=ev,
            detection_class_id=3,
            confidence=0.95,
            bbox_x1=0.1,
            bbox_y1=0.1,
            bbox_x2=0.2,
            bbox_y2=0.2,
        )
        marts, summary = build_marts()
        self.assertEqual(summary["job_count"], 6)
        self.assertEqual(summary["event_count"], 5)
        self.assertEqual(summary["confirmed_defect_count"], 2)
        self.assertFalse(any(r["device_id"] == "TEST-CAM01" for r in marts["mart_device"]))
        by_cls = {r["class_id"]: r["detection_count"] for r in marts["mart_defect_type"]}
        self.assertEqual(by_cls, {1: 1, 3: 1})


class AdminTest(TestCase):
    def test_admin_login_accessible(self):
        res = self.client.get("/admin/login/")
        self.assertEqual(res.status_code, 200)

    def test_user_approval_and_single_active_switches(self):
        rf = RequestFactory()
        req = rf.post("/admin/")
        req.user = User.objects.create_superuser(username="admin", password="pw")
        from django.contrib.messages.storage.fallback import FallbackStorage

        setattr(req, "session", "session")
        setattr(req, "_messages", FallbackStorage(req))

        pending = User.objects.create_user(
            username="newbie", password="pw", is_active=False, approval_status=User.ApprovalStatus.PENDING
        )
        u_admin = KimchiUserAdmin(User, admin_site)
        self.assertTrue(any("approval_status" in fs[1]["fields"] for fs in u_admin.fieldsets))
        u_admin.approve_users(req, User.objects.filter(pk=pending.pk))
        pending.refresh_from_db()
        self.assertEqual(pending.approval_status, User.ApprovalStatus.APPROVED)
        self.assertTrue(pending.is_active)

        m2 = AIModel.objects.create(model_key="yolo11s_cabbage", version="exp051", name="v2", is_active=False)
        AIModelAdmin(AIModel, admin_site).activate_model(req, AIModel.objects.filter(pk=m2.pk))
        m2.refresh_from_db()
        self.assertTrue(m2.is_active)
        self.assertEqual(AIModel.objects.filter(is_active=True).count(), 1)

        r2 = DecisionRule.objects.create(version="v1.1", ng_threshold=0.55, review_threshold=0.30, is_active=False)
        DecisionRuleAdmin(DecisionRule, admin_site).activate_rule(req, DecisionRule.objects.filter(pk=r2.pk))
        r2.refresh_from_db()
        self.assertTrue(r2.is_active)
        self.assertEqual(DecisionRule.objects.filter(is_active=True).count(), 1)
