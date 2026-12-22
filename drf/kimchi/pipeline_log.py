"""AI 검사 파이프라인 로그 — 한 줄 key=value 형식.

같은 검사는 job_id 로 Django · Celery Worker · FastAPI 로그를 이어 본다.
Job 이 만들어지기 전에는 request_id(InspectionJob.request_id 로 저장되는 값)로 연결한다.
실행 위치(component)는 로거 이름(kimchi.views · kimchi.tasks · kimchi.services · kimchi.ai_client)으로 구분한다.
비밀번호 · 세션 · 이미지 내용은 기록하지 않는다.
"""

import logging
import time


def log_event(logger, event, level=logging.INFO, *, exc_info=False, **fields):
    """event=<이름> key=value ... 형식으로 한 줄 기록한다. 값이 None 인 항목은 뺀다.

    exc_info=True 면 예상하지 못한 예외의 Traceback 을 함께 남긴다 (except 블록 안에서만 의미가 있다).
    """
    parts = [f"event={event}"]
    for key, value in fields.items():
        if value is None:
            continue
        if isinstance(value, float):
            value = f"{value:.1f}"
        parts.append(f"{key}={value}")
    logger.log(level, " ".join(parts), exc_info=exc_info)


def ms_since(t0):
    """time.perf_counter() 로 잰 시작 시각부터 지금까지 ms."""
    return round((time.perf_counter() - t0) * 1000.0, 1)
