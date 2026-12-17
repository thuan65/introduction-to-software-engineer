"""Authentication views for UC-01."""

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from smartlib.adapters.auth_adapter import InvalidCredentialsError, UniversityIdPAdapter
from smartlib.models import User
from smartlib.services.auth_service import AuthService


def _landing_url(user: User) -> str:
    """Default page after login: SCR-05 for librarians, SCR-02 for students."""
    if user.role == User.Role.LIBRARIAN:
        return getattr(
            settings,
            "SMARTLIB_LIBRARIAN_HOME",
            reverse("librarian:pending-bookings"),
        )
    return getattr(settings, "SMARTLIB_STUDENT_HOME", reverse("student:room-search"))


class LoginView(View):
    """Server-rendered login entry point delegated to AuthService for UC-01."""

    template_name = "auth/login.html"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.auth_service = AuthService(UniversityIdPAdapter())

    def get(self, request: HttpRequest) -> HttpResponse:
        """Show the login form, or skip it when the user is already signed in."""
        user = getattr(request, "smartlib_user", None)
        if user is not None:
            return redirect(_landing_url(user))
        return render(request, self.template_name, {"next": request.GET.get("next", "")})

    def post(self, request: HttpRequest) -> HttpResponse:
        """Authenticate through AuthService and start the session (UC-01 main flow)."""
        identifier = request.POST.get("identifier", "")
        password = request.POST.get("password", "")
        next_url = request.POST.get("next", "")

        try:
            user = self.auth_service.authenticate(identifier, password)
        except InvalidCredentialsError as error:
            # UC-01 E1: show the error and return to the form.
            context = {
                "error": str(error),
                "identifier": identifier.strip(),
                "next": next_url,
            }
            return render(request, self.template_name, context)

        self.auth_service.start_session(request.session, user)
        return redirect(self._safe_next(request, next_url) or _landing_url(user))

    @staticmethod
    def _safe_next(request: HttpRequest, next_url: str) -> str:
        """Return next_url only if it points back to this site."""
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return next_url
        return ""


class LogoutView(View):
    """Server-rendered logout entry point for UC-01."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """End the session and return to the login page."""
        AuthService.end_session(request.session)
        return redirect("auth:login")
