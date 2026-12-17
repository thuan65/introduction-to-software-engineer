"""Notification outbox and email boundary for UC-03, UC-06, UC-07, UC-09, and UC-13."""

from abc import ABC, abstractmethod

from django.conf import settings
from django.core.mail import send_mail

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
    """Email outbox adapter implementation for UC-03, UC-06, UC-07, UC-09, and UC-13."""

    def enqueue(
        self,
        recipient_email: str,
        notification_type: str,
        message: str,
        booking: Booking | None = None,
    ) -> Notification:
        """Persist a NOT_SENT email outbox record inside the active transaction."""
        return Notification.objects.create(
            booking=booking,
            recipient_email=recipient_email,
            type=notification_type,
            message=message,
            status=Notification.Status.NOT_SENT,
        )

    def send(self, notification: Notification) -> None:
        """Deliver one notification email via Django's configured email backend."""
        from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@smartlib.edu")
        subject = f"[SmartLib] Booking Notification: {notification.get_type_display()}"
        send_mail(
            subject=subject,
            message=notification.message,
            from_email=from_email,
            recipient_list=[notification.recipient_email],
            fail_silently=False,
        )


class EmailOutboxWorker:
    """Background outbox worker for UC-13 and maintenance notifications under BR-06."""

    def __init__(self, sender: EmailNotificationSender | None = None) -> None:
        """Initialize the worker with an email sender implementation."""
        self.sender = sender or EmailNotificationSender()

    def run_once(self) -> int:
        """Poll pending outbox records, dispatch them, and mark them as SENT."""
        pending_notifications = Notification.objects.filter(
            status=Notification.Status.NOT_SENT
        ).order_by("created_at")

        sent_count = 0
        for notification in pending_notifications:
            self.sender.send(notification)
            notification.status = Notification.Status.SENT
            notification.save(update_fields=["status"])
            sent_count += 1
        return sent_count
