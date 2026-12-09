"""교대 계산 (KST 기준). DAY 08~16 · NIGHT 16~24 · OFF_SHIFT 00~08, 날짜는 KST 달력 날짜.

결과(Event)는 captured_at, 요청(Job)은 created_at 으로 나눈다.
"""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models.functions import ExtractHour

KST = ZoneInfo("Asia/Seoul")
SHIFT_ORDER = ["OFF_SHIFT", "DAY", "NIGHT"]  # 하루 안에서 시간 순서
TEST_DEVICE_PREFIX = "TEST-CAM"              # 시험용 장치 — Data Mart 집계에서 뺀다


def shift_of_hour(hour: int) -> str:
    if 8 <= hour < 16:
        return "DAY"
    if 16 <= hour < 24:
        return "NIGHT"
    return "OFF_SHIFT"


def shift_of(dt: datetime):
    """aware datetime → (KST 날짜, 교대)."""
    local = dt.astimezone(KST)
    return local.date(), shift_of_hour(local.hour)


kst_date_shift = shift_of

# 교대별 KST 시작·끝 시각 (shift_of_hour 와 같은 경계)
SHIFT_HOURS = {"OFF_SHIFT": (0, 8), "DAY": (8, 16), "NIGHT": (16, 24)}


def shift_range(target_date: date, shift: str):
    """(KST 날짜, 교대) → [시작, 끝) aware datetime. DB 에서 범위 조건으로 바로 거를 때 쓴다."""
    start_h, end_h = SHIFT_HOURS[shift]
    day_start = datetime.combine(target_date, time(), tzinfo=KST)
    return day_start + timedelta(hours=start_h), day_start + timedelta(hours=end_h)


def day_range(target_date: date):
    """KST 날짜 → [그날 00:00, 다음날 00:00) aware datetime."""
    day_start = datetime.combine(target_date, time(), tzinfo=KST)
    return day_start, day_start + timedelta(days=1)


def filter_by_shift(qs, field, target_date=None, shift=None):
    """queryset 을 KST 날짜·교대로 DB 에서 거른다 (shift_of 로 하나씩 거르던 것과 같은 결과).

    - 날짜+교대: 그 8시간 범위 · 날짜만: 그날 하루 범위
    - 교대만: 모든 날짜의 그 시간대 (KST 시각의 hour 로 거름)
    - 없는 교대 이름이면 빈 결과
    """
    if shift is not None and shift not in SHIFT_HOURS:
        return qs.none()
    if target_date is not None:
        start, end = shift_range(target_date, shift) if shift else day_range(target_date)
        return qs.filter(**{f"{field}__gte": start, f"{field}__lt": end})
    if shift:
        start_h, end_h = SHIFT_HOURS[shift]
        return qs.annotate(_kst_hour=ExtractHour(field, tzinfo=KST)).filter(
            _kst_hour__gte=start_h, _kst_hour__lt=end_h
        )
    return qs
