from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from .models import Device, UserLine


class IsAdminStaff(BasePermission):
    """관리자(is_staff=True) 전용 권한."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


def accessible_device_ids(user):
    """사용자가 조회/제어 가능한 Device PK 집합 (관리자는 전체, 작업자는 UserLine 담당 라인)."""
    if user.is_staff:
        return set(Device.objects.values_list("id", flat=True))
    return set(UserLine.objects.filter(user=user).values_list("device_id", flat=True))


def has_device_access(user, device_id):
    if user.is_staff:
        return True
    return UserLine.objects.filter(user=user, device_id=device_id).exists()


def error_response(code, message, status_code):
    return Response({"code": code, "message": message}, status=status_code)
