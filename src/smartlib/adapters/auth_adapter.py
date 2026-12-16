"""University identity-provider boundary for UC-01."""

from abc import ABC, abstractmethod

from django.conf import settings
from django.db.models import Q
from django.utils.crypto import constant_time_compare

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

    The real university IdP is outside the project scope and SmartLib stores
    no passwords (PA03, DG-04). This class is therefore a development stand-in:

    * the IdP "knows" the password given in settings.SMARTLIB_MOCK_IDP_PASSWORD
      (set it in .env), and
    * the identity is mapped to a SmartLib User by email, student code or staff code.

    If the setting is empty, every login is rejected. Replacing this class with
    a real IdP client later does not touch the service, views or middleware.
    """

    def authenticate(self, identifier: str, password: str) -> User:
        """Verify credentials and map the university identity for UC-01."""
        expected = getattr(settings, "SMARTLIB_MOCK_IDP_PASSWORD", "") or ""
        password_ok = bool(expected) and constant_time_compare(password, expected)
        user = self._find_user(identifier)

        if user is None or not password_ok:
            raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)
        return user

    @staticmethod
    def _find_user(identifier: str) -> User | None:
        """Map an email, student code or staff code to a User."""
        query = (
            Q(email__iexact=identifier)
            | Q(student_profile__student_code__iexact=identifier)
            | Q(librarian_profile__staff_code__iexact=identifier)
        )
        return User.objects.filter(query).first()
