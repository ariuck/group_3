from django.contrib import admin
from django.urls import include, path

from inspections import views as inspection_views

urlpatterns = [
    path("kimchi/", include("kimchi.urls")),          # kimchi 앱의 URL 연결
    path("ai-gateway/", include("ai_gateway.urls")),  # ai_gateway 앱 연동
    path("admin/", admin.site.urls),                  # SCR-07 관리 화면 (팀 결정 ③ Django Admin)
    path("api/v1/", include("inspections.urls")),     # 김치워리어 REST API (D-01 ~ D-08)
    path("dashboard/", inspection_views.dashboard, name="dashboard"),  # SCR-06 관리자 대시보드
]
