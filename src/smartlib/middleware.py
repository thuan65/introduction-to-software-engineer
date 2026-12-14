"""Authentication and role-access middleware skeleton for UC-01."""

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse


class AuthAndRBACMiddleware:
    """Request boundary for active-session and role checks in UC-01."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        """Accept Django's next-handler dependency for the presentation pipeline."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Delegate the request; role enforcement is reserved for its service contract."""
        return self.get_response(request)
