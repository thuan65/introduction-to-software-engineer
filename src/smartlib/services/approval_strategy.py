"""Booking approval strategy declarations for UC-03, UC-11, and UC-12."""

from abc import ABC, abstractmethod

from smartlib.models import Booking, Setting


class IApprovalStrategy(ABC):
    """Strategy contract for resolving a new booking's initial status."""

    @abstractmethod
    def initial_status(self, booking: Booking) -> str:
        """Declare initial status selection for UC-03 and BR-05."""
        ...


class ManualApprovalStrategy(IApprovalStrategy):
    """Manual librarian-review strategy for UC-03 and UC-07."""

    def initial_status(self, booking: Booking) -> str:
        """Declare pending status selection for UC-03."""
        return Booking.Status.PENDING


class FCFSApprovalStrategy(IApprovalStrategy):
    """First-come-first-served approval strategy for UC-11 and UC-12."""

    def initial_status(self, booking: Booking) -> str:
        """Declare initial approval selection subject to BR-05 for UC-12."""
        return Booking.Status.APPROVED


def resolve_approval_strategy() -> IApprovalStrategy:
    """Resolve the configured approval strategy; manual mode is the default."""

    setting = Setting.objects.filter(setting_name="auto_approval_enabled").first()
    enabled = setting is not None and setting.setting_value.lower() == "true"
    return FCFSApprovalStrategy() if enabled else ManualApprovalStrategy()
