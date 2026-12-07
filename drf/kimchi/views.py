"""kimchi 앱 화면 뷰. 데이터는 각 화면이 /api/v1/ 을 불러 채운다."""
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def index(request):
    return Response({"app": "kimchi", "message": "Hello, world. You're at the kimchi index."})


@staff_member_required
@ensure_csrf_cookie
def dashboard(request):
    """SCR-06 /dashboard/ — 관리자 전용 (비로그인 · 비관리자는 로그인 화면으로)."""
    return render(request, "kimchi/dashboard.html")
