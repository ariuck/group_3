"""교대 계산 (KST 기준). DAY 08~16 · NIGHT 16~24 · OFF_SHIFT 00~08, 날짜는 KST 달력 날짜.

결과(Event)는 captured_at, 요청(Job)은 created_at 으로 나눈다.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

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
