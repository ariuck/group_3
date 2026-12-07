"""inspections 앱 — 배추 이물검출 운영 DB (DB 설계 v1.1 · STEP 06-1 / 06-2).

테이블 이름은 앱이름_모델이름(소문자) 규칙으로 명세서와 같게 만들어진다.
  예) InspectionJob → inspections_inspectionjob

컬럼 이름 주의
  Django 는 FK 컬럼 뒤에 _id 를 붙인다(reviewed_by → reviewed_by_id).
  명세서 이름과 맞추려고 retry_of · reviewed_by · action_by · created_by ·
  written_by · confirmed_by · class_id 에는 db_column 을 지정했다.

삭제 규칙(ON DELETE, 설계)
  PROTECT  장치 · 클래스 · 판정 규칙 · Event의 Job · 메모 작성자 (기록이 있으면 삭제 불가)
  SET_NULL 사용자(작성자 제외) · 모델 · 재시도 원본
  CASCADE  검사 결과 → 검출 객체, 사용자 · 장치 → 담당 라인

삭제 규칙은 모두 DB(PostgreSQL FK)에 건다 — DBeaver ERD · SQL 직접 삭제에도 같은 규칙.
  CASCADE  → DB_CASCADE   (ON DELETE CASCADE)
  SET_NULL → DB_SET_NULL  (ON DELETE SET NULL)
  PROTECT  → DO_NOTHING   (ON DELETE NO ACTION: 참조가 있으면 DB 가 삭제를 거절, IntegrityError)
Django 6.1 은 한 모델 안에서 Python 쪽 규칙(PROTECT 등)과 DB 쪽 규칙을 섞지 못하게 막으므로
(models.E050) PROTECT 대신 DO_NOTHING 을 쓴다. 사용자 · 장치는 지우지 않고 is_active=False 로 끈다.

기본값은 default(파이썬)와 db_default(DB DEFAULT)를 함께 둔다 — DBeaver · SQL 로 직접 넣어도 명세서 기본값이 들어간다.

choices 는 앱 검증만 하므로, PostgreSQL 에서도 막히도록 CheckConstraint 를 함께 둔다.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Now, UUID4
from django.utils import timezone

TASK_CABBAGE = "cabbage_inspection"


class Decision(models.TextChoices):
    OK = "OK", "정상"
    NG = "NG", "불량"
    UNKNOWN = "UNKNOWN", "판정보류"


class Shift(models.TextChoices):
    """교대 (KST). DAY 08~16 · NIGHT 16~24 · OFF_SHIFT 00~08"""

    DAY = "DAY", "주간"
    NIGHT = "NIGHT", "야간"
    OFF_SHIFT = "OFF_SHIFT", "심야"


# ───────────────────────── 기준 정보 ─────────────────────────


class Device(models.Model):
    """라인 카메라 1대당 1줄."""

    class DeviceType(models.TextChoices):
        CONVEYOR_SIM = "conveyor_sim", "컨베이어 카메라"

    # id(BIGINT PK)는 DEFAULT_AUTO_FIELD 로 자동 생성
    device_id = models.CharField(max_length=64, unique=True, help_text="장치 코드 LINE1-CAM01 (FK 아님)")
    name = models.CharField(max_length=100)
    line_name = models.CharField(max_length=64, help_text="LINE1, LINE2")
    device_type = models.CharField(
        max_length=30,
        choices=DeviceType.choices,
        default=DeviceType.CONVEYOR_SIM,
        db_default=DeviceType.CONVEYOR_SIM,
    )
    is_running = models.BooleanField(default=False, db_default=False, help_text="라인 운전 중 (시작 · 정지)")
    is_active = models.BooleanField(default=True, db_default=True, help_text="FALSE = 사용 중지 (시작 불가)")
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(device_type__in=["conveyor_sim"]), name="ck_device_device_type"
            ),
        ]

    def __str__(self):
        return self.device_id


class UserLine(models.Model):
    """작업자 × 라인 1쌍당 1줄 (담당 라인 배정)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.DB_CASCADE, related_name="lines")
    device = models.ForeignKey(Device, on_delete=models.DB_CASCADE, related_name="user_lines")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "device"], name="uq_userline_user_device"),
        ]

    def __str__(self):
        return f"{self.user_id} → {self.device_id}"


class AIModel(models.Model):
    """모델 버전 1개당 1줄. is_active=TRUE 는 1개만."""

    model_key = models.CharField(max_length=64, help_text="예: yolo11s_cabbage")
    version = models.CharField(max_length=32, help_text="예: exp050")
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=False, db_default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["model_key", "version"], name="uq_aimodel_key_version"),
            models.UniqueConstraint(
                fields=["is_active"], condition=Q(is_active=True), name="uq_aimodel_one_active"
            ),
        ]

    def __str__(self):
        return f"{self.model_key}:{self.version}"


class DecisionRule(models.Model):
    """판정 규칙 버전 1개당 1줄. 0 ≤ review < ng ≤ 1, 활성 규칙은 1개만."""

    version = models.CharField(max_length=32, unique=True, help_text="예: v1.0")
    ng_threshold = models.FloatField(default=0.50, db_default=0.50, help_text="이 값 이상이면 NG")
    review_threshold = models.FloatField(default=0.25, db_default=0.25, help_text="이 값 이상 ~ NG 미만은 판정보류")
    is_active = models.BooleanField(default=False, db_default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.DB_SET_NULL,
        null=True,
        blank=True,
        db_column="created_by",
        related_name="created_rules",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_default=Now())

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(review_threshold__gte=0)
                & Q(review_threshold__lt=F("ng_threshold"))
                & Q(ng_threshold__lte=1),
                name="ck_rule_threshold_order",
            ),
            models.UniqueConstraint(
                fields=["is_active"], condition=Q(is_active=True), name="uq_rule_one_active"
            ),
        ]

    def __str__(self):
        return self.version


class DetectionClass(models.Model):
    """클래스 1개당 1줄. PK = 모델 출력 번호(0~6, 재번호 금지)."""

    class_id = models.SmallIntegerField(primary_key=True)
    class_name = models.CharField(max_length=64, unique=True, help_text="dataset.yaml 과 동일")
    class_label_ko = models.CharField(max_length=64)
    is_defect = models.BooleanField(default=True, db_default=True)
    is_enabled = models.BooleanField(default=True, db_default=True, help_text="FALSE 클래스 검출 시 UNKNOWN")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(class_id__gte=0) & Q(class_id__lte=6), name="ck_class_id_range"
            ),
        ]

    def __str__(self):
        return f"{self.class_id} {self.class_name}"


# ───────────────────────── 검사 기록 ─────────────────────────


class InspectionJob(models.Model):
    """검사 요청 1회당 1줄 (실패도 남는다). FAILED ≠ NG."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "대기"
        SUCCESS = "SUCCESS", "성공"
        FAILED = "FAILED", "실패"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, db_default=UUID4(), editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.DB_SET_NULL,
        null=True,
        blank=True,
        related_name="jobs",
        help_text="라인을 시작한 사람",
    )
    device = models.ForeignKey(Device, on_delete=models.DO_NOTHING, related_name="jobs")
    retry_of = models.ForeignKey(
        "self",
        on_delete=models.DB_SET_NULL,
        null=True,
        blank=True,
        db_column="retry_of",
        related_name="retries",
    )
    task = models.CharField(max_length=32, default=TASK_CABBAGE, db_default=TASK_CABBAGE)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_default=Status.PENDING)
    input_ref = models.CharField(max_length=255, help_text="이미지 경로 (v1.1: Event 에서 이동)")
    request_id = models.UUIDField(default=uuid.uuid4, db_default=UUID4())
    durations_ms = models.JSONField(default=dict, db_default={}, blank=True, help_text="{ai_http, total}")
    error_message = models.TextField(null=True, blank=True, help_text="FAILED 사유 (코드 먼저)")
    created_at = models.DateTimeField(auto_now_add=True, db_default=Now(), help_text="실패율 교대 기준")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["PENDING", "SUCCESS", "FAILED"]), name="ck_job_status"
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="ix_job_status_created"),
            models.Index(fields=["device", "created_at"], name="ix_job_device_created"),
        ]

    def __str__(self):
        return f"{self.id} {self.status}"


class InferenceEvent(models.Model):
    """검사 결과 1건당 1줄. Job 과 1:1, Data Mart 원본."""

    class SourceMode(models.TextChoices):
        CONVEYOR_SIM = "conveyor_sim", "컨베이어 카메라"

    class ActionType(models.TextChoices):
        REMOVED = "REMOVED", "제거"
        REINSERTED = "REINSERTED", "재투입"

    event_id = models.CharField(max_length=180, unique=True, help_text="멱등성 키 (재저장 차단)")
    job = models.OneToOneField(InspectionJob, on_delete=models.DO_NOTHING, related_name="event")
    ai_model = models.ForeignKey(
        AIModel, on_delete=models.DB_SET_NULL, null=True, blank=True, related_name="events"
    )
    decision_rule = models.ForeignKey(DecisionRule, on_delete=models.DO_NOTHING, related_name="events")

    task = models.CharField(max_length=32, default=TASK_CABBAGE, db_default=TASK_CABBAGE)
    source_mode = models.CharField(
        max_length=30,
        choices=SourceMode.choices,
        default=SourceMode.CONVEYOR_SIM,
        db_default=SourceMode.CONVEYOR_SIM,
    )
    predicted_label = models.CharField(max_length=64, default="normal", db_default="normal", help_text="최고 신뢰도 클래스명")
    expected_label = models.CharField(max_length=64, null=True, blank=True, help_text="운영 사진은 NULL")
    confidence = models.FloatField(null=True, blank=True, help_text="대표 신뢰도, 검출 없으면 NULL")

    # AI 판정(KPI-01~06 기준)과 사람 확정 판정(KPI-11)
    decision = models.CharField(max_length=8, choices=Decision.choices)
    final_decision = models.CharField(max_length=8, choices=Decision.choices, null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.DB_SET_NULL,
        null=True,
        blank=True,
        db_column="reviewed_by",
        related_name="reviewed_events",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_reason = models.TextField(null=True, blank=True)

    # NG 조치(KPI-12)
    action_type = models.CharField(max_length=16, choices=ActionType.choices, null=True, blank=True)
    action_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.DB_SET_NULL,
        null=True,
        blank=True,
        db_column="action_by",
        related_name="action_events",
    )
    action_at = models.DateTimeField(null=True, blank=True)

    reasons = models.JSONField(default=list, db_default=[], blank=True, help_text='["NG_BOX:1:0.87", ...]')
    details = models.JSONField(default=dict, db_default={}, blank=True, help_text="inference_ms, 해상도, 밝기, 흐림")
    captured_at = models.DateTimeField(default=timezone.now, db_default=Now(), help_text="촬영 시각 · 결과 교대 기준")
    recorded_at = models.DateTimeField(auto_now_add=True, db_default=Now())

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(decision__in=["OK", "NG", "UNKNOWN"]), name="ck_event_decision"
            ),
            models.CheckConstraint(
                condition=Q(final_decision__isnull=True)
                | Q(final_decision__in=["OK", "NG", "UNKNOWN"]),
                name="ck_event_final_decision",
            ),
            models.CheckConstraint(
                condition=Q(action_type__isnull=True) | Q(action_type__in=["REMOVED", "REINSERTED"]),
                name="ck_event_action_type",
            ),
            models.CheckConstraint(
                condition=Q(confidence__isnull=True) | (Q(confidence__gte=0) & Q(confidence__lte=1)),
                name="ck_event_confidence",
            ),
            models.CheckConstraint(
                condition=Q(source_mode__in=["conveyor_sim"]), name="ck_event_source_mode"
            ),
        ]
        indexes = [
            models.Index(fields=["captured_at"], name="ix_event_captured"),
            models.Index(fields=["ai_model", "captured_at"], name="ix_event_model_captured"),
            models.Index(fields=["decision", "final_decision"], name="ix_event_decisions"),
        ]

    def __str__(self):
        return f"{self.event_id} {self.decision}"


class DetectionResult(models.Model):
    """저장 기준(conf ≥ 0.25) 검출 객체 1개당 1줄. 좌표는 0~1 정규화."""

    inference_event = models.ForeignKey(
        InferenceEvent, on_delete=models.DB_CASCADE, related_name="detections"
    )
    detection_class = models.ForeignKey(
        DetectionClass, on_delete=models.DO_NOTHING, db_column="class_id", related_name="detections"
    )
    confidence = models.FloatField()
    bbox_x1 = models.FloatField()
    bbox_y1 = models.FloatField()
    bbox_x2 = models.FloatField()
    bbox_y2 = models.FloatField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(confidence__gte=0.25) & Q(confidence__lte=1),
                name="ck_detection_confidence",
            ),
            models.CheckConstraint(
                condition=Q(bbox_x1__gte=0)
                & Q(bbox_x2__gte=F("bbox_x1"))
                & Q(bbox_x2__lte=1)
                & Q(bbox_y1__gte=0)
                & Q(bbox_y2__gte=F("bbox_y1"))
                & Q(bbox_y2__lte=1),
                name="ck_detection_bbox",
            ),
        ]
        indexes = [
            models.Index(fields=["detection_class", "confidence"], name="ix_detection_class_conf"),
        ]

    def __str__(self):
        return f"{self.inference_event_id} #{self.detection_class_id} {self.confidence:.2f}"


# ───────────────────────── 운영 메모 · 집계 이력 ─────────────────────────


class HandoverNote(models.Model):
    """날짜 + 교대 + 라인 1건. 확인(confirmed) 후에는 수정 불가 (뷰에서 막는다)."""

    date = models.DateField(help_text="교대 날짜 (KST)")
    shift = models.CharField(max_length=16, choices=Shift.choices)
    device = models.ForeignKey(Device, on_delete=models.DO_NOTHING, related_name="handover_notes")
    note = models.TextField()
    written_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.DO_NOTHING,
        db_column="written_by",
        related_name="written_notes",
        help_text="v1.1: PROTECT(DB NO ACTION) · NOT NULL (사용자는 삭제 대신 is_active=False)",
    )
    written_at = models.DateTimeField(auto_now_add=True, db_default=Now())
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.DB_SET_NULL,
        null=True,
        blank=True,
        db_column="confirmed_by",
        related_name="confirmed_notes",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["date", "shift", "device"], name="uq_handover_date_shift_device"
            ),
            models.CheckConstraint(
                condition=Q(shift__in=["DAY", "NIGHT", "OFF_SHIFT"]), name="ck_handover_shift"
            ),
        ]

    def __str__(self):
        return f"{self.date} {self.shift} {self.device_id}"


class MartSnapshot(models.Model):
    """D-01 집계 실행 1회당 1줄. FK 없음 (마트 파일은 output_dir 에 저장)."""

    generated_at = models.DateTimeField(auto_now_add=True, db_default=Now())
    source_count = models.IntegerField(default=0, db_default=0, help_text="집계한 Event 수 = SUM(mart_shift.total_count)")
    output_dir = models.CharField(max_length=255, help_text="Parquet / JSON 출력 폴더")
    summary = models.JSONField(default=dict, db_default={}, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(source_count__gte=0), name="ck_snapshot_source_count"),
        ]

    def __str__(self):
        return f"{self.generated_at:%Y-%m-%d %H:%M} ({self.source_count})"
