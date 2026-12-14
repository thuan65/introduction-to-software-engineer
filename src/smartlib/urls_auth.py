"""Authentication routes for UC-01."""

from django.urls import path

from smartlib.views.auth import LoginView, LogoutView

app_name = "auth"

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
