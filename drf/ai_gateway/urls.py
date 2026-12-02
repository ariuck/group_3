from django.urls import path, include
from . import views

urlpatterns = [
    path("", views.index, name="ai_gateway_index"),
]