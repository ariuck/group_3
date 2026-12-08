"""6회차 화면(SCR-01 ~ SCR-08) 접속·권한 차단·필수 HTML ID 검증 테스트."""
from django.test import TestCase

from pathlib import Path

from .models import InferenceEvent, User


class WebPagesTest(TestCase):
    def setUp(self):
        self.worker = User.objects.create_user(
            username="web_worker",
            password="password123!",
            is_active=True,
            is_staff=False,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        self.admin = User.objects.create_user(
            username="web_admin",
            password="password123!",
            is_active=True,
            is_staff=True,
            approval_status=User.ApprovalStatus.APPROVED,
        )

    def test_public_pages_accessible(self):
        r_login = self.client.get("/login/")
        self.assertEqual(r_login.status_code, 200)
        self.assertContains(r_login, 'id="login-submit-btn"')

        r_signup = self.client.get("/signup/")
        self.assertEqual(r_signup.status_code, 200)
        self.assertContains(r_signup, 'id="signup-submit-btn"')

    def test_unauthenticated_redirects_to_login(self):
        for url in ["/", "/inspection/", "/history/", "/handover/", "/review/", "/dashboard/"]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, f"{url} should redirect")
            self.assertIn("/login/", r["Location"])

    def test_worker_can_access_worker_pages_and_blocked_from_admin_pages(self):
        self.client.force_login(self.worker)

        r_insp = self.client.get("/inspection/")
        self.assertEqual(r_insp.status_code, 200)
        self.assertContains(r_insp, 'id="line-start-btn"')
        self.assertNotContains(r_insp, 'id="nav-review"')

        r_hist = self.client.get("/history/")
        self.assertEqual(r_hist.status_code, 200)
        self.assertContains(r_hist, 'id="history-search-btn"')

        r_hand = self.client.get("/handover/")
        self.assertEqual(r_hand.status_code, 200)
        self.assertContains(r_hand, 'id="handover-save-btn"')
        self.assertNotContains(r_hand, 'id="handover-confirm-btn"')

        r_rev = self.client.get("/review/")
        self.assertEqual(r_rev.status_code, 302)
        self.assertEqual(r_rev["Location"], "/inspection/")

        r_dash = self.client.get("/dashboard/")
        self.assertEqual(r_dash.status_code, 302)

    def test_admin_can_access_all_pages(self):
        self.client.force_login(self.admin)

        r_rev = self.client.get("/review/")
        self.assertEqual(r_rev.status_code, 200)
        self.assertContains(r_rev, 'id="confirm-ok-btn"')
        self.assertContains(r_rev, 'id="retry-job-btn"')

        r_hand = self.client.get("/handover/")
        self.assertEqual(r_hand.status_code, 200)
        self.assertContains(r_hand, 'id="handover-confirm-btn"')

        r_dash = self.client.get("/dashboard/")
        self.assertEqual(r_dash.status_code, 200)
        self.assertContains(r_dash, 'href="/inspection/"')
        self.assertContains(r_dash, 'href="/review/"')

    def test_inspection_js_uses_valid_ng_action_types(self):
        js_path = Path(__file__).resolve().parent / "static" / "kimchi" / "js" / "inspection.js"
        js_src = js_path.read_text(encoding="utf-8")
        for action_val in (InferenceEvent.ActionType.REMOVED, InferenceEvent.ActionType.REINSERTED):
            self.assertIn(f'submitNgAction("{action_val}"', js_src)
        self.assertNotIn('submitNgAction("REMOVE"', js_src)
        self.assertNotIn('submitNgAction("REINPUT"', js_src)
