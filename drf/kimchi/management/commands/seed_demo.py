"""시연·집계 검증용 검사 데이터 만들기 (STEP 09).

컨베이어 라인이 하루 24시간(세 교대) 돌았다고 가정하고 Job · Event · DetectionResult 를 만든다.
판정은 kimchi.services.evaluate_detections() 로 계산하므로 실제 검사(I-01)와 같은 규칙이다.
만든 데이터는 input_ref 가 'demo/' 로 시작해서 --clear 로 이것만 지울 수 있다.

    python manage.py seed_demo                 # 최근 14일, 장치당 하루 40건
    python manage.py seed_demo --days 30 --per-day 60 --clear
"""
import random
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from kimchi.models import (
    AIModel,
    DecisionRule,
    DetectionClass,
    DetectionResult,
    Device,
    InferenceEvent,
    InspectionJob,
)
from kimchi.services import evaluate_detections
from kimchi.shifts import KST

DEMO_PREFIX = "demo/"
DEMO_DEVICES = [  # (장치 코드, 이름, 라인)
    ("LINE1-CAM01", "1라인 카메라 1", "LINE1"),
    ("LINE2-CAM01", "2라인 카메라 1", "LINE2"),
    ("LINE3-CAM01", "3라인 카메라 1", "LINE3"),
]
# 클래스별 등장 가중치 (벌레 · 잎/종이가 흔하고 4번 고무장갑은 드묾)
CLASS_WEIGHTS = {0: 5, 1: 3, 2: 3, 3: 6, 4: 1, 5: 2, 6: 2}


class Command(BaseCommand):
    help = "시연용 검사 데이터(Job · Event · 검출)를 만든다."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=14, help="오늘 포함 며칠치 (기본 14)")
        parser.add_argument("--per-day", type=int, default=40, help="장치 1대당 하루 검사 수 (기본 40)")
        parser.add_argument("--seed", type=int, default=42, help="난수 시드 (같은 값이면 같은 데이터)")
        parser.add_argument("--clear", action="store_true", help="기존 시연 데이터(demo/)를 먼저 지운다")

    def handle(self, *args, days, per_day, seed, clear, **opts):
        rng = random.Random(seed)
        rule = DecisionRule.objects.get(is_active=True)
        model = AIModel.objects.filter(is_active=True).first()
        classes = {c.class_id: c for c in DetectionClass.objects.all()}
        if len(classes) < 7:
            self.stderr.write("DetectionClass 시드가 없습니다. 먼저 migrate 하세요.")
            return

        with transaction.atomic():
            if clear:
                n_ev, _ = InferenceEvent.objects.filter(job__input_ref__startswith=DEMO_PREFIX).delete()
                n_job, _ = InspectionJob.objects.filter(input_ref__startswith=DEMO_PREFIX).delete()
                self.stdout.write(f"기존 시연 데이터 삭제: Event·검출 {n_ev}행, Job {n_job}행")

            devices = []
            for code, name, line in DEMO_DEVICES:
                dev, _ = Device.objects.get_or_create(
                    device_id=code, defaults=dict(name=name, line_name=line)
                )
                devices.append(dev)

            today = timezone.now().astimezone(KST).date()
            counts = {"OK": 0, "NG": 0, "UNKNOWN": 0, "FAILED": 0}
            for d in range(days - 1, -1, -1):
                day = today - timedelta(days=d)
                for dev in devices:
                    for seq in range(1, per_day + 1):
                        captured = self._random_time(rng, day)
                        if captured > timezone.now():
                            continue
                        counts[self._make_one(rng, dev, captured, seq, rule, model, classes)] += 1

        total = sum(counts.values())
        self.stdout.write(self.style.SUCCESS(
            f"시연 데이터 {total}건 생성 (장치 {len(devices)}대 · {days}일): "
            f"OK {counts['OK']} · NG {counts['NG']} · 판정보류 {counts['UNKNOWN']} · 작업 실패 {counts['FAILED']}"
        ))

    @staticmethod
    def _random_time(rng, day):
        """KST 하루 안의 임의 시각 (aware, UTC 로 저장됨)."""
        sec = rng.randrange(24 * 3600)
        return datetime.combine(day, time(0, 0), tzinfo=KST) + timedelta(seconds=sec)

    def _make_one(self, rng, dev, captured, seq, rule, model, classes):
        stamp = captured.astimezone(KST)
        job = InspectionJob.objects.create(
            device=dev,
            input_ref=f"{DEMO_PREFIX}{dev.device_id}/{stamp:%Y%m%d-%H%M%S}-{seq:04d}.jpg",
            status=InspectionJob.Status.PENDING,
        )
        # created_at 은 auto_now_add 라 생성 뒤 촬영 시각으로 맞춘다
        ai_http = round(rng.uniform(70, 220), 1)
        if rng.random() < 0.02:  # 약 2% AI 서버 오류
            InspectionJob.objects.filter(pk=job.pk).update(
                status=InspectionJob.Status.FAILED,
                error_message="AI_TIMEOUT: FastAPI 응답 5000ms 초과",
                durations_ms={"total": 5000},
                created_at=captured,
            )
            return "FAILED"

        boxes = []
        roll = rng.random()
        if roll < 0.10:  # 이물 확실
            boxes.append(self._box(rng, classes, rng.uniform(0.55, 0.97)))
        elif roll < 0.14:  # 애매한 박스 → 판정보류
            boxes.append(self._box(rng, classes, rng.uniform(0.26, 0.49)))
        if rng.random() < 0.15:  # 버려지는 약한 박스
            boxes.append(self._box(rng, classes, rng.uniform(0.05, 0.24)))

        decision, label, top_conf, reasons, saved = evaluate_detections(boxes, rule, classes)
        inference_ms = round(rng.uniform(18, 60), 1)
        event = InferenceEvent.objects.create(
            event_id=f"{dev.device_id}-{stamp:%Y%m%d-%H%M%S}-{seq:04d}",
            job=job,
            ai_model=model,
            decision_rule=rule,
            predicted_label=label,
            confidence=top_conf,
            decision=decision,
            reasons=reasons,
            details={"inference_ms": inference_ms, "width": 1280, "height": 720},
            captured_at=captured,
        )
        DetectionResult.objects.bulk_create(
            DetectionResult(
                inference_event=event,
                detection_class_id=b["class_id"],
                confidence=b["confidence"],
                bbox_x1=b["bbox"][0], bbox_y1=b["bbox"][1], bbox_x2=b["bbox"][2], bbox_y2=b["bbox"][3],
            )
            for b in saved
        )
        InspectionJob.objects.filter(pk=job.pk).update(
            status=InspectionJob.Status.SUCCESS,
            durations_ms={"ai_http": ai_http, "total": round(ai_http + rng.uniform(5, 30), 1)},
            created_at=captured,
        )
        return decision

    @staticmethod
    def _box(rng, classes, conf):
        cid = rng.choices(list(CLASS_WEIGHTS), weights=list(CLASS_WEIGHTS.values()))[0]
        x1, y1 = rng.uniform(0, 0.8), rng.uniform(0, 0.8)
        w, h = rng.uniform(0.03, 0.15), rng.uniform(0.03, 0.15)
        return {"class_id": cid, "confidence": round(conf, 4),
                "bbox": [round(x1, 4), round(y1, 4), round(min(x1 + w, 1), 4), round(min(y1 + h, 1), 4)]}
