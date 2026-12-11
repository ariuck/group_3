"""검사 사진 API(I-07) 테스트 — 담당 라인만 볼 수 있고, 저장 폴더 밖 파일 · 문서 형식은 내려주지 않는다."""
import shutil
import tempfile

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AIModel, DecisionRule, Device, InferenceEvent, InspectionJob, User, UserLine
from .services import save_inspection_image
from .testing import login_jwt

TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="kimchi_test_image_")
JPEG = b"\xff\xd8\xff\xe0fakejpeg"


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class EventImageTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.line1 = Device.objects.get(device_id="LINE1-CAM01")
        self.worker = self._user("img_worker")
        UserLine.objects.create(user=self.worker, device=self.line1)

    def _user(self, name, **extra):
        return User.objects.create_user(
            name, password="pw-12345678", is_active=True, approval_status=User.ApprovalStatus.APPROVED, **extra
        )

    def _event(self, input_ref, event_id="IMG-1"):
        now = timezone.now()
        job = InspectionJob.objects.create(device=self.line1, status="SUCCESS", input_ref=input_ref)
        return InferenceEvent.objects.create(
            event_id=event_id, job=job, ai_model=AIModel.objects.get(is_active=True),
            decision_rule=DecisionRule.objects.get(is_active=True), source_mode=InferenceEvent.SourceMode.CONVEYOR_SIM,
            predicted_label="normal", decision="OK", reasons=[], details={}, captured_at=now, recorded_at=now,
        )

    def _get(self, user, event_id="IMG-1"):
        if user:
            login_jwt(self.client, user)
        return self.client.get(reverse("api-event-image", args=[event_id]))

    def test_assigned_worker_gets_saved_photo(self):
        self._event(save_inspection_image(self.line1, JPEG, "cabbage.jpg"))
        r = self._get(self.worker)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, JPEG)
        self.assertEqual(r["Content-Type"], "image/jpeg")
        self.assertEqual(r["Cache-Control"], "private, no-store")

    def test_admin_gets_photo_of_every_line(self):
        self._event(save_inspection_image(self.line1, JPEG, "cabbage.PNG"))
        r = self._get(self._user("img_admin", is_staff=True))
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))

    def test_unassigned_worker_and_anonymous_are_blocked(self):
        self._event(save_inspection_image(self.line1, JPEG, "cabbage.jpg"))
        self.assertEqual(self._get(None).status_code, 401)
        r = self._get(self._user("img_other"))
        self.assertEqual((r.status_code, r.json()["code"]), (403, "NOT_ASSIGNED_LINE"))

    def test_missing_or_outside_file_is_404(self):
        refs = ["inspect/none.jpg", "demo/LINE1-CAM01/none.jpg", "../../etc/passwd", "/etc/passwd"]
        for i, ref in enumerate(refs):
            with self.subTest(ref=ref):
                self._event(ref, f"IMG-404-{i}")
                r = self._get(self.worker, f"IMG-404-{i}")
                self.assertEqual((r.status_code, r.json()["code"]), (404, "IMAGE_NOT_FOUND"))

    def test_unknown_event_is_404(self):
        self.assertEqual(self._get(self.worker, "NO-SUCH-EVENT").status_code, 404)

    def test_document_extension_is_not_served_as_document(self):
        for i, name in enumerate(["x.html", "x.svg"]):
            with self.subTest(name=name):
                self._event(save_inspection_image(self.line1, b"<script>alert(1)</script>", name), f"IMG-DOC-{i}")
                r = self._get(self.worker, f"IMG-DOC-{i}")
                self.assertEqual(r["Content-Type"], "application/octet-stream")
                self.assertEqual(r["X-Content-Type-Options"], "nosniff")
