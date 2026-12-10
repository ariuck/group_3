"""교대 범위 필터(filter_by_shift) 검증 — 예전 Python 방식(shift_of 로 하나씩 거르기)과 결과가 같은지 확인."""
from datetime import date, datetime

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Device, InferenceEvent, InspectionJob, User
from .services import execute_inspection
from .shifts import KST, SHIFT_HOURS, filter_by_shift, shift_of

# 교대 경계 바로 앞뒤 (KST). UTC 로는 날짜가 바뀌는 시각(00:xx, 08:xx KST)이 섞여 있다.
BOUNDARY_TIMES = [
    (2026, 12, 3, 0, 0), (2026, 12, 3, 7, 59), (2026, 12, 3, 8, 0), (2026, 12, 3, 15, 59),
    (2026, 12, 3, 16, 0), (2026, 12, 3, 23, 59), (2026, 12, 4, 0, 0), (2026, 12, 4, 8, 30),
]


class ShiftFilterTest(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="shift_admin", password="password123!", is_staff=True,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        self.device = Device.objects.filter(is_active=True).first()
        for t in BOUNDARY_TIMES:
            when = datetime(*t, tzinfo=KST)
            job, event = execute_inspection(
                device=self.device, input_ref="x.jpg", user=self.admin, raw_detections=[]
            )
            InferenceEvent.objects.filter(pk=event.pk).update(captured_at=when)
            InspectionJob.objects.filter(pk=job.pk).update(created_at=when)

    def _expected(self, field, target_date, shift):
        rows = InferenceEvent.objects.all() if field == "captured_at" else InspectionJob.objects.all()
        out = set()
        for obj in rows:
            d, s = shift_of(getattr(obj, field))
            if (target_date is None or d == target_date) and (shift is None or s == shift):
                out.add(obj.pk)
        return out

    def test_matches_python_shift_of_for_every_combination(self):
        dates = [None, date(2026, 12, 3), date(2026, 12, 4)]
        shifts = [None, *SHIFT_HOURS]
        for model, field in ((InferenceEvent, "captured_at"), (InspectionJob, "created_at")):
            for d in dates:
                for s in shifts:
                    got = set(filter_by_shift(model.objects.all(), field, d, s).values_list("pk", flat=True))
                    self.assertEqual(got, self._expected(field, d, s), f"{field} date={d} shift={s}")

    def test_boundaries(self):
        def hours(d, s):
            qs = filter_by_shift(InferenceEvent.objects.all(), "captured_at", d, s)
            return sorted(ev.captured_at.astimezone(KST).strftime("%m-%d %H:%M") for ev in qs)

        self.assertEqual(hours(date(2026, 12, 3), "OFF_SHIFT"), ["12-03 00:00", "12-03 07:59"])
        self.assertEqual(hours(date(2026, 12, 3), "DAY"), ["12-03 08:00", "12-03 15:59"])
        self.assertEqual(hours(date(2026, 12, 3), "NIGHT"), ["12-03 16:00", "12-03 23:59"])
        self.assertEqual(hours(None, "DAY"), ["12-03 08:00", "12-03 15:59", "12-04 08:30"])

    def test_unknown_shift_returns_nothing(self):
        self.assertEqual(filter_by_shift(InferenceEvent.objects.all(), "captured_at", None, "LUNCH").count(), 0)

    def test_event_list_api_filters_by_date_and_shift(self):
        self.client.force_authenticate(self.admin)
        r = self.client.get("/api/v1/events/?date=2026-12-03&shift=NIGHT")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["count"], 2)
        r = self.client.get("/api/v1/events/?date=2026-12-04")
        self.assertEqual(r.data["count"], 2)
