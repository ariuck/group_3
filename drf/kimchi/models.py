"""STEP 08 DB 구현 — 배추 이물검출 AI 서빙 운영 DB (테이블 8개).

설계 기준: STEP 06 테이블 명세서(6-1) · 제약조건/인덱스(6-2), DB 설계 기준선 v1.0
- 테이블 이름은 명세서대로 Meta.db_table 로 고정한다 (accounts_*, inspections_*).
- choices 만으로는 DB CHECK 가 생기지 않으므로 Meta.constraints 에 CheckConstraint 로 적는다.
- 확정 이물 = is_defect AND is_enabled AND confidence >= 0.50 (Class 0~3, 5, 6)
"""

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

STORE_THRESHOLD = 0.25   # 이 값 이상만 DetectionResult 로 저장
NG_THRESHOLD = 0.50      # 확정 이물(NG) 기준


# ── 1. 사용자 ──────────────────────────────────────────────
class User(AbstractUser):
    class ApprovalStatus(models.TextChoices):
        PENDING = "PENDING", "승인 대기"
        APPROVED = "APPROVED", "승인"
        REJECTED = "REJECTED", "거절"

    approval_status = models.CharField(
        max_length=16, choices=ApprovalStatus.choices, default=ApprovalStatus.APPROVED
    )

    class Meta:
        db_table = "accounts_user"
        constraints = [
            models.CheckConstraint(
                name="ck_user_approval_status",
                condition=Q(approval_status__in=["PENDING", "APPROVED", "REJECTED"]),
            ),
        ]
        indexes = [models.Index(fields=["approval_status"], name="idx_user_approval")]


# ── 2. 장치 (사진이 들어오는 곳) ─────────────────────────────
class Device(models.Model):
    class DeviceType(models.TextChoices):
        WEB_UPLOAD = "web_upload", "웹 업로드"
        CONVEYOR_SIM = "conveyor_sim", "컨베이어 시뮬레이터"
        JETSON_CAMERA = "jetson_camera", "Jetson 카메라"

    device_id = models.CharField(max_length=64, unique=True)   # 예: LINE1-CAM01
    name = models.CharField(max_length=100)
    line_name = models.CharField(max_length=64)
    device_type = models.CharField(
        max_length=30, choices=DeviceType.choices, default=DeviceType.WEB_UPLOAD
    )
    api_key_hash = models.CharField(max_length=128, null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "inspections_device"
        constraints = [
            models.CheckConstraint(
                name="ck_device_type",
                condition=Q(device_type__in=["web_upload", "conveyor_sim", "jetson_camera"]),
            ),
        ]

    def __str__(self):
        return self.device_id


# ── 3. AI 모델 버전 ─────────────────────────────────────────
class AIModel(models.Model):
    model_key = models.CharField(max_length=64)
    version = models.CharField(max_length=32)
    name = models.CharField(max_length=100)

    class Meta:
        db_table = "inspections_aimodel"
        constraints = [
            models.UniqueConstraint(fields=["model_key", "version"], name="uq_aimodel_key_version"),
        ]

    def __str__(self):
        return f"{self.model_key}:{self.version}"


# ── 4. 검출 클래스 (0~6, 7행 고정) ──────────────────────────
class DetectionClass(models.Model):
    class_id = models.SmallIntegerField(primary_key=True)   # 모델 출력 번호 그대로
    class_name = models.CharField(max_length=64, unique=True)
    class_label_ko = models.CharField(max_length=64)
    is_defect = models.BooleanField(default=True)    # 이물인가? (0~6 모두 TRUE)
    is_enabled = models.BooleanField(default=True)   # 집계에 쓰는가? (4 고무장갑만 FALSE)

    class Meta:
        db_table = "inspections_detectionclass"
        constraints = [
            models.CheckConstraint(name="ck_class_id", condition=Q(class_id__gte=0, class_id__lte=6)),
        ]

    def __str__(self):
        return f"{self.class_id} {self.class_label_ko}"


# ── 5. 검사 요청 (Job) ──────────────────────────────────────
class InspectionJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "대기"
        SUCCESS = "SUCCESS", "성공"
        FAILED = "FAILED", "실패"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(   # L1: 자동 컨베이어는 요청자 없음
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="jobs"
    )
    device = models.ForeignKey(Device, on_delete=models.PROTECT, related_name="jobs")  # L2
    task = models.CharField(max_length=32, default="cabbage_inspection")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    request_id = models.UUIDField(default=uuid.uuid4)
    durations_ms = models.JSONField(default=dict, blank=True)   # {"ai_http": 120, "total": 180}
    error_message = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)     # 실패율 교대 집계 기준

    class Meta:
        db_table = "inspections_inspectionjob"
        constraints = [
            models.CheckConstraint(
                name="ck_job_status", condition=Q(status__in=["PENDING", "SUCCESS", "FAILED"])
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_job_status_created"),
            models.Index(fields=["device", "created_at"], name="idx_job_device_created"),
        ]


# ── 6. 검사 결과 (Event, 사진 1장) ──────────────────────────
class InferenceEvent(models.Model):
    class SourceMode(models.TextChoices):
        UPLOAD = "upload", "웹 업로드"
        CONVEYOR_SIM = "conveyor_sim", "컨베이어 시뮬레이터"
        EDGE_PUSH = "edge_push", "Edge 직접 전송"

    class Decision(models.TextChoices):
        OK = "OK", "정상"
        NG = "NG", "불량"
        UNKNOWN = "UNKNOWN", "판정 불가"

    event_id = models.CharField(max_length=180, unique=True)   # 중복 저장 방지
    job = models.OneToOneField(   # L3: Edge 직접 전송은 요청 없음
        InspectionJob, on_delete=models.SET_NULL, null=True, blank=True, related_name="event"
    )
    device = models.ForeignKey(Device, on_delete=models.PROTECT, related_name="events")  # L4
    ai_model = models.ForeignKey(   # L5: 모델 정보 없는 결과는 Mart 에서 'unknown'
        AIModel, on_delete=models.SET_NULL, null=True, blank=True, related_name="events"
    )
    task = models.CharField(max_length=32, default="cabbage_inspection")
    source_mode = models.CharField(max_length=30, choices=SourceMode.choices, default=SourceMode.UPLOAD)
    input_ref = models.CharField(max_length=255)
    predicted_label = models.CharField(max_length=64, default="normal")
    expected_label = models.CharField(max_length=64, null=True, blank=True)  # 운영 사진은 정답 없음 → NULL
    confidence = models.FloatField(null=True, blank=True)
    decision = models.CharField(max_length=8, choices=Decision.choices)
    rule_version = models.CharField(max_length=32, default="v1.0")
    reasons = models.JSONField(default=list, blank=True)
    details = models.JSONField(default=dict, blank=True)
    captured_at = models.DateTimeField(default=timezone.now)   # 결과 교대 집계 기준
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "inspections_inferenceevent"
        constraints = [
            models.CheckConstraint(
                name="ck_event_decision", condition=Q(decision__in=["OK", "NG", "UNKNOWN"])
            ),
            models.CheckConstraint(
                name="ck_event_source_mode",
                condition=Q(source_mode__in=["upload", "conveyor_sim", "edge_push"]),
            ),
            models.CheckConstraint(
                name="ck_event_confidence",
                condition=Q(confidence__isnull=True) | Q(confidence__gte=0, confidence__lte=1),
            ),
        ]
        indexes = [
            models.Index(fields=["captured_at"], name="idx_event_captured"),
            models.Index(fields=["device", "captured_at"], name="idx_event_device_captured"),
            models.Index(fields=["ai_model", "captured_at"], name="idx_event_model_captured"),
            models.Index(fields=["decision", "captured_at"], name="idx_event_decision_captured"),
        ]


# ── 7. 검출 이물 (사진 1장에 여러 개) ───────────────────────
class DetectionResult(models.Model):
    inference_event = models.ForeignKey(   # L6: 결과를 지우면 검출도 같이 삭제
        InferenceEvent, on_delete=models.CASCADE, related_name="detections"
    )
    detection_class = models.ForeignKey(   # L7: 클래스는 지우지 않음 (미사용은 is_enabled)
        DetectionClass, on_delete=models.PROTECT, db_column="class_id", related_name="detections"
    )
    confidence = models.FloatField()
    bbox_x1 = models.FloatField()
    bbox_y1 = models.FloatField()
    bbox_x2 = models.FloatField()
    bbox_y2 = models.FloatField()

    class Meta:
        db_table = "inspections_detectionresult"
        constraints = [
            models.CheckConstraint(
                name="ck_det_confidence", condition=Q(confidence__gte=STORE_THRESHOLD, confidence__lte=1)
            ),
            models.CheckConstraint(
                name="ck_det_bbox",
                condition=Q(bbox_x1__gte=0, bbox_y1__gte=0, bbox_x2__lte=1, bbox_y2__lte=1)
                & Q(bbox_x1__lte=F("bbox_x2"), bbox_y1__lte=F("bbox_y2")),
            ),
        ]
        indexes = [
            models.Index(fields=["inference_event"], name="idx_det_event"),
            models.Index(fields=["detection_class", "confidence"], name="idx_det_class_conf"),
        ]


# ── 8. Data Mart 집계 실행 이력 (FK 없음, D2) ────────────────
class MartSnapshot(models.Model):
    generated_at = models.DateTimeField(default=timezone.now)
    source_count = models.IntegerField(default=0)   # 집계한 원본 Event 수
    output_dir = models.CharField(max_length=255)
    summary = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "inspections_martsnapshot"
        constraints = [
            models.CheckConstraint(name="ck_snapshot_count", condition=Q(source_count__gte=0)),
        ]
