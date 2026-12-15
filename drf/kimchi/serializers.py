from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import (
    DetectionResult,
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
    MartSnapshot,
    User,
)


class SignupSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    password2 = serializers.CharField(write_only=True)

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("이미 사용 중인 아이디입니다.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password2"]:
            raise serializers.ValidationError({"password2": "비밀번호가 일치하지 않습니다."})
        try:
            validate_password(attrs["password"], user=User(username=attrs.get("username", "")))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            password=validated_data["password"],
            is_active=False,
            approval_status=User.ApprovalStatus.PENDING,
        )


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class UserMeSerializer(serializers.ModelSerializer):
    assigned_lines = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "username", "is_staff", "approval_status", "assigned_lines")

    def get_assigned_lines(self, obj):
        if obj.is_staff:
            qs = Device.objects.filter(is_active=True).order_by("id")
        else:
            qs = Device.objects.filter(assigned_users__user=obj, is_active=True).order_by("id")
        return list(qs.values("id", "device_id", "name", "line_name"))


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = (
            "id",
            "device_id",
            "name",
            "line_name",
            "device_type",
            "is_running",
            "is_active",
            "last_seen_at",
        )


class DetectionResultSerializer(serializers.ModelSerializer):
    class_id = serializers.IntegerField(source="detection_class_id")
    class_name = serializers.CharField(source="detection_class.class_name")
    class_label_ko = serializers.CharField(source="detection_class.class_label_ko")
    display_status = serializers.SerializerMethodField()
    bbox = serializers.SerializerMethodField()

    class Meta:
        model = DetectionResult
        fields = ("class_id", "class_name", "class_label_ko", "confidence", "display_status", "bbox")

    def get_display_status(self, obj):
        cls = obj.detection_class
        if not cls.is_enabled:
            return "REVIEW"
        rule = obj.inference_event.decision_rule
        if cls.is_defect and obj.confidence >= rule.ng_threshold:
            return "NG"
        if cls.is_defect and obj.confidence >= rule.review_threshold:
            return "REVIEW"
        return "INFO"

    def get_bbox(self, obj):
        return [obj.bbox_x1, obj.bbox_y1, obj.bbox_x2, obj.bbox_y2]


class InferenceEventSerializer(serializers.ModelSerializer):
    job_id = serializers.UUIDField(source="job.id")
    device_id = serializers.CharField(source="job.device.device_id")
    line_name = serializers.CharField(source="job.device.line_name")
    input_ref = serializers.CharField(source="job.input_ref")
    ai_model = serializers.SerializerMethodField()
    decision_rule_version = serializers.CharField(source="decision_rule.version")
    effective_decision = serializers.SerializerMethodField()
    reviewed_by = serializers.SerializerMethodField()
    action_by = serializers.SerializerMethodField()
    detections = DetectionResultSerializer(many=True, read_only=True)

    class Meta:
        model = InferenceEvent
        fields = (
            "id",
            "event_id",
            "job_id",
            "device_id",
            "line_name",
            "input_ref",
            "ai_model",
            "decision_rule_version",
            "predicted_label",
            "confidence",
            "decision",
            "final_decision",
            "effective_decision",
            "reviewed_by",
            "reviewed_at",
            "review_reason",
            "action_type",
            "action_by",
            "action_at",
            "reasons",
            "details",
            "captured_at",
            "recorded_at",
            "detections",
        )

    def get_ai_model(self, obj):
        return str(obj.ai_model) if obj.ai_model else None

    def get_effective_decision(self, obj):
        return obj.final_decision or obj.decision

    def get_reviewed_by(self, obj):
        return obj.reviewed_by.username if obj.reviewed_by else None

    def get_action_by(self, obj):
        return obj.action_by.username if obj.action_by else None


class InspectionJobSerializer(serializers.ModelSerializer):
    device_id = serializers.CharField(source="device.device_id")
    line_name = serializers.CharField(source="device.line_name")
    user = serializers.SerializerMethodField()
    event_id = serializers.SerializerMethodField()

    class Meta:
        model = InspectionJob
        fields = (
            "id",
            "device_id",
            "line_name",
            "user",
            "task",
            "status",
            "input_ref",
            "request_id",
            "durations_ms",
            "error_message",
            "retry_of",
            "event_id",
            "created_at",
        )

    def get_user(self, obj):
        return obj.user.username if obj.user else None

    def get_event_id(self, obj):
        return obj.event.event_id if hasattr(obj, "event") else None


class RawDetectionInputSerializer(serializers.Serializer):
    class_id = serializers.IntegerField(min_value=0, max_value=6)
    confidence = serializers.FloatField(min_value=0.0, max_value=1.0)
    bbox = serializers.ListField(
        child=serializers.FloatField(min_value=0.0, max_value=1.0),
        min_length=4,
        max_length=4,
    )


class InspectionCreateSerializer(serializers.Serializer):
    device_id = serializers.CharField(max_length=64)
    input_ref = serializers.CharField(max_length=255)
    detections = RawDetectionInputSerializer(many=True, required=False, default=list)
    details = serializers.DictField(required=False, default=dict)
    ai_http_ms = serializers.FloatField(required=False, min_value=0)
    simulate_error = serializers.CharField(required=False, allow_blank=True, default="")


class NGActionSerializer(serializers.Serializer):
    action_type = serializers.ChoiceField(choices=InferenceEvent.ActionType.choices)


class EventReviewSerializer(serializers.Serializer):
    final_decision = serializers.ChoiceField(
        choices=[
            (InferenceEvent.Decision.OK, "정상"),
            (InferenceEvent.Decision.NG, "불량"),
        ]
    )
    review_reason = serializers.CharField(required=True, allow_blank=False, trim_whitespace=True)


class HandoverNoteWriteSerializer(serializers.Serializer):
    date = serializers.DateField()
    shift = serializers.ChoiceField(choices=HandoverNote.Shift.choices)
    line = serializers.CharField(max_length=64)
    note = serializers.CharField(required=True, allow_blank=False, trim_whitespace=True)


class HandoverNoteSerializer(serializers.ModelSerializer):
    line = serializers.CharField(source="device.line_name")
    device_id = serializers.CharField(source="device.device_id")
    written_by = serializers.SerializerMethodField()
    confirmed_by = serializers.SerializerMethodField()

    class Meta:
        model = HandoverNote
        fields = (
            "id",
            "date",
            "shift",
            "line",
            "device_id",
            "note",
            "written_by",
            "written_at",
            "confirmed_by",
            "confirmed_at",
        )

    def get_written_by(self, obj):
        return obj.written_by.username if obj.written_by else None

    def get_confirmed_by(self, obj):
        return obj.confirmed_by.username if obj.confirmed_by else None


class MartSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = MartSnapshot
        fields = ("id", "generated_at", "source_count", "output_dir", "summary")
