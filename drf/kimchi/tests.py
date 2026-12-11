"""STEP 08 DB(v1.1) + STEP 09 Lakehouse·Data Mart·Admin 종합 검증 테스트.

python manage.py test kimchi
"""

import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

from django.contrib.admin.sites import site as admin_site
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, override_settings

from .admin import AIModelAdmin, DecisionRuleAdmin, KimchiUserAdmin
from .lakehouse import MART_NAMES, read_mart, refresh_marts, snapshot_dir
from .testing import login_jwt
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

        HandoverNote.objects.create(date=date(2026, 12, 3), shift="DAY", device=self.device, note="first", written_by=user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HandoverNote.objects.create(date=date(2026, 12, 3), shift="DAY", device=self.device, note="dup", written_by=user)


TMP = tempfile.mkdtemp(prefix="lakehouse-kimchi-")

# STEP 05-2 Data Mart 설계서의 컬럼 이름
MART_COLUMNS = {
    "mart_shift": ["date", "shift", "task", "ok_count", "ng_count", "unknown_count", "total_count",
                   "finished_job_count", "failed_job_count", "ng_rate_pct", "job_fail_rate_pct"],
    "mart_defect_type": ["date", "shift", "class_id", "class_name", "class_label_ko", "detection_count"],
    "mart_device": ["date", "shift", "device_id", "line_name", "ng_count", "unknown_count", "total_count"],
    "mart_model": ["date", "model_key", "model_version", "event_count", "sum_ai_http_ms", "ai_http_count",
                   "sum_inference_ms", "inference_count", "avg_ai_http_ms", "avg_inference_ms"],
}


@override_settings(LAKEHOUSE_DIR=TMP)
class LakehouseTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def admin_get(self, path, **params):
        if not getattr(self, "_admin", None):
            self._admin = User.objects.create_superuser(username="kpi_admin", password="pw-12345678")
            login_jwt(self.client, self._admin)
        return self.client.get(path, params).json()


class EmptyMartAndIdempotencyTest(LakehouseTestCase):
    def test_empty_db_still_writes_every_layer(self):
        snap = refresh_marts()
        self.assertEqual(snap.source_count, 0)
        out = snapshot_dir(snap)
        for f in ["bronze_jobs.jsonl", "bronze_events.jsonl", "silver_events.parquet",
                  "silver_detections.parquet", "gold_summary.json"]:
            self.assertTrue((out / f).exists(), f)
        for name in MART_NAMES:
            df = read_mart(snap, name)
            self.assertEqual(len(df), 0)
            self.assertEqual(sorted(df.columns), sorted(MART_COLUMNS[name]), name)

    def test_load_step07_sample_is_idempotent(self):
        self.assertTrue(load_step07_sample())
        self.assertFalse(load_step07_sample())
        self.assertEqual(InspectionJob.objects.count(), 6)
        self.assertEqual(InferenceEvent.objects.count(), 5)


class Step07ScenarioV11Test(LakehouseTestCase):
    def setUp(self):
        load_step07_sample()
        self.snap = refresh_marts()
        self.marts = {n: read_mart(self.snap, n) for n in MART_NAMES}

    def test_kpi(self):
        s = self.admin_get("/api/v1/dashboard/summary/")
        self.assertEqual(InspectionJob.objects.count(), 6)
        self.assertEqual(s["finished_job_count"], 6)
        self.assertEqual(s["failed_job_count"], 1)
        self.assertEqual(s["total"], 5)
        self.assertEqual(s["job_fail_rate_pct"], 16.7)              # KPI-07
        self.assertEqual(s["ng_rate_pct"], 50.0)                    # KPI-05
        self.assertEqual(s["unknown_rate_pct"], 60.0)               # KPI-06
        self.assertEqual(s["confirmed_defect_count"], 2)
        self.assertEqual(s["avg_ai_http_ms"], 125.0)                # KPI-08
        self.assertEqual(s["review_correction_rate_pct"], 100.0)    # KPI-11
        self.assertEqual(s["ng_action_rate_pct"], 100.0)            # KPI-12
        self.assertEqual(DetectionResult.objects.count(), 4)

    def test_mart_shift(self):
        rows = {r.shift: r for r in self.marts["mart_shift"].itertuples()}
        pick = lambda r: (r.ok_count, r.ng_count, r.unknown_count, r.total_count,
                          r.finished_job_count, r.failed_job_count)
        self.assertEqual(pick(rows["DAY"]), (1, 1, 1, 3, 4, 1))
        self.assertEqual(pick(rows["NIGHT"]), (0, 0, 2, 2, 2, 0))

    def test_mart_device_and_model(self):
        by_dev = self.marts["mart_device"].groupby("device_id")["total_count"].sum().to_dict()
        self.assertEqual(by_dev, {"LINE1-CAM01": 3, "LINE2-CAM02": 2})
        models = {(r.model_key, r.model_version): (r.event_count, r.avg_ai_http_ms)
                  for r in self.marts["mart_model"].itertuples()}
        self.assertEqual(models, {("yolo11s_cabbage", "exp050"): (5, 125.0)})

    def test_rubber_glove_and_boundary_not_counted(self):
        by_cls = self.marts["mart_defect_type"].groupby("class_id")["detection_count"].sum().to_dict()
        self.assertNotIn(4, by_cls)
        self.assertEqual(by_cls, {1: 1, 3: 1})

    def test_lakehouse_files(self):
        self.assertEqual(self.snap.source_count, 5)
        out = snapshot_dir(self.snap)
        self.assertEqual(len((out / "bronze_jobs.jsonl").read_text(encoding="utf-8").splitlines()), 6)
        self.assertEqual(len((out / "bronze_events.jsonl").read_text(encoding="utf-8").splitlines()), 5)
        self.assertEqual(len(read_mart(self.snap, "silver_events")), 5)
        gold = json.loads((out / "gold_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(gold["totals"]["total"], 5)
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
        snap = refresh_marts()
        self.assertEqual(snap.source_count, 5)
        self.assertEqual(snap.summary["layers"]["silver"]["excluded_test"], {"events": 1, "jobs": 1})
        s = self.admin_get("/api/v1/dashboard/summary/")
        self.assertEqual((s["total"], s["finished_job_count"], s["confirmed_defect_count"]), (5, 6, 2))
        self.assertNotIn("TEST-CAM01", set(read_mart(snap, "mart_device")["device_id"]))
        by_cls = read_mart(snap, "mart_defect_type").groupby("class_id")["detection_count"].sum().to_dict()
        self.assertEqual(by_cls, {1: 1, 3: 1})


class AdminTest(TestCase):
    def test_admin_login_accessible(self):
        res = self.client.get("/admin/login/")
        self.assertEqual(res.status_code, 200)

    def test_figma_admin_urls_redirect_to_kimchi(self):
        admin = User.objects.create_superuser(username="m_admin", password="pw-12345678")
        self.client.force_login(admin)
        res = self.client.get("/admin/accounts/user/?approval_status__exact=PENDING")    # M-01
        self.assertRedirects(res, "/admin/kimchi/user/?approval_status__exact=PENDING")
        for figma_url in ["/admin/inspections/device/", "/admin/inspections/aimodel/",
                          "/admin/inspections/userline/", "/admin/inspections/decisionrule/"]:
            res = self.client.get(figma_url, follow=True)
            self.assertEqual(res.status_code, 200, figma_url)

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
