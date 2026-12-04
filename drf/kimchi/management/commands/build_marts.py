"""STEP 09: python manage.py build_marts [--sample] [--out marts/<시각>]"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from kimchi.marts import write_marts
from kimchi.sample_data import load_step07_sample


class Command(BaseCommand):
    help = "운영 DB → Data Mart 4개(CSV) 집계 + MartSnapshot 기록"

    def add_arguments(self, parser):
        parser.add_argument("--sample", action="store_true", help="STEP 07 검증 시나리오를 먼저 넣는다")
        parser.add_argument("--out", default=None, help="출력 폴더 (기본: marts/<시각>)")

    def handle(self, *args, sample, out, **kwargs):
        if sample:
            load_step07_sample()
        out = out or f"marts/{timezone.localtime():%Y%m%d_%H%M%S}"
        snapshot, marts = write_marts(out)
        for name, rows in marts.items():
            self.stdout.write(f"{name}: {len(rows)}줄")
        self.stdout.write(self.style.SUCCESS(f"MartSnapshot #{snapshot.id} → {out}"))
        self.stdout.write(str(snapshot.summary))
