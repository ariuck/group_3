"""inspections API 주소 (/api/v1/ 아래). 현재는 STEP 09 관리자 대시보드 D-01 ~ D-08."""
from django.urls import path

from . import api_dashboard as d

urlpatterns = [
    path("marts/refresh/", d.MartRefreshView.as_view(), name="mart-refresh"),          # D-01
    path("marts/latest/", d.MartLatestView.as_view(), name="mart-latest"),             # D-02
    path("dashboard/summary/", d.SummaryView.as_view(), name="dashboard-summary"),     # D-03
    path("dashboard/shifts/", d.ShiftsView.as_view(), name="dashboard-shifts"),        # D-04
    path("dashboard/defect-types/", d.DefectTypesView.as_view(), name="dashboard-defect-types"),  # D-05
    path("dashboard/devices/", d.DevicesView.as_view(), name="dashboard-devices"),     # D-06
    path("dashboard/models/", d.ModelsView.as_view(), name="dashboard-models"),        # D-07
    path("dashboard/failures/", d.FailuresView.as_view(), name="dashboard-failures"),  # D-08
]
