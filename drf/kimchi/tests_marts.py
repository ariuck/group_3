"""STEP 09 Data Mart · 대시보드 API 검증.

실행: python manage.py test kimchi
- 교대 경계(KST 07:59 / 08:00 / 15:59 / 16:00 / 23:59)와 UTC↔KST 날짜 바뀜
- 운영 DB 건수 = Bronze = Silver = mart 합계 (정합성)
- 확정 이물만 mart_defect_type 에 (0.25~0.50 · 사용 중지 클래스 제외)
- 제품 수 ≠ 검출 이물 수
- D-01 ~ D-08 권한 · 응답
"""
import shutil
import tempfile
from datetime import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .testing import login_jwt, logout_jwt

from .models import (
    AIModel, DecisionRule, DetectionClass, DetectionResult, Device, InferenceEvent, InspectionJob, MartSnapshot,
)
from unittest.mock import patch

import pandas as pd

from .lakehouse import clear_mart_cache, read_mart, refresh_marts
from .services import evaluate_detections
from .shifts import KST, kst_date_shift

TMP = tempfile.mkdtemp(prefix="lakehouse-test-")


def kst(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=KST)


def boxes(pairs):
    return [{"class_id": c, "confidence": p, "bbox": [0.1, 0.1, 0.2, 0.2]} for c, p in pairs]


@override_settings(LAKEHOUSE_DIR=TMP)
class MartBuildTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        cls.rule = DecisionRule.objects.get(is_active=True)
        cls.model = AIModel.objects.get(is_active=True)
        cls.dev1 = Device.objects.get(device_id="LINE1-CAM01")
        cls.dev2 = Device.objects.create(device_id="LINE2-CAM01", name="2라인", line_name="LINE2")
        cls.classes = {c.class_id: c for c in DetectionClass.objects.all()}
        cls.seq = 0

        # (KST 촬영 시각, 장치, 검출 박스[(class_id, conf)], ai_http)
        samples = [
            (kst(2026, 12, 3, 7, 59), cls.dev1, [], 100),                    # OFF_SHIFT · OK
            (kst(2026, 12, 3, 8, 0), cls.dev1, [(3, 0.91), (1, 0.84), (0, 0.6)], 120),  # DAY · NG, 확정 이물 3개
            (kst(2026, 12, 3, 15, 59), cls.dev2, [(3, 0.41)], 140),          # DAY · 판정보류 (0.25~0.50)
            (kst(2026, 12, 3, 16, 0), cls.dev2, [(4, 0.80)], 160),           # NIGHT · 판정보류 (4번 사용 중지)
            (kst(2026, 12, 3, 23, 59), cls.dev1, [(2, 0.10)], 180),          # NIGHT · OK (0.25 미만 버림)
            (kst(2026, 12, 4, 0, 30), cls.dev1, [(5, 0.70)], None),          # 12-04 OFF_SHIFT · NG, UTC 로는 12-03
        ]
        for when, dev, pairs, ai_http in samples:
            cls.make_event(when, dev, boxes(pairs), ai_http)
        # 작업 실패 1건 (12-03 DAY), 결과 없음
        j = InspectionJob.objects.create(device=cls.dev1, input_ref="t/fail.jpg", status="FAILED",
                                         error_message="AI_TIMEOUT: 5000ms 초과")
        InspectionJob.objects.filter(pk=j.pk).update(created_at=kst(2026, 12, 3, 10, 0))

    @classmethod
    def make_event(cls, when, dev, raw, ai_http):
        cls.seq += 1
        decision, label, conf, reasons, saved = evaluate_detections(raw, cls.rule, cls.classes)
        job = InspectionJob.objects.create(device=dev, input_ref=f"t/{cls.seq}.jpg", status="SUCCESS",
                                           durations_ms={"ai_http": ai_http} if ai_http else {})
        InspectionJob.objects.filter(pk=job.pk).update(created_at=when)
        ev = InferenceEvent.objects.create(
            event_id=f"T-{cls.seq}", job=job, ai_model=cls.model, decision_rule=cls.rule, decision=decision,
            confidence=conf, predicted_label=label, reasons=reasons,
            details={"inference_ms": 30.0}, captured_at=when,
        )
        for b in saved:
            DetectionResult.objects.create(inference_event=ev, detection_class_id=b["class_id"], confidence=b["confidence"],
                                           bbox_x1=0.1, bbox_y1=0.1, bbox_x2=0.2, bbox_y2=0.2)

    def build(self):
        snap = refresh_marts()
        return snap, {n: read_mart(snap, n) for n in ["mart_shift", "mart_defect_type", "mart_device", "mart_model"]}

    # ── 판정 · 교대 규칙 ──
    def test_shift_boundaries(self):
        self.assertEqual(kst_date_shift(kst(2026, 12, 3, 7, 59))[1], "OFF_SHIFT")
        self.assertEqual(kst_date_shift(kst(2026, 12, 3, 8, 0))[1], "DAY")
        self.assertEqual(kst_date_shift(kst(2026, 12, 3, 15, 59))[1], "DAY")
        self.assertEqual(kst_date_shift(kst(2026, 12, 3, 16, 0))[1], "NIGHT")
        self.assertEqual(str(kst_date_shift(kst(2026, 12, 4, 0, 30))[0]), "2026-12-04")

    def test_decide_rules(self):
        d = lambda pairs: evaluate_detections(boxes(pairs), self.rule, self.classes)[0]
        self.assertEqual(d([]), "OK")
        self.assertEqual(d([(2, 0.24)]), "OK")
        self.assertEqual(d([(3, 0.25)]), "UNKNOWN")
        self.assertEqual(d([(3, 0.50)]), "NG")
        self.assertEqual(d([(4, 0.99)]), "UNKNOWN")      # 사용 중지 클래스
        self.assertEqual(d([(4, 0.99), (1, 0.7)]), "NG")  # NG 우선

    # ── Data Mart ──
    def test_mart_shift_counts_and_kst_dates(self):
        snap, m = self.build()
        ms = {(str(r.date), r.shift): r for r in m["mart_shift"].itertuples()}
        self.assertEqual(set(ms), {("2026-12-03", "OFF_SHIFT"), ("2026-12-03", "DAY"), ("2026-12-03", "NIGHT"),
                                   ("2026-12-04", "OFF_SHIFT")})
        day = ms[("2026-12-03", "DAY")]
        self.assertEqual((day.ok_count, day.ng_count, day.unknown_count, day.total_count), (0, 1, 1, 2))
        self.assertEqual((day.finished_job_count, day.failed_job_count, day.job_fail_rate_pct), (3, 1, 33.3))
        self.assertEqual(day.ng_rate_pct, 100.0)
        night = ms[("2026-12-03", "NIGHT")]
        self.assertEqual((night.ok_count, night.unknown_count), (1, 1))
        self.assertEqual(night.ng_rate_pct, 0.0)
        self.assertEqual(ms[("2026-12-04", "OFF_SHIFT")].ng_count, 1)  # UTC 12-03 15:30 → KST 12-04

    def test_consistency_db_equals_marts(self):
        snap, m = self.build()
        n = InferenceEvent.objects.count()
        self.assertEqual(snap.source_count, n)
        self.assertEqual(int(m["mart_shift"]["total_count"].sum()), n)
        self.assertEqual(int(m["mart_device"]["total_count"].sum()), n)
        self.assertEqual(int(m["mart_model"]["event_count"].sum()), n)
        t = snap.summary["totals"]
        self.assertEqual((t["total"], t["ok"], t["ng"], t["unknown"]), (6, 2, 2, 2))
        self.assertEqual(t["ng_rate_pct"], 50.0)        # 2 ÷ (2 + 2)
        self.assertEqual(t["job_fail_rate_pct"], 14.3)  # 1 ÷ 7

    def test_defect_type_counts_confirmed_objects_only(self):
        snap, m = self.build()
        dt = m["mart_defect_type"]
        self.assertEqual(int(dt["detection_count"].sum()), 4)      # 12-03 DAY 3개 + 12-04 1개
        self.assertNotIn(4, set(dt["class_id"]))                 # 사용 중지 클래스 제외
        day = dt[(dt["date"].astype(str) == "2026-12-03") & (dt["shift"] == "DAY")]
        self.assertEqual(int(day["detection_count"].sum()), 3)    # 제품 1개 ≠ 이물 3개
        self.assertEqual(int(m["mart_shift"]["ng_count"].sum()), 2)

    def test_device_and_model_marts(self):
        snap, m = self.build()
        dev = m["mart_device"].groupby("device_id")["total_count"].sum().to_dict()
        self.assertEqual(dev, {"LINE1-CAM01": 4, "LINE2-CAM01": 2})
        mm = m["mart_model"]
        self.assertEqual(set(mm["model_version"]), {"exp050"})
        d3 = mm[mm["date"].astype(str) == "2026-12-03"].iloc[0]
        self.assertEqual((int(d3.event_count), int(d3.ai_http_count), d3.avg_ai_http_ms), (5, 5, 140.0))
        d4 = mm[mm["date"].astype(str) == "2026-12-04"].iloc[0]
        self.assertEqual(int(d4.ai_http_count), 0)                 # ai_http 없으면 평균 None
        self.assertTrue(d4.avg_ai_http_ms != d4.avg_ai_http_ms or d4.avg_ai_http_ms is None)

    def test_files_and_snapshot(self):
        snap, _ = self.build()
        files = set(snap.summary["files"])
        for f in ["bronze_events.jsonl", "bronze_jobs.jsonl", "silver_events.parquet", "mart_shift.parquet",
                  "mart_model.parquet", "gold_summary.json"]:
            self.assertIn(f, files)
        self.assertEqual(MartSnapshot.objects.count(), 1)

    def test_empty_db_builds(self):
        DetectionResult.objects.all().delete()
        InferenceEvent.objects.all().delete()
        InspectionJob.objects.all().delete()
        snap, m = self.build()
        self.assertEqual(snap.source_count, 0)
        self.assertIsNone(snap.summary["totals"]["ng_rate_pct"])

    # ── API ──
    def admin_client(self):
        admin = get_user_model().objects.create_user("admin", password="pw-12345678", is_staff=True)
        return login_jwt(self.client, admin)

    def test_api_requires_staff(self):
        worker = get_user_model().objects.create_user("worker", password="pw-12345678")
        login_jwt(self.client, worker)
        self.assertEqual(self.client.get(reverse("api-dashboard-summary")).status_code, 403)   # 로그인했지만 관리자 아님
        self.assertEqual(self.client.post(reverse("api-mart-refresh")).status_code, 403)
        logout_jwt(self.client)
        self.assertEqual(self.client.get(reverse("api-dashboard-summary")).status_code, 401)   # 토큰 없음 = 인증 실패
        self.assertContains(self.client.get("/dashboard/"), 'data-auth="staff"')  # 화면 틀만 — api.js 가 /me 로 확인

    def test_api_no_snapshot(self):
        c = self.admin_client()
        r = c.get(reverse("api-dashboard-summary"))
        self.assertEqual((r.status_code, r.json()["code"]), (404, "NO_SNAPSHOT"))
        self.assertIsNone(c.get(reverse("api-mart-latest")).json()["id"])

    def test_api_flow(self):
        c = self.admin_client()
        r = c.post(reverse("api-mart-refresh"))
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["source_count"], 6)
        self.assertEqual(c.get(reverse("api-mart-latest")).json()["source_count"], 6)

        s = c.get(reverse("api-dashboard-summary"), {"from": "2026-12-03", "to": "2026-12-03"}).json()
        self.assertEqual((s["total"], s["ok"], s["ng"], s["unknown"]), (5, 2, 1, 2))
        self.assertEqual((s["ng_rate_pct"], s["unknown_rate_pct"], s["job_fail_rate_pct"]), (33.3, 40.0, 16.7))
        s_day = c.get(reverse("api-dashboard-summary"), {"from": "2026-12-03", "to": "2026-12-03", "shift": "OFF_SHIFT"}).json()
        self.assertEqual((s_day["total"], s_day["ng_rate_pct"]), (1, 0.0))

        sh = c.get(reverse("api-dashboard-shifts")).json()
        self.assertEqual(len(sh["rows"]), 4)
        self.assertEqual([b["shift"] for b in sh["by_shift"]], ["OFF_SHIFT", "DAY", "NIGHT"])

        dt = c.get(reverse("api-dashboard-defect-types")).json()
        self.assertEqual(dt["total"], 4)
        self.assertEqual(dt["items"][0]["count"], 1)

        dv = c.get(reverse("api-dashboard-devices")).json()["items"]
        self.assertEqual({i["device_id"]: i["unknown"] for i in dv}, {"LINE1-CAM01": 0, "LINE2-CAM01": 2})

        md = c.get(reverse("api-dashboard-models")).json()["items"]
        self.assertEqual(md[0]["event_count"], 6)
        self.assertEqual(md[0]["avg_ai_http_ms"], 140.0)  # ai_http 있는 5건 가중 평균

        f = c.get(reverse("api-dashboard-failures"), {"from": "2026-12-03", "to": "2026-12-03"}).json()
        self.assertEqual(f["count"], 1)
        self.assertEqual(f["items"][0]["error_code"], "AI_TIMEOUT")
        self.assertEqual(f["items"][0]["shift"], "DAY")
        self.assertEqual(c.get(reverse("api-dashboard-failures"), {"from": "2026-12-04"}).json()["count"], 0)

    def test_api_bad_range(self):
        c = self.admin_client()
        c.post(reverse("api-mart-refresh"))
        r = c.get(reverse("api-dashboard-summary"), {"from": "2026-12-05", "to": "2026-12-01"})
        self.assertEqual((r.status_code, r.json()["code"]), (400, "INVALID_RANGE"))
        r = c.get(reverse("api-dashboard-summary"), {"from": "12/01"})
        self.assertEqual(r.json()["code"], "INVALID_DATE")

    def test_api_shift_filter_applies_to_all_mart_panels(self):
        # 교대를 고르면 D-03 ~ D-06 이 모두 같은 교대만 센다. mart_model(D-07)은 교대 열이 없어 기간만 (shift_applied=false)
        c = self.admin_client()
        c.post(reverse("api-mart-refresh"))
        day = {"shift": "DAY"}
        s = c.get(reverse("api-dashboard-summary"), day).json()
        self.assertEqual((s["total"], s["ng"], s["unknown"], s["shift"], s["shift_applied"]), (2, 1, 1, "DAY", True))

        sh = c.get(reverse("api-dashboard-shifts"), day).json()
        self.assertEqual([(r["date"], r["shift"]) for r in sh["rows"]], [("2026-12-03", "DAY")])
        self.assertEqual({b["shift"]: b["total"] for b in sh["by_shift"]}, {"OFF_SHIFT": 0, "DAY": 2, "NIGHT": 0})

        dt = c.get(reverse("api-dashboard-defect-types"), day).json()
        self.assertEqual(dt["total"], 3)   # 전체 4개 중 12-04 심야(class 5) 1개가 빠진다

        dv = {i["device_id"]: (i["total"], i["ng"], i["unknown"]) for i in c.get(reverse("api-dashboard-devices"), day).json()["items"]}
        self.assertEqual(dv, {"LINE1-CAM01": (1, 1, 0), "LINE2-CAM01": (1, 0, 1)})

        md = c.get(reverse("api-dashboard-models"), day).json()
        self.assertEqual((md["shift_applied"], md["items"][0]["event_count"]), (False, 6))

        r = c.get(reverse("api-dashboard-devices"), {"shift": "EVENING"})
        self.assertEqual((r.status_code, r.json()["code"]), (400, "INVALID_SHIFT"))

    def test_api_failures_open_count_excludes_retried(self):
        c = self.admin_client()
        f = c.get(reverse("api-dashboard-failures")).json()
        self.assertEqual((f["count"], f["open_count"]), (1, 1))
        failed = InspectionJob.objects.get(status="FAILED")
        InspectionJob.objects.create(device=self.dev1, input_ref="t/retry.jpg", status="SUCCESS", retry_of=failed)
        f = c.get(reverse("api-dashboard-failures")).json()
        self.assertEqual((f["count"], f["open_count"], f["items"][0]["retried"]), (1, 0, True))

    def test_dashboard_page_for_staff(self):
        c = self.admin_client()
        r = c.get("/dashboard/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "chart.js@4.4.1")
        self.assertContains(r, "kimchi/js/dashboard.js")
        self.assertContains(r, 'id="logout-btn"')   # 공통 머리(base.html)를 쓴다
        self.assertRegex(r.content.decode(), r'id="nav-dashboard"[^>]*class="[^"]*\bon\b')
        for el in ("dashboard-from", "dashboard-to", "dashboard-shift", "dashboard-refresh-btn", "dashboard-ng-rate",
                   "dashboard-attention", "dashboard-fail-table"):
            self.assertContains(r, f'id="{el}"')
        # AI 모델 표는 차트와 같은 2열 격자 안에 둔다 (따로 두면 장치 차트 옆이 비었다)
        html = r.content.decode()
        grid = html[html.index('id="dashboard-grid"'):html.index("</section>", html.index('id="dashboard-grid"'))]
        self.assertIn('id="dashboard-model-panel"', grid)

    def test_read_mart_caches_per_snapshot_and_clears_on_refresh(self):
        clear_mart_cache()
        c = self.admin_client()
        c.post(reverse("api-mart-refresh"))

        real_read = pd.read_parquet
        with patch("kimchi.lakehouse.pd.read_parquet", wraps=real_read) as mock_read:
            r1 = c.get(reverse("api-dashboard-summary"))
            r2 = c.get(reverse("api-dashboard-summary"))
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r1.json(), r2.json())
            # 첫 요청에서만 4개 파일(mart_shift · mart_defect_type · mart_model · silver_events) 읽고,
            # 두 번째 요청은 캐시 히트로 디스크를 다시 읽지 않는다.
            self.assertEqual(mock_read.call_count, 4)

            # 새 스냅샷을 만들면 캐시가 비워지고 새 스냅샷 파일을 다시 읽는다.
            c.post(reverse("api-mart-refresh"))
            mock_read.reset_mock()
            r3 = c.get(reverse("api-dashboard-summary"))
            r4 = c.get(reverse("api-dashboard-summary"))
            self.assertEqual(r3.status_code, 200)
            self.assertEqual(r4.status_code, 200)
            self.assertEqual(mock_read.call_count, 4)
