"""I-03 검사 이력 목록 — 관리자 라인 조건 생략(코드 리뷰 최적화)과 담당 라인 차단 확인.

python manage.py test kimchi.tests_event_list
"""

from datetime import date

from django.db.models.functions import Coalesce
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Device, InferenceEvent, InspectionJob, User, UserLine
from .sample_data import load_step07_sample
from .shifts import filter_by_shift

SAMPLE_DATE = date(2026, 12, 3)   # sample_data.py 기준 날짜 (KST)


def old_style_ids(device_ids, line=None, decision=None, target_date=None, shift=None):
    """수정 전 EventListView 와 같은 조건(항상 라인 IN 필터)으로 뽑은 event_id 순서."""
    qs = (
        InferenceEvent.objects.filter(job__device_id__in=device_ids)
        .annotate(eff_decision=Coalesce("final_decision", "decision"))
        .order_by("-captured_at", "-id")
    )
    if line:
        qs = qs.filter(job__device__line_name=line)
    if decision:
        qs = qs.filter(eff_decision=decision)
    qs = filter_by_shift(qs, "captured_at", target_date, shift)
    return list(qs.values_list("event_id", flat=True))


class EventListOptimizationTest(APITestCase):
    def setUp(self):
        load_step07_sample()
        self.cam1 = Device.objects.get(device_id="LINE1-CAM01")
        self.cam2 = Device.objects.get(device_id="LINE2-CAM02")
        self.admin = User.objects.create_user(username="admin1", password="Password123!", is_staff=True)
        self.worker = User.objects.create_user(username="worker1", password="Password123!")
        UserLine.objects.create(user=self.worker, device=self.cam1)

    def _ids(self, query=""):
        res = self.client.get(f"/api/v1/events/{query}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        return [e["event_id"] for e in res.data["results"]], res.data["count"]

    def test_admin_list_matches_old_line_filter_for_every_condition(self):
        """관리자: 라인 조건을 빼도 수정 전(전체 라인 IN 조건)과 결과·순서·건수가 같다."""
        self.client.force_authenticate(user=self.admin)
        all_devices = list(Device.objects.values_list("id", flat=True))
        cases = [
            ("", {}),
            ("?line=LINE1", {"line": "LINE1"}),
            ("?line=LINE2", {"line": "LINE2"}),
            ("?decision=NG", {"decision": "NG"}),
            ("?decision=UNKNOWN", {"decision": "UNKNOWN"}),
            ("?date=2026-12-03", {"target_date": SAMPLE_DATE}),
            ("?date=2026-12-03&shift=DAY", {"target_date": SAMPLE_DATE, "shift": "DAY"}),
            ("?date=2026-12-03&shift=NIGHT", {"target_date": SAMPLE_DATE, "shift": "NIGHT"}),
            ("?shift=DAY", {"shift": "DAY"}),
        ]
        for query, kwargs in cases:
            with self.subTest(query=query):
                ids, count = self._ids(query)
                expected = old_style_ids(all_devices, **kwargs)
                self.assertEqual(ids, expected)
                self.assertEqual(count, len(expected))
        # 샘플 5건(LINE1 3 + LINE2 2)이 모두 보인다
        ids, count = self._ids()
        self.assertEqual(count, InferenceEvent.objects.count())
        self.assertEqual(set(ids), {"E001", "E002", "E003", "E004", "E005"})

    def test_admin_list_query_count_is_constant(self):
        """관리자 목록도 쿼리 수가 고정(N+1 없음): count · 목록 · 검출 · 클래스."""
        self.client.force_authenticate(user=self.admin)
        with self.assertNumQueries(4):
            self.client.get("/api/v1/events/")

    def test_worker_sees_only_assigned_line_in_list(self):
        """작업자: 목록에서 담당 외 라인(LINE2) 결과가 빠진다 (수정 전과 같음)."""
        self.client.force_authenticate(user=self.worker)
        ids, count = self._ids()
        self.assertEqual(ids, old_style_ids([self.cam1.id]))
        self.assertEqual(set(ids), {"E001", "E002", "E003"})
        self.assertEqual(count, 3)
        ids, count = self._ids("?line=LINE2")
        self.assertEqual((ids, count), ([], 0))

    def test_worker_cannot_open_or_act_on_other_line(self):
        """작업자: 담당 외 라인 결과는 상세 · Job 상세 · NG 조치 모두 403 NOT_ASSIGNED_LINE."""
        self.client.force_authenticate(user=self.worker)
        other = InferenceEvent.objects.get(event_id="E004")   # LINE2
        self.assertEqual(other.job.device_id, self.cam2.id)

        res = self.client.get("/api/v1/events/E004/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data["code"], "NOT_ASSIGNED_LINE")

        res = self.client.get(f"/api/v1/jobs/{other.job_id}/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        res = self.client.post(f"/api/v1/events/{other.id}/action/", {"action_type": "REMOVED"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data["code"], "NOT_ASSIGNED_LINE")

        # 같은 요청이 담당 라인(E002, LINE1)에서는 열린다
        self.assertEqual(self.client.get("/api/v1/events/E002/").status_code, status.HTTP_200_OK)
        own_job = InferenceEvent.objects.get(event_id="E002").job_id
        self.assertEqual(self.client.get(f"/api/v1/jobs/{own_job}/").status_code, status.HTTP_200_OK)

    def test_worker_without_lines_sees_nothing(self):
        """담당 라인이 없는 작업자는 빈 목록 (관리자 조건 생략이 작업자에게 새지 않음)."""
        nobody = User.objects.create_user(username="worker2", password="Password123!")
        self.client.force_authenticate(user=nobody)
        self.assertEqual(self._ids(), ([], 0))
        self.assertTrue(InspectionJob.objects.exists())
