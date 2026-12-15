from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from kimchi import views as kimchi_views
from kimchi.metrics import metrics_view
from kimchi.pipeline_metrics import pipeline_metrics

urlpatterns = [
    path("metrics", metrics_view, name="metrics"),
    path("pipeline-metrics", pipeline_metrics, name="pipeline-metrics"),
    path("", kimchi_views.root_redirect, name="home"),
    path("login/", kimchi_views.login_page, name="login"),                         # SCR-02 로그인
    path("signup/", kimchi_views.signup_page, name="signup"),                      # SCR-01 회원가입
    path("inspection/", kimchi_views.inspection_page, name="inspection"),          # SCR-03 메인 검사
    path("inspection/<str:event_id>/", kimchi_views.history_page, name="inspection-detail"),  # SCR-04 상세
    path("history/", kimchi_views.history_page, name="history"),                   # SCR-04 검사 이력
    path("handover/", kimchi_views.handover_page, name="handover"),                # SCR-05 인수인계
    path("review/", kimchi_views.review_page, name="review"),                      # SCR-08 판정 검토
    path("dashboard/", kimchi_views.dashboard, name="dashboard"),                  # SCR-06 관리자 대시보드

    # 피그마 07 관리 기능(M-01 ~ M-07)의 주소 /admin/accounts/… · /admin/inspections/… 를
    # 실제 Admin 주소 /admin/kimchi/… 로 보낸다 (모델 11개가 kimchi 앱 하나에 있음, ?필터 유지)
    re_path(r"^admin/(?:accounts|inspections)/(?P<rest>.*)$",
            RedirectView.as_view(url="/admin/kimchi/%(rest)s", query_string=True)),
    path("admin/", admin.site.urls),                  # SCR-07 관리 화면 (팀 결정 ③ Django Admin)
    path("api/v1/", include("kimchi.api_urls")),      # 김치워리어 REST API v1.1 (A · L · I · R · H · D)
]
