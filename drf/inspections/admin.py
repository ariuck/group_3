from django.contrib import admin

from . import models

admin.site.register(models.Device)
admin.site.register(models.UserLine)
admin.site.register(models.AIModel)
admin.site.register(models.DecisionRule)
admin.site.register(models.DetectionClass)
admin.site.register(models.HandoverNote)
admin.site.register(models.MartSnapshot)


class DetectionInline(admin.TabularInline):
    model = models.DetectionResult
    extra = 0


@admin.register(models.InspectionJob)
class InspectionJobAdmin(admin.ModelAdmin):
    list_display = ("id", "device", "status", "created_at")
    list_filter = ("status", "device")


@admin.register(models.InferenceEvent)
class InferenceEventAdmin(admin.ModelAdmin):
    list_display = ("event_id", "decision", "final_decision", "confidence", "captured_at")
    list_filter = ("decision", "final_decision", "ai_model")
    inlines = [DetectionInline]
