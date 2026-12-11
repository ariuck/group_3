"""kimchi 앱 화면 뷰 (SCR-01 ~ SCR-08). 데이터는 각 화면이 /api/v1/ 을 불러 채운다."""
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def index(request):
    return Response({"app": "kimchi", "message": "Hello, world. You're at the kimchi index."})


def root_redirect(request):
    if request.user.is_authenticated:
        return redirect("inspection")
    return redirect("login")


@ensure_csrf_cookie
def login_page(request):
    """SCR-02 /login/ — 로그인 화면.

    ?expired=1 : api.js 가 토큰 재발급에 실패해 보낸 경우. 화면 세션만 남아 있으면
    /inspection/ ↔ /login/ 을 오가므로 세션도 끝내고 로그인 화면을 보여 준다.
    """
    if request.GET.get("expired") == "1":
        logout(request)
    if request.user.is_authenticated:
        return redirect("inspection")
    return render(request, "kimchi/login.html")


@ensure_csrf_cookie
def signup_page(request):
    """SCR-01 /signup/ — 회원가입 신청 화면."""
    if request.user.is_authenticated:
        return redirect("inspection")
    return render(request, "kimchi/signup.html")


@login_required
@ensure_csrf_cookie
def inspection_page(request):
    """SCR-03 /inspection/ — 메인 검사 화면."""
    return render(request, "kimchi/inspection.html", {"active_nav": "inspection"})


@login_required
@ensure_csrf_cookie
def history_page(request, event_id=None):
    """SCR-04 /history/ 및 /inspection/<event_id>/ — 검사 이력 · 상세 화면."""
    return render(
        request,
        "kimchi/history_detail.html",
        {"active_nav": "history", "initial_event_id": event_id or ""},
    )


@login_required
@ensure_csrf_cookie
def handover_page(request):
    """SCR-05 /handover/ — 교대 인수인계 보고서 화면."""
    return render(request, "kimchi/handover.html", {"active_nav": "handover"})


@login_required
@ensure_csrf_cookie
def review_page(request):
    """SCR-08 /review/ — 판정 검토 화면 (관리자 전용, 일반 작업자는 검사 화면으로)."""
    if not request.user.is_staff:
        return redirect("inspection")
    return render(request, "kimchi/review.html", {"active_nav": "review"})


@staff_member_required
@ensure_csrf_cookie
def dashboard(request):
    """SCR-06 /dashboard/ — 관리자 전용 (비로그인 · 비관리자는 로그인 화면으로)."""
    return render(request, "kimchi/dashboard.html")
