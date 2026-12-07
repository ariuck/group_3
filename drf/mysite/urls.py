from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from kimchi import views as kimchi_views

urlpatterns = [
    # 피그마 07 관리 기능(M-01 ~ M-07)의 주소 /admin/accounts/… · /admin/inspections/… 를
    # 실제 Admin 주소 /admin/kimchi/… 로 보낸다 (모델 11개가 kimchi 앱 하나에 있음, ?필터 유지)
    re_path(r"^admin/(?:accounts|inspections)/(?P<rest>.*)$",
            RedirectView.as_view(url="/admin/kimchi/%(rest)s", query_string=True)),
    path("admin/", admin.site.urls),                  # SCR-07 관리 화면 (팀 결정 ③ Django Admin)
    path("api/v1/", include("kimchi.api_urls")),      # 김치워리어 REST API v1.1 (A · L · I · R · H · D)
    path("kimchi/", include("kimchi.urls")),          # kimchi 앱 인덱스
    path("ai-gateway/", include("ai_gateway.urls")),  # ai_gateway 앱 연동
    path("dashboard/", kimchi_views.dashboard, name="dashboard"),  # SCR-06 관리자 대시보드
]
