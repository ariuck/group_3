"""D-01 과 같은 집계를 터미널에서 실행: python manage.py refresh_marts"""
import json

from django.core.management.base import BaseCommand, CommandError

from inspections.services.lakehouse import MartValidationError, refresh_marts


class Command(BaseCommand):
    help = "Bronze → Silver → Gold Data Mart 를 만들고 MartSnapshot 1행을 남긴다 (D-01)."

    def handle(self, *args, **opts):
        try:
            s = refresh_marts()
        except MartValidationError as e:
            raise CommandError(f"정합성 검증 실패: {e}")
        self.stdout.write(self.style.SUCCESS(f"MartSnapshot #{s.id} · 원본 Event {s.source_count}건 · {s.output_dir}"))
        self.stdout.write(json.dumps(s.summary["totals"], ensure_ascii=False))
