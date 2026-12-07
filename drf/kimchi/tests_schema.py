"""STEP 06-1 테이블 명세서와 실제 DB 가 같은지 확인 — 컬럼 이름 · DB DEFAULT · ON DELETE.

실행: python manage.py test kimchi
(CHECK · UNIQUE 제약은 tests.py ConstraintTest)
"""
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase

from .models import (
    AIModel,
    DecisionRule,
    DetectionResult,
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
    UserLine,
)


class SpecSchemaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("worker1", password="pw-12345678")
        cls.device = Device.objects.get(device_id="LINE1-CAM01")  # 시드
        cls.rule = DecisionRule.objects.get(version="v1.0")  # 시드
        cls.model = AIModel.objects.get(is_active=True)  # 시드

    def make_job(self, **kw):
        return InspectionJob.objects.create(device=self.device, input_ref="media/a.jpg", **kw)

    def make_event(self, job, event_id="ev-1", **kw):
        kw.setdefault("decision", "OK")
        return InferenceEvent.objects.create(
            event_id=event_id, job=job, decision_rule=self.rule, ai_model=self.model, **kw
        )

    def assertRejected(self, fn):
        with self.assertRaises(IntegrityError), transaction.atomic():
            fn()

    def assertDeleteRejected(self, obj):
        # FK 는 DEFERRABLE INITIALLY DEFERRED 라 커밋 때 검사된다 → 바로 검사하도록 강제
        with self.assertRaises(IntegrityError), transaction.atomic():
            obj.delete()
            connection.check_constraints()

    # ── 컬럼 이름이 명세서와 같은지 ──
    def test_column_names_match_spec(self):
        cols = lambda m: {f.column for f in m._meta.concrete_fields}
        self.assertTrue({"retry_of", "input_ref", "device_id", "user_id"} <= cols(InspectionJob))
        self.assertTrue({"job_id", "reviewed_by", "action_by", "decision_rule_id"} <= cols(InferenceEvent))
        self.assertIn("created_by", cols(DecisionRule))
        self.assertNotIn("input_ref", cols(InferenceEvent))  # v1.1: Job 으로 이동
        self.assertTrue({"inference_event_id", "class_id"} <= cols(DetectionResult))
        self.assertTrue({"written_by", "confirmed_by"} <= cols(HandoverNote))
        self.assertEqual(InspectionJob._meta.db_table, "inspections_inspectionjob")
        self.assertEqual(get_user_model()._meta.db_table, "accounts_user")

    # ── DB DEFAULT: DBeaver · SQL 로 직접 넣어도 명세서 기본값이 들어가는지 ──
    def test_db_defaults_on_raw_sql_insert(self):
        with connection.cursor() as cur:
            cur.execute(
                "INSERT INTO inspections_device (device_id, name, line_name) VALUES ('LINE2-CAM01', 'n', 'LINE2')"
            )
            cur.execute(
                "INSERT INTO inspections_inspectionjob (device_id, input_ref) VALUES (%s, 'media/b.jpg')",
                [self.device.pk],
            )
        d = Device.objects.get(device_id="LINE2-CAM01")
        self.assertEqual((d.device_type, d.is_running, d.is_active), ("conveyor_sim", False, True))
        job = InspectionJob.objects.get(input_ref="media/b.jpg")
        self.assertEqual((job.status, job.task, job.durations_ms), ("PENDING", "cabbage_inspection", {}))
        self.assertIsNotNone(job.created_at)
        self.assertIsNotNone(job.request_id)   # UUID4() DB DEFAULT

    # ── ON DELETE ──
    def test_protect_device_with_jobs(self):
        self.make_job()
        self.assertDeleteRejected(self.device)

    def test_cascade_event_to_detections(self):
        job = self.make_job()
        ev = self.make_event(job, "c")
        DetectionResult.objects.create(
            inference_event=ev, detection_class_id=2, confidence=0.8,
            bbox_x1=0, bbox_y1=0, bbox_x2=1, bbox_y2=1,
        )
        ev.delete()
        self.assertEqual(DetectionResult.objects.count(), 0)

    def test_protect_note_writer(self):
        HandoverNote.objects.create(date="2026-12-07", shift="NIGHT", device=self.device, note="n", written_by=self.user)
        self.assertDeleteRejected(self.user)

    def test_cascade_user_to_userline(self):
        u = get_user_model().objects.create_user("worker2", password="pw-12345678")
        UserLine.objects.create(user=u, device=self.device)
        u.delete()
        self.assertFalse(UserLine.objects.filter(user_id=u.pk).exists())

    def test_set_null_retry_of(self):
        first = self.make_job(status="FAILED")
        retry = self.make_job(retry_of=first)
        first.delete()
        retry.refresh_from_db()
        self.assertIsNone(retry.retry_of_id)

    def test_set_null_reviewer(self):
        admin = get_user_model().objects.create_user("admin1", password="pw-12345678", is_staff=True)
        ev = self.make_event(self.make_job(), "r", final_decision="NG", reviewed_by=admin)
        admin.delete()
        ev.refresh_from_db()
        self.assertIsNone(ev.reviewed_by_id)
        self.assertEqual(ev.final_decision, "NG")
