"""12-5 Prometheus Redis 큐 길이 계측 (M03 — /pipeline-metrics)."""
from django.conf import settings
from django.http import HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest
from redis import Redis


def pipeline_metrics(request):
    """Redis Celery 대기 큐 길이를 조회해 Prometheus 형식으로 반환한다."""
    registry = CollectorRegistry()
    depth = Gauge(
        "lab_redis_queue_depth",
        "Ready messages in default queue",
        registry=registry,
    )
    try:
        with Redis.from_url(
            settings.CELERY_BROKER_URL,
            socket_connect_timeout=2,
            socket_timeout=2,
        ) as client:
            queue_name = getattr(settings, "CELERY_TASK_DEFAULT_QUEUE", "celery")
            depth.set(client.llen(queue_name))
    except Exception:
        return HttpResponse("Redis queue query failed", status=503)

    return HttpResponse(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)
