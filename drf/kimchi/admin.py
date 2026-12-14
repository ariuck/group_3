"""SCR-07 관리 화면 (Django Admin · M-01 ~ M-07)."""

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.db import transaction

from .authentication import can_use_token, revoke_refresh_tokens

from .models import (
    AIModel,
    DecisionRule,
    DetectionClass,
    DetectionResult,
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
    MartSnapshot,
    User,
    UserLine,
)


@admin.register(User)
class KimchiUserAdmin(UserAdmin):
    list_display = ("username", "email", "approval_status", "is_staff", "is_active", "date_joined")
    list_filter = ("approval_status", "is_staff", "is_active")
    fieldsets = UserAdmin.fieldsets + (
        ("승인 상태", {"fields": ("approval_status",)}),
    )
    actions = ("approve_users", "reject_users")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and not can_use_token(obj):   # 수정 화면에서 반려 · 비활성화
            revoke_refresh_tokens([obj])

    @admin.action(description="선택한 사용자 가입 승인")
    def approve_users(self, request, queryset):
        updated = queryset.update(approval_status=User.ApprovalStatus.APPROVED, is_active=True)
        self.message_user(request, f"{updated}명의 가입을 승인했습니다.")

    @admin.action(description="선택한 사용자 가입 반려")
    def reject_users(self, request, queryset):
        user_ids = list(queryset.values_list("pk", flat=True))   # 목록 필터가 걸려 있어도 update 전에 잡아 둔다
        updated = User.objects.filter(pk__in=user_ids).update(
            approval_status=User.ApprovalStatus.REJECTED, is_active=False
        )
        revoke_refresh_tokens(user_ids)   # 반려 전에 받은 Refresh 는 다시 승인돼도 못 쓴다
        self.message_user(request, f"{updated}명의 가입을 반려했습니다.")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "name", "line_name", "is_running", "is_active", "last_seen_at")
    list_filter = ("line_name", "is_running", "is_active")
    actions = ("deactivate_devices",)

    @admin.action(description="선택한 라인·장치 사용 중지")
    def deactivate_devices(self, request, queryset):
        updated = queryset.update(is_active=False, is_running=False)
        self.message_user(request, f"{updated}대 장치를 사용 중지했습니다.")


@admin.register(UserLine)
class UserLineAdmin(admin.ModelAdmin):
    list_display = ("user", "device")
    list_filter = ("device",)


def activate_only(model, queryset):
    """선택한 1개만 활성으로 바꾸고 그 행을 돌려준다 (모델 · 판정 기준 공통).

    queryset 에는 목록 필터(예: 사용 중)가 걸려 있을 수 있다. 활성 값을 바꾼 뒤 다시 쓰면 대상이 빠져
    활성 행이 0개가 되므로, 바꾸기 전에 pk 를 잡아 두고 pk 로만 바꾼다.
    """
    pk = queryset.get().pk
    with transaction.atomic():
        model.objects.filter(is_active=True).exclude(pk=pk).update(is_active=False)
        model.objects.filter(pk=pk).update(is_active=True)
    return model.objects.get(pk=pk)


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = ("model_key", "version", "name", "is_active")
    list_filter = ("is_active",)
    actions = ("activate_model",)

    @admin.action(description="선택한 모델을 사용 버전으로 전환")
    def activate_model(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, "활성화할 모델을 1개만 선택해 주세요.", level=messages.WARNING)
            return
        active = activate_only(AIModel, queryset)
        self.message_user(request, f"활성 모델을 {active}로 전환했습니다.")


@admin.register(DecisionRule)
class DecisionRuleAdmin(admin.ModelAdmin):
    list_display = ("version", "ng_threshold", "review_threshold", "is_active", "created_by", "created_at")
    list_filter = ("is_active",)
    actions = ("activate_rule",)
    readonly_fields = ("created_by", "created_at")   # 손으로 고르지 않는다 — 저장한 관리자 · 시각이 기록된다

    def save_model(self, request, obj, form, change):
        # 판정 기준을 처음 만들 때 로그인한 관리자를 작성자로 남긴다. 수정할 때는 처음 작성자를 그대로 둔다
        # (누가 바꿨는지는 Admin 변경 이력에 따로 남는다).
        if not change and obj.created_by_id is None:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="선택한 판정 기준을 활성 규칙으로 전환")
    def activate_rule(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, "활성화할 판정 규칙을 1개만 선택해 주세요.", level=messages.WARNING)
            return
        active = activate_only(DecisionRule, queryset)
        self.message_user(request, f"활성 판정 규칙을 {active.version}로 전환했습니다.")


@admin.register(DetectionClass)
class DetectionClassAdmin(admin.ModelAdmin):
    list_display = ("class_id", "class_name", "class_label_ko", "is_defect", "is_enabled")
    list_editable = ("is_enabled",)


@admin.register(InspectionJob)
class InspectionJobAdmin(admin.ModelAdmin):
    list_display = ("id", "device", "user", "status", "retry_of", "created_at")
    list_filter = ("status", "device")


class DetectionResultInline(admin.TabularInline):
    model = DetectionResult
    extra = 0


@admin.register(InferenceEvent)
class InferenceEventAdmin(admin.ModelAdmin):
    list_display = ("event_id", "device_code", "ai_model", "decision", "final_decision", "action_type", "captured_at")
    list_filter = ("decision", "final_decision", "action_type")
    inlines = [DetectionResultInline]

    @admin.display(description="장치")
    def device_code(self, obj):
        return obj.job.device.device_id


@admin.register(HandoverNote)
class HandoverNoteAdmin(admin.ModelAdmin):
    list_display = ("date", "shift", "device", "written_by", "confirmed_by", "confirmed_at")
    list_filter = ("shift", "device")


@admin.register(MartSnapshot)
class MartSnapshotAdmin(admin.ModelAdmin):
    list_display = ("id", "generated_at", "source_count", "output_dir")
