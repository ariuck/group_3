from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    AIModel,
    DetectionClass,
    DetectionResult,
    Device,
    InferenceEvent,
    InspectionJob,
    MartSnapshot,
    User,
)

admin.site.register(User, UserAdmin)


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "name", "line_name", "device_type", "last_seen_at")


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = ("model_key", "version", "name")


@admin.register(DetectionClass)
class DetectionClassAdmin(admin.ModelAdmin):
    list_display = ("class_id", "class_label_ko", "is_defect", "is_enabled")


@admin.register(InspectionJob)
class InspectionJobAdmin(admin.ModelAdmin):
    list_display = ("id", "device", "status", "created_at")
    list_filter = ("status",)


class DetectionResultInline(admin.TabularInline):
    model = DetectionResult
    extra = 0


@admin.register(InferenceEvent)
class InferenceEventAdmin(admin.ModelAdmin):
    list_display = ("event_id", "device", "ai_model", "decision", "captured_at")
    list_filter = ("decision", "source_mode")
    inlines = [DetectionResultInline]


@admin.register(MartSnapshot)
class MartSnapshotAdmin(admin.ModelAdmin):
    list_display = ("id", "generated_at", "source_count", "output_dir")
