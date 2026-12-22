"""Root URL configuration using route includes only."""

from django.urls import include, path
from django.views.generic import RedirectView


urlpatterns = [
    path("", RedirectView.as_view(pattern_name="auth:login", permanent=False)),
    path("auth/", include("smartlib.urls_auth")),
    path("student/", include("smartlib.urls_student")),
    path("librarian/", include("smartlib.urls_librarian")),
    path("ai/", include("smartlib.urls_ai")),
]
