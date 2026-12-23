"""모니터링 실험용 요청 옵션 — 검사 1건마다 AI 추론 지연 · 강제 오류를 지정한다.

AI_ALLOW_EXPERIMENT_OPTIONS=1 일 때만 받는다 (기본 0). 꺼져 있는데 옵션이 오면 무시하지 않고 거절한다 —
조건이 빠진 채 실험이 끝나 결과를 잘못 읽는 일을 막기 위함.
값은 View → Celery 메시지 → FastAPI 헤더로만 넘기고 DB 에는 저장하지 않는다 (재시도한 Job 에는 적용되지 않음).
"""
from django.conf import settings

DELAY_HEADER = "X-Experiment-Delay-Ms"
ERROR_HEADER = "X-Experiment-Force-Error"
MAX_DELAY_MS = 5000


class ExperimentOptionError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def read_experiment_options(headers):
    """요청 헤더 → {"delay_ms": int | None, "force_error": bool}. 실험 헤더가 없으면 None.

    delay_ms 가 None 이면 지연을 지정하지 않은 것 — AI 서버의 AI_SIMULATE_DELAY_SECONDS 를 따른다.
    """
    raw_delay, raw_error = headers.get(DELAY_HEADER), headers.get(ERROR_HEADER)
    if raw_delay is None and raw_error is None:
        return None
    if not settings.AI_ALLOW_EXPERIMENT_OPTIONS:
        raise ExperimentOptionError("EXPERIMENT_DISABLED", "실험 옵션을 사용할 수 없는 서버입니다.")

    delay_ms = None
    if raw_delay is not None:
        delay_ms = int(raw_delay) if raw_delay.isascii() and raw_delay.isdigit() and len(raw_delay) <= 4 else -1
    if delay_ms is not None and not 0 <= delay_ms <= MAX_DELAY_MS:
        raise ExperimentOptionError("INVALID_EXPERIMENT", f"{DELAY_HEADER} 는 0~{MAX_DELAY_MS} 정수여야 합니다.")
    if raw_error not in (None, "0", "1"):
        raise ExperimentOptionError("INVALID_EXPERIMENT", f"{ERROR_HEADER} 는 0 또는 1 이어야 합니다.")
    return {"delay_ms": delay_ms, "force_error": raw_error == "1"}


def experiment_headers(options):
    """FastAPI 로 넘길 헤더. 옵션이 없으면 빈 dict."""
    if not options:
        return {}
    headers = {}
    if options["delay_ms"] is not None:
        headers[DELAY_HEADER] = str(options["delay_ms"])
    if options["force_error"]:
        headers[ERROR_HEADER] = "1"
    return headers
