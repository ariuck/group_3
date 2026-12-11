"""6회차 화면(SCR-01 ~ SCR-08) 필수 HTML ID · JWT 화면 접근 확인 구조 테스트.

화면은 데이터 없는 틀만 내려주고 api.js 가 토큰으로 /api/v1/auth/me/ 를 불러 접근을 확인한다.
실제 데이터 차단(401 · 403)은 API 테스트(test_api · JWTAuthTest)가 확인한다.
"""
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

    def test_root_goes_to_inspection(self):
        r = self.client.get("/")
        self.assertEqual((r.status_code, r["Location"]), (302, "/inspection/"))

    def test_protected_pages_are_guarded_by_jwt_check(self):
        # 화면은 누구에게나 틀만 내려가고, body data-auth 로 api.js 가 로그인 · 관리자 여부를 확인한다
        expected = {"/inspection/": "user", "/history/": "user", "/handover/": "user",
                    "/review/": "staff", "/dashboard/": "staff"}
        for url, level in expected.items():
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, f'data-auth="{level}"')
            self.assertContains(r, "kimchi/js/api.js")             # guardPage() 가 있는 공통 스크립트
            self.assertContains(r, 'id="nav-user-info"')         # 이름은 /me 결과로 채운다 (서버가 그리지 않음)
            self.assertNotContains(r, "web_worker")
            self.assertNotContains(r, "web_admin")
        for url in ["/login/", "/signup/"]:
            self.assertContains(self.client.get(url), 'data-auth="public"')

    def test_pages_ignore_session_login(self):
        # 세션 로그인을 해도 서버가 화면을 다르게 그리지 않는다 (JWT 만으로 판단)
        self.client.force_login(self.admin)
        r = self.client.get("/inspection/")
        self.assertNotContains(r, "web_admin")
        self.assertContains(r, 'id="nav-review" href="/review/" class="admin-link staff-only')

    def test_admin_only_elements_start_hidden(self):
        r_insp = self.client.get("/inspection/")
        self.assertContains(r_insp, 'id="line-start-btn"')
        for nav_id in ("nav-review", "nav-dashboard", "nav-admin"):
            self.assertRegex(r_insp.content.decode(), rf'id="{nav_id}"[^>]*class="[^"]*staff-only[^"]*"[^>]*hidden')

        r_hist = self.client.get("/history/")
        self.assertContains(r_hist, 'id="history-search-btn"')

        r_hand = self.client.get("/handover/")
        self.assertContains(r_hand, 'id="handover-save-btn"')
        self.assertRegex(r_hand.content.decode(), r'id="handover-confirm-btn"[^>]*staff-only[^>]*hidden')

    def test_admin_pages_have_required_ids(self):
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


class RemovedPlaceholderRoutesTest(TestCase):
    """R-9: 초기 뼈대 주소(/kimchi/ · /ai-gateway/)는 없다 — 로그인 없이 열리는 주소를 남기지 않는다."""

    def test_placeholder_routes_are_gone(self):
        for path in ("/kimchi/", "/ai-gateway/"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
