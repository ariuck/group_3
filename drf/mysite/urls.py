from django.contrib import admin
from django.urls import include, path

from inspections import views as inspection_views

urlpatterns = [
    path("kimchi/", include("kimchi.urls")),          # kimchi 앱의 URL 연결
    path("ai_gateway/", include("ai_gateway.urls")),  # ai_gateway 앱의 URL 연결
    path("admin/", admin.site.urls),
    path("api/v1/", include("inspections.urls")),                 # 김치워리어 REST API
    path("dashboard/", inspection_views.dashboard, name="dashboard"),  # SCR-06 관리자 대시보드
]