"""University identity-provider boundary for UC-01."""

from abc import ABC, abstractmethod

from django.contrib.auth.hashers import make_password
from django.db.models import Q

from smartlib.models import User

INVALID_CREDENTIALS_MESSAGE = "Invalid username or password."


class InvalidCredentialsError(Exception):
    """Raised when the identity provider rejects the credentials (UC-01 E1)."""


class IAuthAdapter(ABC):
    """Credential verification contract for UC-01."""

    @abstractmethod
    def authenticate(self, identifier: str, password: str) -> User:
        """Authenticate an identity through the configured IdP for UC-01.

        Raises InvalidCredentialsError when the identity is unknown or the
        password is wrong.
        """
        ...


class UniversityIdPAdapter(IAuthAdapter):
    """University IdP integration for UC-01.

    The real university IdP is outside the project scope (PA04 Section 2.1), so
    this adapter verifies credentials against the local USER table. Swapping in
    a real IdP later only means replacing this class (DG-04).
    """

    # Optional code columns on User; only the ones that exist are searched.
    _CODE_FIELDS = ("student_code", "staff_code", "code")

    def authenticate(self, identifier: str, password: str) -> User:
        """Verify credentials and map the university identity for UC-01."""
        user = self._find_user(identifier)
        if user is None:
            # Hash anyway so unknown accounts take about as long as wrong passwords.
            make_password(password)
            raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)
        if not user.check_password(password):
            raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)
        return user

    def _find_user(self, identifier: str) -> User | None:
        """Look up a user by email or by student/staff code."""
        query = Q(email__iexact=identifier)
        field_names = {field.name for field in User._meta.get_fields()}
        for name in self._CODE_FIELDS:
            if name in field_names:
                query |= Q(**{f"{name}__iexact": identifier})
        return User.objects.filter(query).first()
