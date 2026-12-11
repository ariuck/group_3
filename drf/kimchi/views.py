"""kimchi 앱 화면 뷰 (SCR-01 ~ SCR-08). 데이터는 각 화면이 /api/v1/ 을 불러 채운다.

인증은 JWT (5회차 설계 기준): 화면 HTML 은 데이터가 없는 틀만 내려주고,
static/kimchi/js/api.js 가 localStorage 의 토큰으로 GET /api/v1/auth/me/ 를 불러
- 토큰 없음 · 만료 → /login/ 이동
- 관리자 화면(data-auth="staff")인데 is_staff=False → /inspection/ 이동
- 사용자 이름 · 관리자 메뉴 표시
를 처리한다. 실제 데이터 권한은 각 API 가 JWT 로 다시 검사한다 (화면 제어 ≠ 서버 권한).
/admin/ 은 Django 기본 관리자 사이트라 세션 로그인을 따로 쓴다.
"""
from django.shortcuts import redirect, render
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def index(request):
    return Response({"app": "kimchi", "message": "Hello, world. You're at the kimchi index."})


def root_redirect(request):
    """/ → 검사 화면. 로그인이 안 돼 있으면 api.js 가 /login/ 으로 보낸다."""
    return redirect("inspection")


def login_page(request):
    """SCR-02 /login/ — 로그인 화면 (이미 유효한 토큰이 있으면 auth.js 가 검사 화면으로 보낸다)."""
    return render(request, "kimchi/login.html")


def signup_page(request):
    """SCR-01 /signup/ — 회원가입 신청 화면."""
    return render(request, "kimchi/signup.html")


def inspection_page(request):
    """SCR-03 /inspection/ — 메인 검사 화면 (로그인 사용자)."""
    return render(request, "kimchi/inspection.html", {"active_nav": "inspection", "auth_level": "user"})


def history_page(request, event_id=None):
    """SCR-04 /history/ 및 /inspection/<event_id>/ — 검사 이력 · 상세 화면 (로그인 사용자)."""
    return render(
        request,
        "kimchi/history_detail.html",
        {"active_nav": "history", "initial_event_id": event_id or "", "auth_level": "user"},
    )


def handover_page(request):
    """SCR-05 /handover/ — 교대 인수인계 보고서 화면 (로그인 사용자, 확인 버튼은 관리자만 표시)."""
    return render(request, "kimchi/handover.html", {"active_nav": "handover", "auth_level": "user"})


def review_page(request):
    """SCR-08 /review/ — 판정 검토 화면 (관리자 전용 — 작업자는 api.js 가 검사 화면으로 보낸다)."""
    return render(request, "kimchi/review.html", {"active_nav": "review", "auth_level": "staff"})


def dashboard(request):
    """SCR-06 /dashboard/ — 관리자 대시보드 (관리자 전용 — 작업자는 api.js 가 검사 화면으로 보낸다)."""
    return render(request, "kimchi/dashboard.html", {"auth_level": "staff"})
