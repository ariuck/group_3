from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("kimchi/", include("kimchi.urls")),          # kimchi 앱의 URL 연결
    path("ai-gateway/", include("ai_gateway.urls")),  # ai_gateway 앱의 URL 연결
    path("admin/", admin.site.urls),
]
