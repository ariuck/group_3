"""회귀 테스트: 회원가입 비밀번호 정책, 판정 표시 기준, 이미지 보관 정리."""
import io
import tempfile
from datetime import timedelta

from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import (
    AIModel, DecisionRule, DetectionClass, DetectionResult, Device,
    InferenceEvent, InspectionJob, User,
)
from .serializers import DetectionResultSerializer, SignupSerializer


class SignupPasswordPolicyTests(TestCase):
    def test_common_password_is_rejected(self):
        serializer = SignupSerializer(data={
            "username": "new_worker",
            "password": "password123",
            "password2": "password123",
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn("password", serializer.errors)

    def test_password_mismatch_is_rejected(self):
        serializer = SignupSerializer(data={
            "username": "new_worker",
            "password": "A-long-unique-passphrase-93!",
            "password2": "A-long-unique-passphrase-94!",
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn("password2", serializer.errors)


class DetectionDisplayStatusTests(TestCase):
    def setUp(self):
        self.device = Device.objects.get(device_id="LINE1-CAM01")
        self.rule = DecisionRule.objects.get(is_active=True)
        self.rule.review_threshold = 0.30
        self.rule.ng_threshold = 0.70
        self.rule.save(update_fields=["review_threshold", "ng_threshold"])
        self.job = InspectionJob.objects.create(
            device=self.device, input_ref="inspect/test.jpg", status=InspectionJob.Status.SUCCESS
        )
        self.event = InferenceEvent.objects.create(
            event_id="DISPLAY-STATUS-1", job=self.job,
            ai_model=AIModel.objects.get(is_active=True), decision_rule=self.rule,
            decision=InferenceEvent.Decision.UNKNOWN, predicted_label="plastic_stone_metal",
        )

    def create_detection(self, class_id, confidence):
        return DetectionResult.objects.create(
            inference_event=self.event,
            detection_class_id=class_id,
            confidence=confidence,
            bbox_x1=0.1, bbox_y1=0.1, bbox_x2=0.2, bbox_y2=0.2,
        )

    def test_display_status_uses_saved_rule_thresholds(self):
        review = self.create_detection(1, 0.60)
        ng = self.create_detection(2, 0.75)
        disabled = self.create_detection(4, 0.95)
        self.assertEqual(DetectionResultSerializer(review).data["display_status"], "REVIEW")
        self.assertEqual(DetectionResultSerializer(ng).data["display_status"], "NG")
        self.assertEqual(DetectionResultSerializer(disabled).data["display_status"], "REVIEW")


class InspectionImageCleanupTests(TestCase):
    def test_cleanup_defaults_to_dry_run_and_execute_expires_old_image(self):
        with tempfile.TemporaryDirectory(prefix="kimchi-cleanup-") as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                ref = default_storage.save("inspect/old.jpg", io.BytesIO(b"old-image"))
                job = InspectionJob.objects.create(
                    device=Device.objects.get(device_id="LINE1-CAM01"),
                    input_ref=ref, status=InspectionJob.Status.FAILED,
                )
                InspectionJob.objects.filter(pk=job.pk).update(
                    created_at=timezone.now() - timedelta(days=120)
                )
                call_command("cleanup_inspection_images", "--days", "90")
                job.refresh_from_db()
                self.assertEqual(job.input_ref, ref)
                self.assertTrue(default_storage.exists(ref))

                call_command("cleanup_inspection_images", "--days", "90", "--execute")
                job.refresh_from_db()
                self.assertTrue(job.input_ref.startswith("archived/"))
                self.assertFalse(default_storage.exists(ref))

    def test_cleanup_skips_image_referenced_by_pending_job(self):
        with tempfile.TemporaryDirectory(prefix="kimchi-cleanup-live-") as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                ref = default_storage.save("inspect/shared.jpg", io.BytesIO(b"shared-image"))
                old_job = InspectionJob.objects.create(
                    device=Device.objects.get(device_id="LINE1-CAM01"),
                    input_ref=ref, status=InspectionJob.Status.FAILED,
                )
                InspectionJob.objects.filter(pk=old_job.pk).update(
                    created_at=timezone.now() - timedelta(days=120)
                )
                active_job = InspectionJob.objects.create(
                    device=Device.objects.get(device_id="LINE1-CAM01"),
                    input_ref=ref, status=InspectionJob.Status.PENDING,
                )

                call_command("cleanup_inspection_images", "--days", "90", "--execute")

                old_job.refresh_from_db()
                active_job.refresh_from_db()
                self.assertEqual(old_job.input_ref, ref)
                self.assertEqual(active_job.input_ref, ref)
                self.assertTrue(default_storage.exists(ref))

    def test_cleanup_rejects_non_positive_retention_period(self):
        with self.assertRaises(CommandError):
            call_command("cleanup_inspection_images", "--days", "0")
