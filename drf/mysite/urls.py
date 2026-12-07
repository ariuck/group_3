from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("kimchi.api_urls")),
    path("kimchi/", include("kimchi.urls")),          # kimchi 앱의 URL 연결
    path("ai-gateway/", include("ai_gateway.urls")),  # ai_gateway 앱 연동
]
