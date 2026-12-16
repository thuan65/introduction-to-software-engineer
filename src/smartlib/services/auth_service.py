"""Authentication and authorization service for UC-01."""

from collections.abc import MutableMapping

from smartlib.adapters.auth_adapter import (
    INVALID_CREDENTIALS_MESSAGE,
    IAuthAdapter,
    InvalidCredentialsError,
)
from smartlib.models import User

SESSION_USER_KEY = "smartlib_user_id"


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

    def authorize(self, user: User | None, required_role: User.Role) -> bool:
        """Return True when the user is active and has the required role."""
        return bool(user is not None and user.is_active and user.role == required_role)

    # --- session management (works on request.session) -----------------

    @staticmethod
    def start_session(session, user: User) -> None:
        """Begin a login session. The key is rotated to prevent session fixation."""
        session.cycle_key()
        session[SESSION_USER_KEY] = user.pk

    @staticmethod
    def end_session(session) -> None:
        """Destroy the session data and cookie contents (logout)."""
        session.flush()

    @staticmethod
    def get_session_user(session: MutableMapping) -> User | None:
        """Return the active user stored in the session, or None."""
        user_id = session.get(SESSION_USER_KEY)
        if user_id is None:
            return None
        return User.objects.filter(pk=user_id, is_active=True).first()
