from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import api_dashboard, api_views

urlpatterns = [
    # 03. 인증 (A-01 · A-02 · A-03 · A-05 · A-06)
    path("auth/signup/", api_views.SignupView.as_view(), name="api-auth-signup"),
    path("auth/login/", api_views.LoginView.as_view(), name="api-auth-login"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="api-auth-token-refresh"),   # A-03 Access 재발급 (Simple JWT)
    path("auth/me/", api_views.MeView.as_view(), name="api-auth-me"),
    path("auth/logout/", api_views.LogoutView.as_view(), name="api-auth-logout"),

    # 04. 라인 · 검사 (L-01~03 · I-01~03 · I-05~07)
    path("lines/", api_views.LineListView.as_view(), name="api-line-list"),
    path("lines/<int:pk>/start/", api_views.LineStartView.as_view(), name="api-line-start"),
    path("lines/<int:pk>/stop/", api_views.LineStopView.as_view(), name="api-line-stop"),
    path("inspections/", api_views.InspectionCreateView.as_view(), name="api-inspection-create"),
    path("events/", api_views.EventListView.as_view(), name="api-event-list"),
    path("events/<int:pk>/action/", api_views.EventActionView.as_view(), name="api-event-action"),
    path("events/<int:pk>/review/", api_views.EventReviewView.as_view(), name="api-event-review"),
    path("events/<str:event_id>/", api_views.EventDetailView.as_view(), name="api-event-detail"),
    path("events/<str:event_id>/image/", api_views.EventImageView.as_view(), name="api-event-image"),   # I-07 검사 사진
    path("jobs/<uuid:job_id>/", api_views.JobDetailView.as_view(), name="api-job-detail"),

    # 04-2. 판정 검토 · 재시도 (R-01 ~ R-03)
    path("review/", api_views.ReviewListView.as_view(), name="api-review-list"),
    path("jobs/<uuid:job_id>/retry/", api_views.JobRetryView.as_view(), name="api-job-retry"),

    # 05. 교대 인수인계 (H-01 ~ H-03)
    path("handover/", api_views.HandoverView.as_view(), name="api-handover"),
    path("handover/<int:pk>/confirm/", api_views.HandoverConfirmView.as_view(), name="api-handover-confirm"),

    # 06. Data Mart · 대시보드 (D-01 ~ D-08)
    path("marts/refresh/", api_dashboard.MartRefreshView.as_view(), name="api-mart-refresh"),
    path("marts/latest/", api_dashboard.MartLatestView.as_view(), name="api-mart-latest"),
    path("dashboard/summary/", api_dashboard.SummaryView.as_view(), name="api-dashboard-summary"),
    path("dashboard/shifts/", api_dashboard.ShiftsView.as_view(), name="api-dashboard-shifts"),
    path("dashboard/defect-types/", api_dashboard.DefectTypesView.as_view(), name="api-dashboard-defect-types"),
    path("dashboard/devices/", api_dashboard.DevicesView.as_view(), name="api-dashboard-devices"),
    path("dashboard/models/", api_dashboard.ModelsView.as_view(), name="api-dashboard-models"),
    path("dashboard/failures/", api_dashboard.FailuresView.as_view(), name="api-dashboard-failures"),
]
