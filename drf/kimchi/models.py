"""STEP 08 DB 구현 — 배추 이물검출 AI 서빙 운영 DB (테이블 11개).

설계 기준: Figma 3조-김치워리어 v1.1 (STEP 04~07, 06-1 테이블 명세서, 06-2 제약/인덱스)
- 테이블 이름은 명세서대로 Meta.db_table 로 고정한다 (accounts_*, inspections_*).
- choices 만으로는 DB CHECK 가 생기지 않으므로 Meta.constraints 에 CheckConstraint 로 적는다.
- 엣지 장치·수동 업로드·Google 로그인은 v1.1 에서 제외되었고 모든 결과는 InspectionJob(1:1)을 거친다.
- 확정 이물 = is_defect AND is_enabled AND confidence >= decision_rule.ng_threshold (Class 0~3, 5, 6)

컬럼 이름: Django 는 FK 컬럼 뒤에 _id 를 붙이므로 명세서 이름과 맞추려고
  retry_of · reviewed_by · action_by · created_by · written_by · confirmed_by · class_id 에 db_column 을 지정한다.

삭제 규칙(ON DELETE)은 모두 DB(PostgreSQL FK)에 건다 — DBeaver · SQL 직접 삭제에도 같은 규칙.
  CASCADE  → DB_CASCADE   (ON DELETE CASCADE)
  SET_NULL → DB_SET_NULL  (ON DELETE SET NULL)
  PROTECT  → DO_NOTHING   (ON DELETE NO ACTION: 참조가 있으면 DB 가 삭제를 거절, IntegrityError)
  Django 6.1 은 한 모델 안에서 Python 쪽 규칙(PROTECT)과 DB 쪽 규칙을 섞지 못한다(E050).
  사용자 · 장치는 지우지 않고 is_active=False 로 끈다.

기본값은 default(파이썬)와 db_default(DB DEFAULT)를 함께 둔다 — SQL 로 직접 넣어도 명세서 기본값이 들어간다.

인덱스: Django 는 FK 마다 인덱스를 자동으로 만든다. 이름 붙인 인덱스(idx_*)나 UNIQUE(uq_*)의
  첫 컬럼과 같은 FK 는 db_index=False 로 자동 인덱스를 끈다 — 같은 내용의 인덱스를 두 번 갱신하지 않게.
  (UserLine.user, InspectionJob.device, InferenceEvent.ai_model, DetectionResult.inference_event · detection_class)
  복합 인덱스의 첫 컬럼만으로도 조회 · FK 삭제 확인에 쓰인다.
"""

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Now, UUID4
from django.utils import timezone

STORE_THRESHOLD = 0.25   # DetectionResult 저장 하한선 (DB CHECK)
NG_THRESHOLD = 0.50      # 기본 확정 이물(NG) 기준 (활성 DecisionRule v1.0)


# ── 1. 사용자 ──────────────────────────────────────────────
class User(AbstractUser):
    class ApprovalStatus(models.TextChoices):
        PENDING = "PENDING", "승인 대기"
        APPROVED = "APPROVED", "승인"
        REJECTED = "REJECTED", "반려"

    approval_status = models.CharField(
        max_length=16, choices=ApprovalStatus.choices, default=ApprovalStatus.APPROVED,
        db_default=ApprovalStatus.APPROVED,
    )
    # AbstractUser 필드를 다시 선언해 DB DEFAULT 를 명세서(TRUE · FALSE · now())와 맞춘다
    is_active = models.BooleanField("active", default=True, db_default=True)
    is_staff = models.BooleanField("staff status", default=False, db_default=False)   # TRUE = 관리자
    date_joined = models.DateTimeField("date joined", default=timezone.now, db_default=Now())

    class Meta:
        db_table = "accounts_user"
        constraints = [
            models.CheckConstraint(
                name="ck_user_approval_status",
                condition=Q(approval_status__in=["PENDING", "APPROVED", "REJECTED"]),
            ),
        ]
        indexes = [models.Index(fields=["approval_status"], name="idx_user_approval")]


# ── 2. 장치 (라인 카메라) ──────────────────────────────────
class Device(models.Model):
    class DeviceType(models.TextChoices):
        CONVEYOR_SIM = "conveyor_sim", "컨베이어 카메라"

    device_id = models.CharField(max_length=64, unique=True)   # 예: LINE1-CAM01
    name = models.CharField(max_length=100)
    line_name = models.CharField(max_length=64)
    device_type = models.CharField(
        max_length=30, choices=DeviceType.choices, default=DeviceType.CONVEYOR_SIM,
        db_default=DeviceType.CONVEYOR_SIM,
    )
    is_running = models.BooleanField(default=False, db_default=False)            # 라인 운전 중 여부 (시작 · 정지)
    is_active = models.BooleanField(default=True, db_default=True)   # FALSE = 사용 중지 (시작 불가)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "inspections_device"
        constraints = [
            models.CheckConstraint(
                name="ck_device_type",
                condition=Q(device_type__in=["conveyor_sim"]),
            ),
        ]

    def __str__(self):
        return self.device_id


# ── 3. 작업자 담당 라인 (User — Device N:M 연결) ──────────
class UserLine(models.Model):
    user = models.ForeignKey(   # 인덱스는 uq_userline_user_device(user, device) 가 대신함
        User, on_delete=models.DB_CASCADE, related_name="assigned_lines", db_index=False
    )
    device = models.ForeignKey(Device, on_delete=models.DB_CASCADE, related_name="assigned_users")

    class Meta:
        db_table = "inspections_userline"
        constraints = [
            models.UniqueConstraint(fields=["user", "device"], name="uq_userline_user_device"),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.device.device_id}"


# ── 4. AI 모델 버전 ─────────────────────────────────────────
class AIModel(models.Model):
    model_key = models.CharField(max_length=64)
    version = models.CharField(max_length=32)
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=False, db_default=False)   # 사용 버전 (TRUE 는 1개만)

    class Meta:
        db_table = "inspections_aimodel"
        constraints = [
            models.UniqueConstraint(fields=["model_key", "version"], name="uq_aimodel_key_version"),
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="uq_aimodel_single_active",
            ),
        ]

    def __str__(self):
        return f"{self.model_key}:{self.version}"


# ── 5. 판정 기준 (DecisionRule) ─────────────────────────────
class DecisionRule(models.Model):
    version = models.CharField(max_length=32, unique=True)     # 예: v1.0
    ng_threshold = models.FloatField(default=NG_THRESHOLD, db_default=NG_THRESHOLD)
    review_threshold = models.FloatField(default=STORE_THRESHOLD, db_default=STORE_THRESHOLD)
    is_active = models.BooleanField(default=False, db_default=False)   # 활성 규칙은 1개만
    created_by = models.ForeignKey(
        User, on_delete=models.DB_SET_NULL, null=True, blank=True,
        db_column="created_by", related_name="created_rules",
    )
    created_at = models.DateTimeField(default=timezone.now, db_default=Now())

    class Meta:
        db_table = "inspections_decisionrule"
        constraints = [
            models.CheckConstraint(
                name="ck_rule_thresholds",
                condition=(
                    Q(review_threshold__gte=0)
                    & Q(review_threshold__lt=F("ng_threshold"))
                    & Q(ng_threshold__lte=1)
                ),
            ),
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="uq_decisionrule_single_active",
            ),
        ]

    def __str__(self):
        return f"{self.version} (review>={self.review_threshold}, ng>={self.ng_threshold})"


# ── 6. 검출 클래스 (0~6, 7행 고정) ──────────────────────────
class DetectionClass(models.Model):
    class_id = models.SmallIntegerField(primary_key=True)   # 모델 출력 번호 그대로
    class_name = models.CharField(max_length=64, unique=True)
    class_label_ko = models.CharField(max_length=64)
    is_defect = models.BooleanField(default=True, db_default=True)    # 이물인가? (0~6 모두 TRUE)
    is_enabled = models.BooleanField(default=True, db_default=True)   # 집계에 쓰는가? (4 고무장갑만 FALSE → 검출 시 판정보류)

    class Meta:
        db_table = "inspections_detectionclass"
        constraints = [
            models.CheckConstraint(name="ck_class_id", condition=Q(class_id__gte=0, class_id__lte=6)),
        ]

    def __str__(self):
        return f"{self.class_id} {self.class_label_ko}"


# ── 7. 검사 요청 (Job) ──────────────────────────────────────
class InspectionJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "대기"
        RUNNING = "RUNNING", "실행 중"
        SUCCESS = "SUCCESS", "성공"
        FAILED = "FAILED", "실패"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, db_default=UUID4(), editable=False)
    user = models.ForeignKey(   # L1: 라인을 시작한 사람
        User, on_delete=models.DB_SET_NULL, null=True, blank=True, related_name="jobs"
    )
    device = models.ForeignKey(   # L2 · 인덱스는 idx_job_device_created(device, created_at) 가 대신함
        Device, on_delete=models.DO_NOTHING, related_name="jobs", db_index=False
    )
    task = models.CharField(max_length=32, default="cabbage_inspection", db_default="cabbage_inspection")
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_default=Status.PENDING
    )
    input_ref = models.CharField(max_length=255)               # 촬영 이미지 경로 (재시도 R-03 지원)
    request_id = models.UUIDField(default=uuid.uuid4, db_default=UUID4(), unique=True)
    durations_ms = models.JSONField(default=dict, db_default={}, blank=True)   # {"ai_http": 120, "total": 180}
    error_message = models.TextField(null=True, blank=True)
    retry_of = models.ForeignKey(   # 재시도한 원래 Job
        "self", on_delete=models.DB_SET_NULL, null=True, blank=True,
        db_column="retry_of", related_name="retries",
    )
    created_at = models.DateTimeField(default=timezone.now, db_default=Now())   # 실패율 교대 집계 기준

    class Meta:
        db_table = "inspections_inspectionjob"
        constraints = [
            models.CheckConstraint(
                name="ck_job_status",
                condition=Q(status__in=["PENDING", "RUNNING", "SUCCESS", "FAILED"]),
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_job_status_created"),
            models.Index(fields=["device", "created_at"], name="idx_job_device_created"),
        ]

    def __str__(self):
        return f"{self.id} ({self.status})"


# ── 8. 검사 결과 (Event, 사진 1장, Job 과 1:1) ───────────────
class InferenceEvent(models.Model):
    class SourceMode(models.TextChoices):
        CONVEYOR_SIM = "conveyor_sim", "컨베이어 카메라"

    class Decision(models.TextChoices):
        OK = "OK", "정상"
        NG = "NG", "불량"
        UNKNOWN = "UNKNOWN", "판정보류"

    class ActionType(models.TextChoices):
        REMOVED = "REMOVED", "제거"
        REINSERTED = "REINSERTED", "재투입"

    event_id = models.CharField(max_length=180, unique=True)   # 멱등성 키 (중복 저장 방지)
    job = models.OneToOneField(   # L3: 모든 결과는 Job 을 거침 (1:1)
        InspectionJob, on_delete=models.DO_NOTHING, related_name="event"
    )
    ai_model = models.ForeignKey(   # L5: 모델 정보 없는 결과는 Mart 에서 "unknown"
        AIModel, on_delete=models.DB_SET_NULL, null=True, blank=True, related_name="events",
        db_index=False,   # 인덱스는 idx_event_model_captured(ai_model, captured_at) 가 대신함
    )
    task = models.CharField(max_length=32, default="cabbage_inspection", db_default="cabbage_inspection")
    source_mode = models.CharField(
        max_length=30, choices=SourceMode.choices, default=SourceMode.CONVEYOR_SIM,
        db_default=SourceMode.CONVEYOR_SIM,
    )
    predicted_label = models.CharField(max_length=64, default="normal", db_default="normal")
    expected_label = models.CharField(max_length=64, null=True, blank=True)  # 운영 사진은 정답 없음 → NULL
    confidence = models.FloatField(null=True, blank=True)
    decision = models.CharField(max_length=8, choices=Decision.choices)
    decision_rule = models.ForeignKey(
        DecisionRule, on_delete=models.DO_NOTHING, related_name="events"
    )

    # v1.1 판정 검토(SCR-08) · NG 조치(I-06)
    final_decision = models.CharField(max_length=8, choices=Decision.choices, null=True, blank=True)
    reviewed_by = models.ForeignKey(
        User, on_delete=models.DB_SET_NULL, null=True, blank=True,
        db_column="reviewed_by", related_name="reviewed_events",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_reason = models.TextField(null=True, blank=True)
    action_type = models.CharField(max_length=16, choices=ActionType.choices, null=True, blank=True)
    action_by = models.ForeignKey(
        User, on_delete=models.DB_SET_NULL, null=True, blank=True,
        db_column="action_by", related_name="actioned_events",
    )
    action_at = models.DateTimeField(null=True, blank=True)

    reasons = models.JSONField(default=list, db_default=[], blank=True)
    details = models.JSONField(default=dict, db_default={}, blank=True)
    captured_at = models.DateTimeField(default=timezone.now, db_default=Now())   # 결과 교대 집계 기준
    recorded_at = models.DateTimeField(default=timezone.now, db_default=Now())

    @property
    def device(self):
        return self.job.device

    @property
    def input_ref(self):
        return self.job.input_ref

    class Meta:
        db_table = "inspections_inferenceevent"
        constraints = [
            models.CheckConstraint(
                name="ck_event_decision", condition=Q(decision__in=["OK", "NG", "UNKNOWN"])
            ),
            models.CheckConstraint(
                name="ck_event_final_decision",
                condition=Q(final_decision__isnull=True) | Q(final_decision__in=["OK", "NG", "UNKNOWN"]),
            ),
            models.CheckConstraint(
                name="ck_event_action_type",
                condition=Q(action_type__isnull=True) | Q(action_type__in=["REMOVED", "REINSERTED"]),
            ),
            models.CheckConstraint(
                name="ck_event_source_mode",
                condition=Q(source_mode__in=["conveyor_sim"]),
            ),
            models.CheckConstraint(
                name="ck_event_confidence",
                condition=Q(confidence__isnull=True) | Q(confidence__gte=0, confidence__lte=1),
            ),
        ]
        indexes = [
            models.Index(fields=["captured_at"], name="idx_event_captured"),
            models.Index(fields=["ai_model", "captured_at"], name="idx_event_model_captured"),
            models.Index(fields=["decision", "captured_at"], name="idx_event_decision_captured"),
            models.Index(fields=["final_decision"], name="idx_event_final_decision"),
        ]

    def __str__(self):
        return f"{self.event_id} ({self.decision})"


# ── 9. 검출 이물 (사진 1장에 여러 개) ───────────────────────
class DetectionResult(models.Model):
    inference_event = models.ForeignKey(   # L6: 결과를 지우면 검출도 같이 삭제
        InferenceEvent, on_delete=models.DB_CASCADE, related_name="detections",
        db_index=False,   # 인덱스는 idx_det_event 하나만 (자동 인덱스와 내용이 같았음)
    )
    detection_class = models.ForeignKey(   # L7: 클래스는 지우지 않음 (미사용은 is_enabled)
        DetectionClass, on_delete=models.DO_NOTHING, db_column="class_id", related_name="detections",
        db_index=False,   # 인덱스는 idx_det_class_conf(class_id, confidence) 가 대신함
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


# ── 10. 교대 인수인계 메모 (HandoverNote) ───────────────────
class HandoverNote(models.Model):
    class Shift(models.TextChoices):
        DAY = "DAY", "주간 (08~16)"
        NIGHT = "NIGHT", "야간 (16~24)"
        OFF_SHIFT = "OFF_SHIFT", "교대 외 (00~08)"

    date = models.DateField()                                  # 교대 날짜 (KST)
    shift = models.CharField(max_length=16, choices=Shift.choices)
    device = models.ForeignKey(Device, on_delete=models.DO_NOTHING, related_name="handover_notes")
    note = models.TextField()
    written_by = models.ForeignKey(
        User, on_delete=models.DO_NOTHING,   # v1.1: PROTECT(DB NO ACTION) · NOT NULL
        db_column="written_by", related_name="written_handover_notes",
    )
    written_at = models.DateTimeField(default=timezone.now, db_default=Now())
    confirmed_by = models.ForeignKey(
        User, on_delete=models.DB_SET_NULL, null=True, blank=True,
        db_column="confirmed_by", related_name="confirmed_handover_notes",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "inspections_handovernote"
        constraints = [
            models.CheckConstraint(
                name="ck_handover_shift",
                condition=Q(shift__in=["DAY", "NIGHT", "OFF_SHIFT"]),
            ),
            models.UniqueConstraint(
                fields=["date", "shift", "device"], name="uq_handover_date_shift_device"
            ),
        ]

    def __str__(self):
        return f"{self.date} {self.shift} {self.device.device_id}"


# ── 11. Data Mart 집계 실행 이력 (FK 없음, D2) ───────────────
class MartSnapshot(models.Model):
    generated_at = models.DateTimeField(default=timezone.now, db_default=Now())
    source_count = models.IntegerField(default=0, db_default=0)   # 집계한 원본 Event 수
    output_dir = models.CharField(max_length=255)
    summary = models.JSONField(default=dict, db_default={}, blank=True)

    class Meta:
        db_table = "inspections_martsnapshot"
        constraints = [
            models.CheckConstraint(name="ck_snapshot_count", condition=Q(source_count__gte=0)),
        ]
