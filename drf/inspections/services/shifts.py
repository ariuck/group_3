"""교대 계산 (KST 기준). DAY 08~16 · NIGHT 16~24 · OFF_SHIFT 00~08, 날짜는 KST 달력 날짜."""
from datetime import datetime
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
SHIFT_ORDER = ["OFF_SHIFT", "DAY", "NIGHT"]  # 하루 안에서 시간 순서


def shift_of_hour(hour: int) -> str:
    if 8 <= hour < 16:
        return "DAY"
    if 16 <= hour < 24:
        return "NIGHT"
    return "OFF_SHIFT"


def kst_date_shift(dt: datetime):
    """aware datetime → (KST 날짜, 교대)."""
    local = dt.astimezone(KST)
    return local.date(), shift_of_hour(local.hour)
