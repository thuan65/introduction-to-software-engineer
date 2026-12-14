"""Booking lifecycle service declarations for UC-03–UC-07, UC-10, UC-12, and UC-16."""

from datetime import datetime
from typing import Iterable

from smartlib.models import Booking, Librarian, Room, Student, User


class BookingService:
    """Booking operations; BR-01–BR-05 belong in this service layer."""

    def create_booking(
        self,
        student: Student,
        room: Room,
        start_time: datetime,
        end_time: datetime,
        members: Iterable[Student],
        purpose: str,
    ) -> Booking:
        """Declare atomic booking creation, approval selection, and outbox enqueue
        for UC-03/UC-16.
        """
        ...

    def check_conflict(
        self,
        room_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> bool:
        """Declare booking and maintenance conflict checks for UC-04 under BR-05 and BR-06."""
        ...

    def validate_quota(
        self,
        student_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> bool:
        """Declare participant quota validation for UC-03/UC-10 under BR-01 and BR-02."""
        ...

    def cancel_booking(
        self,
        booking_id: int,
        student: Student,
        reason: str | None = None,
    ) -> None:
        """Declare student cancellation and notification for UC-06."""
        ...

    def review_booking(
        self,
        booking_id: int,
        librarian: Librarian,
        approve: bool,
        reason: str | None = None,
    ) -> None:
        """Declare librarian review and notification for UC-07."""
        ...

    def reschedule_booking(
        self,
        booking_id: int,
        student: Student,
        start_time: datetime,
        end_time: datetime,
    ) -> Booking:
        """Declare rescheduling with revalidation under UC-10 and BR-01–BR-05."""
        ...

    def get_student_bookings(self, student_id: int) -> list[Booking]:
        """Declare the student's booking query for UC-05."""
        ...

    def get_pending_bookings(self) -> list[Booking]:
        """Declare the librarian pending queue query for UC-07."""
        ...

    def set_auto_approval(self, enabled: bool, librarian: Librarian) -> None:
        """Declare approval-mode configuration for UC-11 and UC-12."""
        ...

    def get_booking_for_representative(self, booking_id: int, user: User) -> Booking:
        """Declare booking ownership lookup for UC-06 and UC-10."""
        ...
