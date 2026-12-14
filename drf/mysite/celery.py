"""Celery 앱 — Django 설정(CELERY_*)을 읽고, 설치된 앱의 tasks.py 를 자동으로 찾는다.

Worker 실행 (drf/ 에서):  celery -A mysite worker -l info -c 4
"""

import os

from celery import Celery
from celery.signals import worker_ready

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mysite.settings")

app = Celery("mysite")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()   # kimchi/tasks.py


@worker_ready.connect
def expose_worker_metrics(**kwargs):
    """PROMETHEUS_MULTIPROC_DIR 이 설정된 경우 Worker 지표를 :9101/metrics 로 노출한다."""
    if not os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        return
    from prometheus_client import CollectorRegistry, multiprocess, start_http_server
    from kimchi.metrics import FINISHED, STAGE

    for outcome in ("success", "failure"):
        FINISHED.labels(outcome)
    for stage in ("queue_wait", "end_to_end"):
        STAGE.labels(stage)

    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    start_http_server(9101, addr="0.0.0.0", registry=registry)
