"""Authentication and authorization service declarations for UC-01."""

from smartlib.adapters.auth_adapter import IAuthAdapter
from smartlib.models import User


class AuthService:
    """Authentication facade that delegates external identity verification to an adapter."""

    def __init__(self, adapter: IAuthAdapter) -> None:
        """Declare the authentication adapter dependency for UC-01."""
        ...

    def authenticate(self, identifier: str, password: str) -> User:
        """Declare credential verification through IAuthAdapter for UC-01."""
        ...

    def authorize(self, user: User, required_role: User.Role) -> bool:
        """Declare active-account and role authorization for UC-01."""
        ...
