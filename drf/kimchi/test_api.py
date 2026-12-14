"""REST API v1 26개 엔드포인트 + 토큰 재발급, JWT 인증·권한·비즈니스 규칙 테스트.

python manage.py test kimchi
"""

import tempfile
from pathlib import Path

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Device, HandoverNote, InferenceEvent, InspectionJob, MartSnapshot, User, UserLine
from .sample_data import load_step07_sample


class AuthAPITest(APITestCase):
    def setUp(self):
        self.cam1 = Device.objects.get(device_id="LINE1-CAM01")

    def test_signup_approval_login_me_logout_flow(self):
        # 1. 회원가입 신청 (A-01) -> PENDING, is_active=False
        res = self.client.post(
            "/api/v1/auth/signup/",
            {"username": "worker_new", "password": "Password123!", "password2": "Password123!"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["approval_status"], "PENDING")
        user = User.objects.get(username="worker_new")
        self.assertFalse(user.is_active)

        # 2. 승인 대기 중 로그인 시도 -> 403 PENDING
        res = self.client.post(
            "/api/v1/auth/login/",
            {"username": "worker_new", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data["code"], "PENDING")

        # 3. 잘못된 비밀번호 -> 401 INVALID_CREDENTIALS
        res = self.client.post(
            "/api/v1/auth/login/",
            {"username": "worker_new", "password": "wrongpassword"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res.data["code"], "INVALID_CREDENTIALS")

        # 4. 반려 상태 -> 403 REJECTED
        user.approval_status = User.ApprovalStatus.REJECTED
        user.save(update_fields=["approval_status"])
        res = self.client.post(
            "/api/v1/auth/login/",
            {"username": "worker_new", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data["code"], "REJECTED")

        # 5. 승인됐으나 비활성 계정 -> 403 INACTIVE
        user.approval_status = User.ApprovalStatus.APPROVED
        user.is_active = False
        user.save(update_fields=["approval_status", "is_active"])
        res = self.client.post(
            "/api/v1/auth/login/",
            {"username": "worker_new", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data["code"], "INACTIVE")

        # 6. 정상 승인 + 라인 배정 후 로그인 성공 (A-02)
        user.is_active = True
        user.save(update_fields=["is_active"])
        UserLine.objects.create(user=user, device=self.cam1)
        res = self.client.post(
            "/api/v1/auth/login/",
            {"username": "worker_new", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(set(res.data), {"access", "refresh", "user"})   # JWT 2개 + 사용자 정보
        self.assertNotIn("sessionid", self.client.cookies)                 # 세션은 만들지 않는다
        self.assertEqual([d["device_id"] for d in res.data["user"]["assigned_lines"]], ["LINE1-CAM01"])
        access, refresh = res.data["access"], res.data["refresh"]

        # 7. 토큰 없이 부르면 401
        res = self.client.get("/api/v1/auth/me/")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        # 8. 내 정보 조회 (A-05) — Authorization: Bearer <access>
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        res = self.client.get("/api/v1/auth/me/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["username"], "worker_new")

        # 9. Access 재발급 (A-03) — Refresh 로 새 Access
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("access", res.data)

        # 10. 로그아웃 (A-06) -> Refresh 폐기 205. 폐기된 Refresh 로는 재발급 불가 -> 401
        res = self.client.post("/api/v1/auth/logout/", {"refresh": refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_205_RESET_CONTENT)
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        # 브라우저가 토큰을 지운 뒤(clearTokens) /auth/me/ -> 401
        self.client.credentials()
        res = self.client.get("/api/v1/auth/me/")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)


class JWTAuthTest(APITestCase):
    """JWT — 토큰 검증 · 재발급 · 401/403 구분."""

    def setUp(self):
        self.worker = User.objects.create_user(
            username="jwt_worker", password="Password123!", approval_status=User.ApprovalStatus.APPROVED,
        )
        UserLine.objects.create(user=self.worker, device=Device.objects.get(device_id="LINE1-CAM01"))
        res = self.client.post(
            "/api/v1/auth/login/", {"username": "jwt_worker", "password": "Password123!"}, format="json",
        )
        self.access, self.refresh = res.data["access"], res.data["refresh"]

    def bearer(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_missing_or_broken_token_is_401(self):
        self.assertEqual(self.client.get("/api/v1/lines/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.bearer("not-a-jwt")
        self.assertEqual(self.client.get("/api/v1/lines/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.bearer(self.access[:-4] + "AAAA")   # 서명 위조
        self.assertEqual(self.client.get("/api/v1/lines/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_expired_access_is_401_and_refresh_issues_new_access(self):
        from datetime import timedelta

        from rest_framework_simplejwt.tokens import AccessToken

        expired = AccessToken.for_user(self.worker)
        expired.set_exp(lifetime=-timedelta(seconds=1))
        self.bearer(str(expired))
        res = self.client.get("/api/v1/lines/")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res.data["code"], "token_not_valid")

        self.client.credentials()
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": self.refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.bearer(res.data["access"])
        self.assertEqual(self.client.get("/api/v1/lines/").status_code, status.HTTP_200_OK)

    def test_bad_refresh_is_401(self):
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": "bad"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        # Access 를 Refresh 자리에 넣어도 안 된다 (토큰 종류 검사)
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": self.access}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_worker_token_on_admin_api_is_403_not_401(self):
        self.bearer(self.access)
        self.assertEqual(self.client.get("/api/v1/review/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/dashboard/summary/").status_code, status.HTTP_403_FORBIDDEN)

    def test_deactivated_user_token_and_refresh_stop_working(self):
        self.worker.is_active = False
        self.worker.save(update_fields=["is_active"])
        self.bearer(self.access)
        self.assertEqual(self.client.get("/api/v1/lines/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.credentials()
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": self.refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_rejected_after_login_token_and_refresh_stop_working(self):
        """로그인 뒤 관리자가 반려(REJECTED)하면 이미 받은 Access · Refresh 모두 바로 막힌다."""
        self.worker.approval_status = User.ApprovalStatus.REJECTED
        self.worker.save(update_fields=["approval_status"])   # is_active 는 그대로 TRUE
        self.bearer(self.access)
        res = self.client.get("/api/v1/lines/")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res.data["detail"].code, "user_not_approved")
        self.client.credentials()
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": self.refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_reject_revokes_refresh_even_after_reapproval(self):
        """관리 화면에서 반려하면 Refresh 가 블랙리스트에 들어가, 다시 승인해도 예전 Refresh 로는 재발급이 안 된다."""
        from django.contrib.admin.sites import site

        admin_user = User.objects.create_superuser("jwt_admin", password="Password123!")
        request = self.client_class().request().wsgi_request   # message_user 용 요청
        request.user = admin_user
        request._messages = type("M", (), {"add": lambda *a, **k: None})()
        model_admin = site._registry[User]
        # 목록이 '승인됨' 으로 걸러진 상태에서 반려해도 (update 뒤 다시 읽으면 0명이 되는 경우) 폐기돼야 한다
        model_admin.reject_users(request, User.objects.filter(pk=self.worker.pk, approval_status="APPROVED"))
        model_admin.approve_users(request, User.objects.filter(pk=self.worker.pk))

        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": self.refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        # 다시 로그인하면 정상
        res = self.client.post(
            "/api/v1/auth/login/", {"username": "jwt_worker", "password": "Password123!"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_refresh_for_deleted_user_is_401_not_500(self):
        self.worker.delete()
        res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": self.refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_is_throttled_per_ip(self):
        """A-02: 같은 IP 에서 1분에 정해진 횟수를 넘으면 429 (비밀번호 대입 방지)."""
        from unittest import mock

        from django.core.cache import cache
        from rest_framework.throttling import ScopedRateThrottle

        cache.clear()
        self.client.credentials()
        body = {"username": "jwt_worker", "password": "wrong-password"}
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"login": "3/min"}):
            responses = [self.client.post("/api/v1/auth/login/", body, format="json") for _ in range(4)]
        cache.clear()
        codes = [r.status_code for r in responses]
        self.assertIn("로그인 시도가 너무 많습니다", responses[3].data["detail"])
        self.assertTrue(responses[3].has_header("Retry-After"))
        self.assertEqual(codes[:3], [status.HTTP_401_UNAUTHORIZED] * 3)
        self.assertEqual(codes[3], status.HTTP_429_TOO_MANY_REQUESTS)

    def test_debug_off_refuses_public_secret_key(self):
        """DJANGO_DEBUG=0 인데 DJANGO_SECRET_KEY · JWT_SIGNING_KEY 가 없으면 서버가 켜지지 않는다."""
        import os
        import subprocess
        import sys

        from django.conf import settings

        # 빈 값으로 넣어 두면 load_dotenv 가 .env 값으로 덮어쓰지 않는다 (각자 PC 의 .env 와 무관하게)
        env = dict(os.environ, DJANGO_DEBUG="0", DJANGO_SETTINGS_MODULE="mysite.settings",
                   DJANGO_SECRET_KEY="", JWT_SIGNING_KEY="")
        code = "import django; django.setup()"
        no_key = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)
        self.assertNotEqual(no_key.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", no_key.stderr)
        env.update(DJANGO_SECRET_KEY="x" * 50, JWT_SIGNING_KEY="y" * 50)
        ok = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr[-500:])

    def test_login_updates_last_login(self):
        """세션 login() 대신 토큰을 발급해도 마지막 로그인 시각(last_login)은 갱신된다."""
        self.worker.last_login = None
        self.worker.save(update_fields=["last_login"])
        self.client.credentials()
        res = self.client.post(
            "/api/v1/auth/login/", {"username": "jwt_worker", "password": "Password123!"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.worker.refresh_from_db()
        self.assertIsNotNone(self.worker.last_login)

    def test_stale_token_does_not_block_login(self):
        self.bearer("expired.or.broken")
        res = self.client.post(
            "/api/v1/auth/login/", {"username": "jwt_worker", "password": "Password123!"}, format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_logout_requires_own_valid_refresh(self):
        self.bearer(self.access)
        res = self.client.post("/api/v1/auth/logout/", {}, format="json")
        self.assertEqual((res.status_code, res.data["code"]), (400, "REFRESH_REQUIRED"))
        res = self.client.post("/api/v1/auth/logout/", {"refresh": "broken"}, format="json")
        self.assertEqual((res.status_code, res.data["code"]), (400, "INVALID_REFRESH"))
        # 다른 사람의 Refresh 는 폐기할 수 없다
        other = User.objects.create_user(
            username="jwt_other", password="Password123!", approval_status=User.ApprovalStatus.APPROVED,
        )
        from rest_framework_simplejwt.tokens import RefreshToken

        other_refresh = str(RefreshToken.for_user(other))
        res = self.client.post("/api/v1/auth/logout/", {"refresh": other_refresh}, format="json")
        self.assertEqual((res.status_code, res.data["code"]), (403, "NOT_YOUR_TOKEN"))
        self.client.credentials()
        self.assertEqual(
            self.client.post("/api/v1/auth/token/refresh/", {"refresh": other_refresh}, format="json").status_code,
            status.HTTP_200_OK,
        )

    def test_logout_without_access_token_is_401(self):
        res = self.client.post("/api/v1/auth/logout/", {"refresh": self.refresh}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_session_login_alone_cannot_use_api(self):
        # Django 세션으로 로그인해도(/admin/ 등) API 는 JWT 만 받는다
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get("/api/v1/lines/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_password_and_token_never_logged(self):
        with self.assertLogs("kimchi", level="DEBUG") as logs:
            import logging

            logging.getLogger("kimchi").debug("probe")
            self.bearer(self.access)
            self.client.get("/api/v1/jobs/00000000-0000-0000-0000-000000000000/")
        joined = "\n".join(logs.output)
        self.assertNotIn(self.access, joined)
        self.assertNotIn("Password123!", joined)


# 판정 규칙(OK/NG/UNKNOWN) 검증은 요청 본문의 검출 결과로 한다 — 시뮬레이터 입력은 테스트에서만 허용
@override_settings(AI_ALLOW_MANUAL_DETECTIONS=True)
class LineAndInspectionAPITest(APITestCase):
    def setUp(self):
        self.cam1 = Device.objects.get(device_id="LINE1-CAM01")
        self.cam2 = Device.objects.get(device_id="LINE2-CAM02")
        self.worker = User.objects.create_user(username="worker1", password="Password123!")
        UserLine.objects.create(user=self.worker, device=self.cam1)
        self.client.force_authenticate(user=self.worker)


    def test_manual_detection_without_bbox_is_rejected(self):
        """bbox 가 없으면 좌표를 지어내지 않고 400 으로 거절하며, Job 도 만들지 않는다."""
        before = InspectionJob.objects.count()
        res = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/no-bbox.jpg",
                "detections": [{"class_id": 3, "confidence": 0.91}],
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("bbox", str(res.data))
        self.assertEqual(InspectionJob.objects.count(), before)




    def test_line_list_start_stop_and_access(self):
        # L-03: 담당 라인만 조회
        res = self.client.get("/api/v1/lines/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual([d["device_id"] for d in res.data], ["LINE1-CAM01"])

        # 미배정 라인 시작 시 403 NOT_ASSIGNED_LINE
        res = self.client.post(f"/api/v1/lines/{self.cam2.id}/start/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data["code"], "NOT_ASSIGNED_LINE")

        # L-01 시작 -> 200, 중복 시작 -> 409 LINE_ALREADY_RUNNING
        res = self.client.post(f"/api/v1/lines/{self.cam1.id}/start/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["is_running"])

        res = self.client.post(f"/api/v1/lines/{self.cam1.id}/start/")
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(res.data["code"], "LINE_ALREADY_RUNNING")

        # L-02 정지 -> 200
        res = self.client.post(f"/api/v1/lines/{self.cam1.id}/stop/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(res.data["is_running"])

        # 사용 중지 라인 시작/검사 -> 403 LINE_DISABLED (OPS-08)
        self.cam1.is_active = False
        self.cam1.save(update_fields=["is_active"])
        res = self.client.post(f"/api/v1/lines/{self.cam1.id}/start/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data["code"], "LINE_DISABLED")

        res_insp = self.client.post(
            "/api/v1/inspections/",
            {"device_id": "LINE1-CAM01", "input_ref": "frames/disabled.jpg", "detections": []},
            format="json",
        )
        self.assertEqual(res_insp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res_insp.data["code"], "LINE_DISABLED")

    def test_inspections_events_jobs_and_ng_action(self):
        # I-01: OK
        r_ok = self.client.post(
            "/api/v1/inspections/",
            {"device_id": "LINE1-CAM01", "input_ref": "frames/001.jpg", "detections": []},
            format="json",
        )
        self.assertEqual(r_ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r_ok.data["status"], "SUCCESS")
        self.assertEqual(r_ok.data["event"]["decision"], "OK")

        # I-06: OK 이벤트에는 조치 불가 -> 400 NOT_NG_EVENT
        r_bad_act = self.client.post(
            f"/api/v1/events/{r_ok.data['event']['id']}/action/",
            {"action_type": "REMOVED"},
            format="json",
        )
        self.assertEqual(r_bad_act.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(r_bad_act.data["code"], "NOT_NG_EVENT")

        # I-01: NG (벌레 0.91 + 0.20 폐기)
        r_ng = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/002.jpg",
                "detections": [
                    {"class_id": 3, "confidence": 0.91, "bbox": [0.4, 0.2, 0.5, 0.3]},
                    {"class_id": 2, "confidence": 0.20, "bbox": [0.1, 0.1, 0.2, 0.2]},
                ],
                "ai_http_ms": 115,
            },
            format="json",
        )
        self.assertEqual(r_ng.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r_ng.data["event"]["decision"], "NG")
        self.assertEqual(len(r_ng.data["event"]["detections"]), 1)

        # I-06: NG 조치 기록 -> 200
        r_act = self.client.post(
            f"/api/v1/events/{r_ng.data['event']['id']}/action/",
            {"action_type": "REMOVED"},
            format="json",
        )
        self.assertEqual(r_act.status_code, status.HTTP_200_OK)
        self.assertEqual(r_act.data["action_type"], "REMOVED")
        self.assertEqual(r_act.data["action_by"], "worker1")

        # I-01: UNKNOWN (경계 0.41 / 고무장갑 Class 4 / 어두운 영상)
        r_unk1 = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/003.jpg",
                "detections": [{"class_id": 3, "confidence": 0.41, "bbox": [0.1, 0.1, 0.2, 0.2]}],
            },
            format="json",
        )
        self.assertEqual(r_unk1.data["event"]["decision"], "UNKNOWN")

        r_unk2 = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/004.jpg",
                "detections": [{"class_id": 4, "confidence": 0.80, "bbox": [0.1, 0.1, 0.2, 0.2]}],
            },
            format="json",
        )
        self.assertEqual(r_unk2.data["event"]["decision"], "UNKNOWN")

        r_unk3 = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/005.jpg",
                "detections": [],
                "details": {"mean_brightness": 10.0},
            },
            format="json",
        )
        self.assertEqual(r_unk3.data["event"]["decision"], "UNKNOWN")
        self.assertTrue(any(r.startswith("IMAGE_TOO_DARK:") for r in r_unk3.data["event"]["reasons"]))

        r_unk4 = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/005b.jpg",
                "detections": [],
                "details": {"mean_brightness": 240.0},
            },
            format="json",
        )
        self.assertEqual(r_unk4.data["event"]["decision"], "UNKNOWN")
        self.assertTrue(any(r.startswith("IMAGE_TOO_BRIGHT:") for r in r_unk4.data["event"]["reasons"]))

        r_unk5 = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/005c.jpg",
                "detections": [],
                "details": {"blur_score": 20.0},
            },
            format="json",
        )
        self.assertEqual(r_unk5.data["event"]["decision"], "UNKNOWN")
        self.assertTrue(any(r.startswith("IMAGE_BLURRY:") for r in r_unk5.data["event"]["reasons"]))

        # I-01: FAILED 시뮬레이션
        r_fail = self.client.post(
            "/api/v1/inspections/",
            {
                "device_id": "LINE1-CAM01",
                "input_ref": "frames/006.jpg",
                "simulate_error": "AI_TIMEOUT (5000ms)",
            },
            format="json",
        )
        self.assertEqual(r_fail.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r_fail.data["status"], "FAILED")
        self.assertIsNone(r_fail.data["event"])

        # I-02: 상세 조회 & I-05: 작업 조회
        ev_id = r_ng.data["event"]["event_id"]
        r_det = self.client.get(f"/api/v1/events/{ev_id}/")
        self.assertEqual(r_det.status_code, status.HTTP_200_OK)
        self.assertEqual(r_det.data["decision"], "NG")

        r_job = self.client.get(f"/api/v1/jobs/{r_fail.data['job_id']}/")
        self.assertEqual(r_job.status_code, status.HTTP_200_OK)
        self.assertEqual(r_job.data["status"], "FAILED")

        # I-03: 이력 목록 & 필터
        r_list = self.client.get("/api/v1/events/?decision=NG")
        self.assertEqual(r_list.status_code, status.HTTP_200_OK)
        self.assertEqual(r_list.data["count"], 1)


class ReviewAPITest(APITestCase):
    def setUp(self):
        load_step07_sample()
        self.worker = User.objects.create_user(username="worker1", password="Password123!")
        self.admin = User.objects.create_superuser(username="admin1", password="Password123!")

    def test_failed_queue_query_count_does_not_grow_with_rows(self):
        """R-01 failed 목록: 실패 Job 이 늘어도 쿼리 수가 같다 (Job 마다 event 를 따로 조회하지 않음)."""
        import uuid

        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self.client.force_authenticate(user=self.admin)
        base = InspectionJob.objects.get(status=InspectionJob.Status.FAILED)

        def count_queries():
            with CaptureQueriesContext(connection) as ctx:
                res = self.client.get("/api/v1/review/?type=failed")
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            return len(ctx), res.data["count"]

        few, n1 = count_queries()
        for _ in range(10):
            InspectionJob.objects.create(
                device=base.device, user=base.user, status=InspectionJob.Status.FAILED,
                input_ref=base.input_ref, request_id=uuid.uuid4(), error_message="AI_SERVER_ERROR: test",
            )
        many, n2 = count_queries()
        self.assertEqual(n2, n1 + 10)
        self.assertEqual(few, many)

    def test_review_queue_confirm_and_retry(self):
        # 작업자는 관리자 검토 API 접근 불가 (403)
        self.client.force_authenticate(user=self.worker)
        res = self.client.get("/api/v1/review/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # 관리자 로그인
        self.client.force_authenticate(user=self.admin)

        # R-01: unknown 대기 목록 (E004, E005; E003은 이미 검토 완료)
        r_unk = self.client.get("/api/v1/review/?type=unknown")
        self.assertEqual(r_unk.status_code, status.HTTP_200_OK)
        self.assertEqual([r["event_id"] for r in r_unk.data["results"]], ["E004", "E005"])

        # R-01: failed 대기 목록 (J004)
        r_fail = self.client.get("/api/v1/review/?type=failed")
        self.assertEqual(r_fail.status_code, status.HTTP_200_OK)
        self.assertEqual(r_fail.data["count"], 1)
        failed_job_id = r_fail.data["results"][0]["id"]

        # R-02: E004 판정 확정 (UNKNOWN -> OK)
        e004 = InferenceEvent.objects.get(event_id="E004")
        r_rev = self.client.post(
            f"/api/v1/events/{e004.id}/review/",
            {"final_decision": "OK", "review_reason": "정상 배추 확인"},
            format="json",
        )
        self.assertEqual(r_rev.status_code, status.HTTP_200_OK)
        self.assertEqual(r_rev.data["final_decision"], "OK")
        self.assertEqual(r_rev.data["reviewed_by"], "admin1")

        # 검토 후 대기 목록에서 빠짐
        r_unk_after = self.client.get("/api/v1/review/?type=unknown")
        self.assertEqual([r["event_id"] for r in r_unk_after.data["results"]], ["E005"])

        # R-03: 실패 Job 재시도 -> 202
        r_retry = self.client.post(f"/api/v1/jobs/{failed_job_id}/retry/")
        self.assertEqual(r_retry.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(str(r_retry.data["retry_of"]), failed_job_id)

        # 성공 Job 재시도 시 400 NOT_RETRYABLE
        ok_job = InferenceEvent.objects.get(event_id="E001").job
        r_bad_retry = self.client.post(f"/api/v1/jobs/{ok_job.id}/retry/")
        self.assertEqual(r_bad_retry.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(r_bad_retry.data["code"], "NOT_RETRYABLE")


class HandoverAPITest(APITestCase):
    def setUp(self):
        load_step07_sample()
        self.cam1 = Device.objects.get(device_id="LINE1-CAM01")
        self.worker = User.objects.create_user(username="worker1", password="Password123!")
        UserLine.objects.create(user=self.worker, device=self.cam1)
        self.admin = User.objects.create_superuser(username="admin1", password="Password123!")

    def test_handover_report_write_confirm_and_lock(self):
        self.client.force_authenticate(user=self.worker)

        # H-01: 2026-12-03 DAY LINE1 운영 DB 직접 집계
        r_get = self.client.get("/api/v1/handover/?date=2026-12-03&shift=DAY&line=LINE1")
        self.assertEqual(r_get.status_code, status.HTTP_200_OK)
        # 판정보류 1건은 위에서 R-02 로 검토했으므로 unknown_open 0, 실패 1건은 재시도 전이라 failed_open 1
        self.assertEqual(r_get.data["cards"], {
            "total": 3, "ok": 1, "ng": 1, "unknown": 1, "unknown_open": 0, "ng_rate_pct": 50.0,
            "failed_job": 1, "failed_open": 1,
        })
        self.assertEqual(len(r_get.data["top_defects"]), 2)
        self.assertEqual(len(r_get.data["issues"]), 2)
        self.assertIsNotNone(r_get.data["note"])

        # H-02: 인수인계 메모 수정 (덮어쓰기)
        r_post = self.client.post(
            "/api/v1/handover/",
            {"date": "2026-12-03", "shift": "DAY", "line": "LINE1", "note": "렌즈 청소 완료 및 확인 요청"},
            format="json",
        )
        self.assertEqual(r_post.status_code, status.HTTP_201_CREATED)
        note_id = r_post.data["id"]

        # H-03: 관리자 확인 처리
        self.client.force_authenticate(user=self.admin)
        r_conf = self.client.post(f"/api/v1/handover/{note_id}/confirm/")
        self.assertEqual(r_conf.status_code, status.HTTP_200_OK)
        self.assertEqual(r_conf.data["confirmed_by"], "admin1")

        # 확인 후 수정 시 409 HANDOVER_LOCKED
        self.client.force_authenticate(user=self.worker)
        r_locked = self.client.post(
            "/api/v1/handover/",
            {"date": "2026-12-03", "shift": "DAY", "line": "LINE1", "note": "뒤늦은 수정"},
            format="json",
        )
        self.assertEqual(r_locked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(r_locked.data["code"], "HANDOVER_LOCKED")


class DashboardAndMartAPITest(APITestCase):
    def setUp(self):
        load_step07_sample()
        self.worker = User.objects.create_user(username="worker1", password="Password123!")
        self.admin = User.objects.create_superuser(username="admin1", password="Password123!")

    def test_dashboard_and_marts_endpoints(self):
        # 작업자는 대시보드 접근 불가 (403)
        self.client.force_authenticate(user=self.worker)
        self.assertEqual(self.client.get("/api/v1/dashboard/summary/").status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin)

        # D-02: 아직 스냅샷 없음 → 200 + id null, D-03 은 404 NO_SNAPSHOT
        r_latest0 = self.client.get("/api/v1/marts/latest/")
        self.assertEqual(r_latest0.status_code, status.HTTP_200_OK)
        self.assertIsNone(r_latest0.data["id"])
        r_none = self.client.get("/api/v1/dashboard/summary/")
        self.assertEqual((r_none.status_code, r_none.data["code"]), (404, "NO_SNAPSHOT"))

        with tempfile.TemporaryDirectory() as tmp, override_settings(LAKEHOUSE_DIR=Path(tmp)):
            # D-01: Data Mart 생성
            r_ref = self.client.post("/api/v1/marts/refresh/")
            self.assertEqual(r_ref.status_code, status.HTTP_201_CREATED)
            self.assertEqual(r_ref.data["source_count"], 5)
            self.assertEqual(MartSnapshot.objects.count(), 1)

            # D-02: 최신 스냅샷
            r_latest1 = self.client.get("/api/v1/marts/latest/")
            self.assertEqual(r_latest1.status_code, status.HTTP_200_OK)
            self.assertEqual(r_latest1.data["source_count"], 5)

            # D-03 ~ D-08
            r_sum = self.client.get("/api/v1/dashboard/summary/?from=2026-12-03&to=2026-12-03")
            self.assertEqual(r_sum.status_code, status.HTTP_200_OK)
            self.assertEqual(r_sum.data["total"], 5)
            self.assertEqual(r_sum.data["ng_rate_pct"], 50.0)

            r_sum_day = self.client.get("/api/v1/dashboard/summary/?from=2026-12-03&to=2026-12-03&shift=DAY")
            self.assertEqual(r_sum_day.data["total"], 3)

            self.assertEqual(len(self.client.get("/api/v1/dashboard/shifts/").data["rows"]), 2)
            self.assertEqual(len(self.client.get("/api/v1/dashboard/defect-types/").data["items"]), 2)
            self.assertEqual(len(self.client.get("/api/v1/dashboard/devices/").data["items"]), 2)
            self.assertEqual(len(self.client.get("/api/v1/dashboard/models/").data["items"]), 1)
            r_fail = self.client.get("/api/v1/dashboard/failures/?from=2026-12-03&to=2026-12-03")
            self.assertEqual(r_fail.status_code, status.HTTP_200_OK)
            self.assertEqual(r_fail.data["count"], 1)
            self.assertTrue(r_fail.data["items"][0]["error_code"])
