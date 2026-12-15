"""검사 원본 이미지 보관 기간 정리.

기본 동작은 dry-run이다. 실제 삭제는 --execute를 명시해야 한다.
오래된 SUCCESS/FAILED Job만 대상으로 하며, PENDING/RUNNING 또는 보존 기간 내
다른 Job이 같은 이미지를 참조하면 삭제하지 않는다. Job 이력은 남기고 input_ref는
archived/ 접두어로 바꿔 이미지가 만료됐음을 구분한다.
"""
from datetime import timedelta
from pathlib import PurePosixPath

from django.core.management.base import BaseCommand, CommandError
from django.core.files.storage import default_storage
from django.utils import timezone

from kimchi.models import InspectionJob


class Command(BaseCommand):
    help = "보존 기간이 지난 검사 원본 이미지를 정리한다 (기본은 미리보기만)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90, help="이미지 보존 기간(일, 기본 90)")
        parser.add_argument("--execute", action="store_true", help="실제 파일 삭제 및 Job 참조 만료 처리")

    def handle(self, *args, **opts):
        days = opts["days"]
        if days < 1:
            raise CommandError("--days는 1 이상이어야 합니다.")
        cutoff = timezone.now() - timedelta(days=days)
        terminal = [InspectionJob.Status.SUCCESS, InspectionJob.Status.FAILED]
        candidates = InspectionJob.objects.filter(
            status__in=terminal, created_at__lt=cutoff, input_ref__startswith="inspect/"
        ).order_by("created_at")

        grouped = {}
        for job in candidates.iterator():
            grouped.setdefault(job.input_ref, []).append(job)

        removed = 0
        skipped = 0
        for ref, jobs in grouped.items():
            still_referenced = InspectionJob.objects.filter(input_ref=ref).exclude(
                status__in=terminal, created_at__lt=cutoff
            ).exists()
            if still_referenced:
                skipped += 1
                self.stdout.write(f"보류(다른 작업에서 사용 중): {ref}")
                continue

            exists = default_storage.exists(ref)
            if opts["execute"]:
                if exists:
                    default_storage.delete(ref)
                expired_ref = f"archived/{PurePosixPath(ref).name}"
                InspectionJob.objects.filter(input_ref=ref).update(input_ref=expired_ref)
                removed += 1
            else:
                self.stdout.write(f"대상: {ref} ({len(jobs)}개 Job, 파일 {'있음' if exists else '없음'})")

        if opts["execute"]:
            self.stdout.write(self.style.SUCCESS(f"{removed}개 이미지 참조를 만료 처리했습니다. 보류 {skipped}개."))
        else:
            self.stdout.write(f"미리보기 완료: {len(grouped) - skipped}개 후보, {skipped}개 보류. 실제 삭제하려면 --execute를 지정하세요.")
