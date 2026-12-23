"""12-5 Prometheus 파이프라인 계측 지표 (M01 · M02 · M04 · M06)."""
from django.http import HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

# M01. 검사 접수 건수 (POST /api/v1/inspections/ -> 202)
HTTP_COUNT = Counter(
    "lab_http_requests_total",
    "Accepted HTTP requests",
    ["route", "method", "status"],
)

# M02. Worker 작업 완료 건수 (success / failure)
FINISHED = Counter(
    "lab_worker_jobs_finished_total",
    "Saved terminal jobs",
    ["outcome"],
)

# AI 서버에 연결하지 못해 다시 시도한 횟수. 재시도 중인 검사는 아직 실패가 아니라 M02 에 잡히지 않으므로 따로 센다
RETRIED = Counter("lab_worker_ai_retries_total", "Inspection retries caused by an unavailable AI server")

# M04 · M06. 구간별 소요시간 (queue_wait / end_to_end)
STAGE = Histogram(
    "lab_stage_duration_seconds",
    "Pipeline stage duration",
    ["stage"],
    buckets=(0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600),
)


class HttpMetricsMiddleware:
    """POST /api/v1/inspections/ 의 HTTP 202 접수 건수를 기록한다."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info == "/api/v1/inspections/" and request.method == "POST":
            HTTP_COUNT.labels("/api/v1/inspections/", "POST", str(response.status_code)).inc()
        return response


# 알림 · 패널이 rate() 로 보는 상태는 0 으로 미리 만들어 둔다.
# 카운터가 첫 요청 때 1 로 처음 생기면 Prometheus 는 그 첫 증가를 rate() 에 넣지 못한다
# (예: Redis 장애로 처음 생긴 503 이 검사 실패율 알림에 잡히지 않음).
PRECREATED_INSPECTION_STATUSES = ("202", "503")


def metrics_view(request):
    """Django /metrics 엔드포인트."""
    for status_code in PRECREATED_INSPECTION_STATUSES:
        HTTP_COUNT.labels("/api/v1/inspections/", "POST", status_code)
    return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
