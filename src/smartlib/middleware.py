"""Authentication and role-access middleware for UC-01.

Place it after SessionMiddleware in MIDDLEWARE. It sets `request.smartlib_user`
(a smartlib.models.User or None) for every non-static request.
"""

from collections.abc import Callable

from django.conf import settings
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from smartlib.adapters.auth_adapter import UniversityIdPAdapter
from smartlib.models import User
from smartlib.services.auth_service import AuthService


class AuthAndRBACMiddleware:
    """Request boundary for active-session and role checks in UC-01."""

    # Reachable without a session. Django admin has its own login.
    DEFAULT_PUBLIC_PREFIXES = ("/auth/", "/admin/")
    # Librarian-only areas (SCR-05, SCR-06). Match these to the project's URLs.
    DEFAULT_LIBRARIAN_PREFIXES = ("/librarian/",)

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        """Accept Django's next-handler dependency for the presentation pipeline."""
        self.get_response = get_response
        self.auth_service = AuthService(UniversityIdPAdapter())
        self.static_prefix = settings.STATIC_URL or ""
        self.public_prefixes = tuple(
            getattr(settings, "SMARTLIB_PUBLIC_PREFIXES", self.DEFAULT_PUBLIC_PREFIXES)
        )
        self.librarian_prefixes = tuple(
            getattr(settings, "SMARTLIB_LIBRARIAN_PREFIXES", self.DEFAULT_LIBRARIAN_PREFIXES)
        )

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Redirect anonymous users to login and block students from librarian areas."""
        path = request.path

        if self.static_prefix and path.startswith(self.static_prefix):
            return self.get_response(request)

        user = self.auth_service.get_session_user(request.session)
        request.smartlib_user = user

        if path.startswith(self.public_prefixes):
            return self.get_response(request)

        if user is None:
            return self._redirect_to_login(request)

        if path.startswith(self.librarian_prefixes) and not self.auth_service.authorize(
            user, User.Role.LIBRARIAN
        ):
            return render(request, "auth/access_denied.html", status=403)

        return self.get_response(request)

    @staticmethod
    def _redirect_to_login(request: HttpRequest) -> HttpResponse:
        """Send an unauthenticated user to the login page, remembering the target."""
        query = urlencode({REDIRECT_FIELD_NAME: request.get_full_path()})
        return redirect(f"{reverse('auth:login')}?{query}")
