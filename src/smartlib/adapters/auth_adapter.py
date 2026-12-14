"""University identity-provider boundary for UC-01."""

from abc import ABC, abstractmethod

from smartlib.models import User


class IAuthAdapter(ABC):
    """Credential verification contract for UC-01."""

    @abstractmethod
    def authenticate(self, identifier: str, password: str) -> User:
        """Authenticate an identity through the configured IdP for UC-01."""
        ...


class UniversityIdPAdapter(IAuthAdapter):
    """University IdP integration declaration for UC-01."""

    def authenticate(self, identifier: str, password: str) -> User:
        """Verify credentials and map the university identity for UC-01."""
        ...
