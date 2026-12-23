"""비동기 AI 검사 — Celery Task (Worker 가 실행) 와 작업 등록 함수 (Django View 가 호출).

역할 분리
- View(api_views.py): 입력 · 권한 확인, 이미지 저장, Job(PENDING) 저장, enqueue_inspection_job() 로 큐 등록, 202 응답
- Task(이 파일): job_id 로 Job 을 꺼내 PENDING → RUNNING 으로 바꾸고, 기존 services.execute_inspection() 호출
- Service(services.py): FastAPI 호출 · 판정 · 결과 저장 (동기 처리와 같은 함수, 저장은 여기 한 곳에서만)

큐(Redis)에는 job_id 문자열만 보낸다. 이미지 · 요청 객체는 보내지 않고, Worker 가 DB 에서 다시 읽는다.
(모니터링 실험 요청만 지연 · 강제 오류 값을 함께 보낸다 — experiment.py)
"""

import logging
import time

from celery import shared_task
from django.conf import settings
from django.db import OperationalError
from django.utils import timezone

from .ai_client import AIServerError
from .metrics import FINISHED, RETRIED, STAGE
from .models import InspectionJob
from .pipeline_log import log_event, ms_since
from .services import execute_inspection

logger = logging.getLogger("kimchi.tasks")


# DB 에 연결하지 못하면 Job 을 읽지도 못한 채 큐의 메시지만 사라져 PENDING 에 멈춘다. 최대 2 · 4 · 8 … 초씩 쉬며 6번까지 다시 시도한다.
@shared_task(name="kimchi.run_inspection_job", ignore_result=True,
             autoretry_for=(OperationalError,), retry_backoff=2, retry_backoff_max=30, max_retries=6)
def run_inspection_job(job_id, experiment=None, attempt=0):
    """Worker: 대기(PENDING) 중인 검사 Job 하나를 실행한다.

    중복 실행 방지: PENDING → RUNNING 변경을 조건부 UPDATE 한 번으로 한다. 같은 job_id 가 두 번 전달돼도
    먼저 가져간 쪽만 실행하고, 나머지는 건너뛴다 (결과 · 검출 상세가 두 번 저장되지 않음).
    attempt: 지금까지 자동으로 다시 시도한 횟수. AI 서버가 꺼져 있으면 settings.AI_RETRY_DELAYS 만큼 기다렸다 다시 시도한다.
    """
    t0 = time.perf_counter()
    claimed = InspectionJob.objects.filter(id=job_id, status=InspectionJob.Status.PENDING).update(
        status=InspectionJob.Status.RUNNING
    )
    if not claimed:
        current = InspectionJob.objects.filter(id=job_id).values_list("status", flat=True).first()
        log_event(logger, "task.skip", logging.WARNING, job_id=job_id, status=current or "NOT_FOUND",
                  reason="PENDING 이 아님 (이미 실행됐거나 없는 작업)")
        return

    job = InspectionJob.objects.select_related("device", "user").get(id=job_id)
    queue_wait_s = max(0.0, (timezone.now() - job.created_at).total_seconds())
    queue_wait_ms = round(queue_wait_s * 1000.0, 1)
    if attempt == 0:   # 다시 시도할 때는 AI 서버를 기다린 시간이 섞이므로 처음 한 번만 잰다
        STAGE.labels("queue_wait").observe(queue_wait_s)
        timings = {"queue_wait": queue_wait_ms}
    else:
        timings = {}
    log_event(logger, "task.start", job_id=job_id, task_id=run_inspection_job.request.id,
              status=job.status, queue_wait_ms=queue_wait_ms, attempt=attempt)

    delays = settings.AI_RETRY_DELAYS
    try:
        job, event = execute_inspection(
            device=job.device,
            input_ref=job.input_ref,
            user=job.user,
            job=job,
            timings=timings,
            experiment=experiment,
            raise_retryable=attempt < len(delays),
        )
    except AIServerError as exc:   # AI 서버가 꺼졌거나 준비 중 — FAILED 로 끝내지 않고 대기로 되돌린다
        job.status = InspectionJob.Status.PENDING
        job.durations_ms = {**(job.durations_ms or {}), **timings}
        job.save(update_fields=["status", "durations_ms"])
        RETRIED.inc()
        log_event(logger, "task.retry", logging.WARNING, job_id=job_id, status=job.status, error=exc.code,
                  attempt=attempt + 1, delay_s=delays[attempt], task_ms=ms_since(t0))
        if not enqueue_inspection_job(job, experiment=experiment, attempt=attempt + 1):
            FINISHED.labels("failure").inc()
            STAGE.labels("end_to_end").observe(max(0.0, (timezone.now() - job.created_at).total_seconds()))
        return
    except Exception as exc:
        # execute_inspection 이 저장 오류를 FAILED 로 남긴다. 그 밖의 예외로 RUNNING 에 멈추지 않게 한 번 더 확인.
        InspectionJob.objects.filter(id=job_id, status=InspectionJob.Status.RUNNING).update(
            status=InspectionJob.Status.FAILED, error_message=f"TASK_ERROR: {exc}"
        )
        FINISHED.labels("failure").inc()
        STAGE.labels("end_to_end").observe(max(0.0, (timezone.now() - job.created_at).total_seconds()))
        log_event(logger, "task.error", logging.ERROR, job_id=job_id, status="FAILED",
                  error=type(exc).__name__, task_ms=ms_since(t0))
        return

    outcome = "success" if job.status == InspectionJob.Status.SUCCESS else "failure"
    FINISHED.labels(outcome).inc()
    STAGE.labels("end_to_end").observe(max(0.0, (timezone.now() - job.created_at).total_seconds()))
    log_event(logger, "task.done", job_id=job_id, status=job.status,
              event_id=event.event_id if event else None, error=(job.error_message or "").split(":", 1)[0] or None,
              task_ms=ms_since(t0), queue_wait_ms=queue_wait_ms)


def enqueue_inspection_job(job, experiment=None, attempt=0):
    """View: DB 에 저장(커밋)된 PENDING Job 을 Redis 큐에 등록한다. 성공하면 True.

    등록에 실패하면(Redis 중지 등) Job 을 FAILED(QUEUE_ERROR)로 남기고 False — 접수 성공으로 응답하지 않는다.
    Celery task_id 는 job_id 와 같게 해서 로그 · Redis 메시지를 같은 값으로 찾을 수 있게 한다.
    attempt 가 1 이상이면 자동 재시도다. AI_RETRY_DELAYS 만큼 기다린 뒤 실행되도록 등록한다.
    """
    t0 = time.perf_counter()
    kwargs = {"experiment": experiment} if experiment else {}
    options = {}
    if attempt:
        kwargs["attempt"] = attempt
        options["countdown"] = settings.AI_RETRY_DELAYS[attempt - 1]
    log_event(logger, "queue.publish.start", job_id=job.id, request_id=job.request_id)
    try:
        run_inspection_job.apply_async(
            args=[str(job.id)],
            kwargs=kwargs,
            task_id=str(job.id),
            retry=True,
            retry_policy={"max_retries": 2, "interval_start": 0, "interval_step": 0.5, "interval_max": 1},
            **options,
        )
    except Exception as exc:   # kombu.exceptions.OperationalError 등 (브로커 연결 실패)
        job.status = InspectionJob.Status.FAILED
        job.error_message = f"QUEUE_ERROR: 작업 큐(Redis) 등록 실패 — {type(exc).__name__}"
        job.save(update_fields=["status", "error_message"])
        log_event(logger, "queue.publish.fail", logging.ERROR, job_id=job.id, status=job.status,
                  error=type(exc).__name__, publish_ms=ms_since(t0))
        return False
    log_event(logger, "queue.publish.ok", job_id=job.id, task_id=job.id, publish_ms=ms_since(t0))
    return True
