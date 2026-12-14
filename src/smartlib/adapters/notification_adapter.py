"""Notification outbox and email boundary for UC-03, UC-06, UC-07, UC-09, and UC-13."""

from abc import ABC, abstractmethod

from smartlib.models import Booking, Notification


class INotificationSender(ABC):
    """Outbox notification contract for booking events and BR-06."""

    @abstractmethod
    def enqueue(
        self,
        recipient_email: str,
        notification_type: str,
        message: str,
        booking: Booking | None = None,
    ) -> Notification:
        """Declare a transactional notification enqueue operation for UC-03–UC-13."""
        ...


class EmailNotificationSender(INotificationSender):
    """Email outbox adapter declaration for UC-03, UC-06, UC-07, UC-09, and UC-13."""

    def enqueue(
        self,
        recipient_email: str,
        notification_type: str,
        message: str,
        booking: Booking | None = None,
    ) -> Notification:
        """Declare persistence of an email outbox record for UC-13 and BR-06."""
        ...

    def send(self, notification: Notification) -> None:
        """Declare email delivery for UC-13 without performing external I/O here."""
        ...


class EmailOutboxWorker:
    """Background outbox worker contract for UC-13 and maintenance notifications under BR-06."""

    def run_once(self) -> int:
        """Declare one outbox polling and dispatch cycle for UC-13."""
        ...
