"""Authentication and authorization service for UC-01."""

from smartlib.adapters.auth_adapter import (
    INVALID_CREDENTIALS_MESSAGE,
    IAuthAdapter,
    InvalidCredentialsError,
)
from smartlib.models import User


class AuthService:
    """Authentication facade that delegates external identity verification to an adapter."""

    def __init__(self, adapter: IAuthAdapter) -> None:
        """Store the authentication adapter dependency for UC-01."""
        self._adapter = adapter

    def authenticate(self, identifier: str, password: str) -> User:
        """Verify credentials through IAuthAdapter and return an active user.

        Raises InvalidCredentialsError for blank input, wrong credentials or
        a deactivated account. The message is the same in every case so the
        response does not reveal which accounts exist.
        """
        identifier = (identifier or "").strip()
        if not identifier or not password:
            raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)

        user = self._adapter.authenticate(identifier, password)
        if not user.is_active:
            raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)
        return user

    def authorize(self, user: User, required_role: User.Role) -> bool:
        """Return True when the user is active, signed in and has the required role."""
        return bool(
            user is not None
            and getattr(user, "is_authenticated", False)
            and user.is_active
            and user.role == required_role
        )
