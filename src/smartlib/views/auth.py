"""Authentication view skeletons for UC-01."""

from django.http import HttpRequest, HttpResponse
from django.views import View


class LoginView(View):
    """Server-rendered login entry point delegated to AuthService for UC-01."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Declare the login form response for UC-01."""
        ...

    def post(self, request: HttpRequest) -> HttpResponse:
        """Declare authentication submission through AuthService for UC-01."""
        ...


class LogoutView(View):
    """Server-rendered logout entry point for UC-01."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """Declare session termination for UC-01."""
        ...
