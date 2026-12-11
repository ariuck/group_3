"""멈춘 검사 작업을 FAILED 로 정리: python manage.py fail_stuck_jobs --dry-run

추론 중 Worker 가 강제로 꺼지면 Job 이 RUNNING 에 남는다. 화면의 실패 목록(R-01) · 재시도(R-03)는 FAILED 만 다루므로,
멈춘 Job 을 FAILED(STUCK_JOB)로 바꿔 관리자가 다시 재시도할 수 있게 한다.
"""
from datetime import timedelta

from celery import current_app
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from kimchi.models import InspectionJob


def active_job_ids():
    """지금 Worker 가 실행 중인 job_id (Celery task_id 와 같은 값). 응답한 Worker 가 없으면 빈 집합."""
    workers = current_app.control.inspect(timeout=2).active() or {}
    return {task["id"] for tasks in workers.values() for task in tasks}


class Command(BaseCommand):
    help = "오래 RUNNING 에 멈춘 검사 Job 을 FAILED(STUCK_JOB)로 바꾼다. Worker 가 실행 중인 Job 은 건드리지 않는다."

    def add_arguments(self, parser):
        parser.add_argument("--minutes", type=int, default=30, help="접수한 지 이 시간(분)이 넘은 Job 만 (기본 30)")
        parser.add_argument("--include-pending", action="store_true",
                            help="PENDING 도 정리한다 (Redis 데이터가 사라졌을 때만. 평소 PENDING 은 Worker 를 켜면 처리된다)")
        parser.add_argument("--dry-run", action="store_true", help="대상만 보여 주고 바꾸지 않는다")

    def handle(self, *args, **opts):
        if opts["minutes"] < 1:
            raise CommandError("--minutes 는 1 이상이어야 합니다.")
        statuses = [InspectionJob.Status.RUNNING]
        if opts["include_pending"]:
            statuses.append(InspectionJob.Status.PENDING)
        limit = timezone.now() - timedelta(minutes=opts["minutes"])
        # DB 를 먼저 읽고 Worker 를 확인한다. 그사이 끝난 Job 은 아래 조건부 UPDATE 에서 걸러진다.
        jobs = list(InspectionJob.objects.filter(status__in=statuses, created_at__lt=limit).order_by("created_at"))
        if not jobs:
            self.stdout.write("멈춘 작업이 없습니다.")
            return
        try:
            active = active_job_ids()
        except Exception as e:   # Redis 중지 등 — 실행 중인지 알 수 없으면 바꾸지 않는다
            raise CommandError(f"Worker 상태를 확인할 수 없어 중단합니다 (Redis 확인): {type(e).__name__}")

        changed = 0
        for job in jobs:
            if str(job.id) in active:
                self.stdout.write(f"건너뜀 (Worker 실행 중): {job.id}")
                continue
            if opts["dry_run"]:
                self.stdout.write(f"대상: {job.id} {job.status}")
                continue
            changed += InspectionJob.objects.filter(id=job.id, status=job.status).update(
                status=InspectionJob.Status.FAILED,
                error_message=f"STUCK_JOB: {job.status} 상태로 멈춰 있어 실패로 정리함",
            )
        if not opts["dry_run"]:
            self.stdout.write(self.style.SUCCESS(f"{changed}건을 FAILED(STUCK_JOB)로 바꿨습니다."))
