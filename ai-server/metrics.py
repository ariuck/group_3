"""12-5 FastAPI AI 추론 처리시간 계측 지표 (M05).

- ai_delay     : 실험용 인위 지연 (AI_SIMULATE_DELAY_SECONDS 또는 요청별 X-Experiment-Delay-Ms)
- ai_lock_wait : 추론 lock 을 기다린 시간 (추론은 한 번에 1건씩 실행)
- ai_pipeline  : lock 을 얻은 뒤의 순수 YOLO 추론시간
"""
from prometheus_client import Histogram

STAGE = Histogram(
    "lab_stage_duration_seconds",
    "AI stage duration",
    ["stage"],
    buckets=(0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)

for _stage in ("ai_delay", "ai_lock_wait", "ai_pipeline"):
    STAGE.labels(_stage)
