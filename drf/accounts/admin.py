from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class KimchiUserAdmin(UserAdmin):
    list_display = ("username", "is_staff", "is_active", "approval_status", "date_joined")
    list_filter = ("is_staff", "is_active", "approval_status")
    fieldsets = UserAdmin.fieldsets + (("승인", {"fields": ("approval_status",)}),)
