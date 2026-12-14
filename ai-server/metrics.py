"""12-5 FastAPI AI 추론 처리시간 계측 지표 (M05)."""
from prometheus_client import Histogram

STAGE = Histogram(
    "lab_stage_duration_seconds",
    "AI stage duration",
    ["stage"],
    buckets=(0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)

for _stage in ("ai_delay", "ai_pipeline"):
    STAGE.labels(_stage)
