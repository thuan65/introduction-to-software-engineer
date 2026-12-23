"""Booking lifecycle service declarations for UC-03–UC-07, UC-10, UC-12, and UC-16."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Iterable

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from smartlib.models import (
    Booking,
    BookingMember,
    Librarian,
    MaintenancePeriod,
    Notification,
    Room,
    Setting,
    Student,
    User,
)
from smartlib.services.approval_strategy import resolve_approval_strategy


OPEN_TIME = time(8, 0)
CLOSE_TIME = time(17, 0)


class BookingValidationError(ValueError):
    """Raised when booking input or state violates a domain rule."""


class BookingConflictError(RuntimeError):
    """Raised when a booking conflicts with maintenance or active reservations."""


class QuotaExceededError(BookingValidationError):
    """Raised when a booking exceeds the daily or weekly quota."""


class PermissionDeniedError(PermissionError):
    """Raised when an actor is not allowed to perform a booking operation."""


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
        """Create a fully validated and atomically persisted booking."""
        if not student or not room or not start_time or not end_time:
            raise BookingValidationError("All required booking fields must be provided.")
        if start_time >= end_time:
            raise BookingValidationError("End time must be later than start time.")

        member_list = list(members)
        self._validate_purpose(purpose)
        self._validate_representative(student)
        self._validate_members(member_list, student, room)
        self._validate_slot(start_time, end_time)
        self._validate_room(room)
        self._validate_duration_and_quotas(member_list, start_time, end_time)

        try:
            with transaction.atomic():
                locked_room = Room.objects.select_for_update().get(pk=room.pk)
                if locked_room.status != Room.Status.ACTIVE:
                    raise BookingConflictError(
                        "The selected time slot is unavailable due to scheduled room maintenance."
                    )
                if (
                    MaintenancePeriod.objects.filter(room_id=locked_room.room_id)
                    .filter(
                        start_time__lt=end_time,
                        end_time__gt=start_time,
                    )
                    .exists()
                ):
                    raise BookingConflictError(
                        "The selected time slot is unavailable due to scheduled room maintenance."
                    )
                if self.check_conflict(locked_room.room_id, start_time, end_time):
                    raise BookingConflictError(
                        "The selected time slot conflicts with an existing reservation."
                    )

                strategy = resolve_approval_strategy()
                booking = Booking(
                    room=locked_room,
                    representative=student.user,
                    start_time=start_time,
                    end_time=end_time,
                    purpose=purpose.strip(),
                    member_count=len(member_list),
                    status=strategy.initial_status(
                        Booking(
                            room=locked_room,
                            representative=student.user,
                            start_time=start_time,
                            end_time=end_time,
                            purpose=purpose.strip(),
                            member_count=len(member_list),
                        )
                    ),
                )
                try:
                    booking.save()
                    BookingMember.objects.bulk_create(
                        [BookingMember(booking=booking, student=member) for member in member_list]
                    )
                    self._enqueue_notification(
                        booking,
                        Notification.Type.SUBMITTED,
                        "A booking request was submitted.",
                    )
                except IntegrityError as exc:
                    raise BookingConflictError(
                        "The selected time slot conflicts with an existing reservation."
                    ) from exc
                return booking
        except IntegrityError as exc:
            raise BookingConflictError(
                "The selected time slot conflicts with an existing reservation."
            ) from exc

    def check_conflict(
        self,
        room_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> bool:
        """Check maintenance and active booking conflicts for a room and interval."""

        maintenance_conflict = (
            MaintenancePeriod.objects.filter(room_id=room_id)
            .filter(
                start_time__lt=end_time,
                end_time__gt=start_time,
            )
            .exists()
        )
        booking_conflict = Booking.objects.filter(
            room_id=room_id,
            status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
            start_time__lt=end_time,
            end_time__gt=start_time,
        ).exists()
        return maintenance_conflict or booking_conflict

    def validate_quota(
        self,
        student_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> bool:
        """Validate session, daily, and weekly quotas for a student."""

        self._validate_slot(start_time, end_time)

        duration = Decimal(str((end_time - start_time).total_seconds() / 3600.0))
        if duration > Decimal("4.0"):
            raise QuotaExceededError("Maximum session duration is 4 hours.")

        daily_bookings = self._student_bookings(student_id).filter(
            start_time__date=start_time.date(),
            status__in=[
                Booking.Status.PENDING,
                Booking.Status.APPROVED,
                Booking.Status.COMPLETED,
            ],
        )
        daily_hours = sum(
            (booking.end_time - booking.start_time).total_seconds() / 3600.0
            for booking in daily_bookings
        )
        if Decimal(str(daily_hours)) + duration > Decimal("4.0"):
            raise QuotaExceededError("Daily booking limit exceeded.")

        week_start = start_time - timedelta(days=start_time.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        week_end = week_start + timedelta(days=7)
        weekly_bookings = (
            self._student_bookings(student_id)
            .filter(
                start_time__gte=week_start,
                start_time__lt=week_end,
            )
            .exclude(
                status__in=[
                    Booking.Status.REJECTED,
                    Booking.Status.CANCELLED,
                    Booking.Status.CANCELLED_BY_LIBRARY,
                ]
            )
        )
        weekly_hours = sum(
            (booking.end_time - booking.start_time).total_seconds() / 3600.0
            for booking in weekly_bookings
        )
        if Decimal(str(weekly_hours)) + duration > Decimal("8.0"):
            raise QuotaExceededError("Weekly booking limit exceeded.")
        return True

    def cancel_booking(
        self,
        booking_id: int,
        student: Student,
        reason: str | None = None,
    ) -> None:
        """Cancel an eligible upcoming booking owned by the student."""

        with transaction.atomic():
            booking = (
                Booking.objects.select_for_update()
                .select_related("representative")
                .get(pk=booking_id)
            )
            if (
                booking.representative_id != student.user_id
                or booking.status
                not in [
                    Booking.Status.PENDING,
                    Booking.Status.APPROVED,
                ]
                or timezone.now() >= booking.start_time
            ):
                raise PermissionDeniedError("You are not allowed to cancel this booking.")
            booking.status = Booking.Status.CANCELLED
            if reason is not None:
                trimmed_reason = reason.strip()
                booking.status_reason = trimmed_reason or None
            booking.updated_at = timezone.now()
            booking.save(update_fields=["status", "status_reason", "updated_at"])
            self._enqueue_notification(
                booking,
                Notification.Type.CANCELLED,
                "A booking was cancelled.",
            )

    def review_booking(
        self,
        booking_id: int,
        librarian: Librarian,
        approve: bool,
        reason: str | None = None,
    ) -> None:
        """Approve or reject a pending booking as a librarian."""

        if librarian.user.role != User.Role.LIBRARIAN or not librarian.user.is_active:
            raise PermissionDeniedError("You are not allowed to review this booking.")

        with transaction.atomic():
            booking = (
                Booking.objects.select_for_update()
                .select_related("room", "representative")
                .get(pk=booking_id)
            )
            if booking.status != Booking.Status.PENDING:
                raise BookingValidationError("This request has already been processed.")

            if approve:
                if (
                    MaintenancePeriod.objects.filter(room_id=booking.room_id)
                    .filter(
                        start_time__lt=booking.end_time,
                        end_time__gt=booking.start_time,
                    )
                    .exists()
                ):
                    raise BookingConflictError(
                        "The selected time slot is unavailable due to scheduled room maintenance."
                    )
                active_conflict = (
                    Booking.objects.filter(
                        room_id=booking.room_id,
                        status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
                        start_time__lt=booking.end_time,
                        end_time__gt=booking.start_time,
                    )
                    .exclude(pk=booking.pk)
                    .exists()
                )
                if active_conflict:
                    raise BookingConflictError(
                        "The selected time slot conflicts with an existing reservation."
                    )
                booking.status = Booking.Status.APPROVED
                notification_type = Notification.Type.APPROVED
                message = "A booking was approved."
            else:
                if not reason or not reason.strip():
                    raise BookingValidationError("Rejection reason is required.")
                booking.status = Booking.Status.REJECTED
                booking.status_reason = reason.strip()
                notification_type = Notification.Type.REJECTED
                message = "A booking was rejected."

            booking.reviewed_by = librarian
            booking.reviewed_at = timezone.now()
            booking.updated_at = timezone.now()
            booking.save(
                update_fields=[
                    "status",
                    "status_reason",
                    "reviewed_by",
                    "reviewed_at",
                    "updated_at",
                ]
            )
            self._enqueue_notification(booking, notification_type, message)

    def reschedule_booking(
        self,
        booking_id: int,
        student: Student,
        start_time: datetime,
        end_time: datetime,
    ) -> Booking:
        """Reschedule an eligible booking while excluding the old interval."""

        with transaction.atomic():
            booking = (
                Booking.objects.select_for_update()
                .select_related("room", "representative")
                .get(pk=booking_id)
            )
            if (
                booking.representative_id != student.user_id
                or booking.status
                not in [
                    Booking.Status.PENDING,
                    Booking.Status.APPROVED,
                ]
                or timezone.now() >= booking.start_time
            ):
                raise PermissionDeniedError("You are not allowed to reschedule this booking.")

            Room.objects.select_for_update().get(pk=booking.room_id)
            self._validate_slot(start_time, end_time)
            self._validate_room(booking.room)
            member_ids = list(booking.members.values_list("pk", flat=True))
            participant_ids = set(member_ids)
            participant_ids.add(booking.representative_id)
            for participant_id in participant_ids:
                self._validate_participant_quota(
                    participant_id,
                    start_time,
                    end_time,
                    exclude_booking_id=booking.pk,
                )

            if (
                MaintenancePeriod.objects.filter(room_id=booking.room_id)
                .filter(
                    start_time__lt=end_time,
                    end_time__gt=start_time,
                )
                .exists()
            ):
                raise BookingConflictError(
                    "The selected time slot is unavailable due to scheduled room maintenance."
                )

            active_conflict = (
                Booking.objects.filter(
                    room_id=booking.room_id,
                    status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
                    start_time__lt=end_time,
                    end_time__gt=start_time,
                )
                .exclude(pk=booking.pk)
                .exists()
            )
            if active_conflict:
                raise BookingConflictError(
                    "The selected time slot conflicts with an existing reservation."
                )

            booking.start_time = start_time
            booking.end_time = end_time
            booking.status = resolve_approval_strategy().initial_status(booking)
            booking.reviewed_by = None
            booking.reviewed_at = None
            booking.updated_at = timezone.now()
            try:
                booking.save(
                    update_fields=[
                        "start_time",
                        "end_time",
                        "status",
                        "reviewed_by",
                        "reviewed_at",
                        "updated_at",
                    ]
                )
            except IntegrityError as exc:
                raise BookingConflictError(
                    "The selected time slot conflicts with an existing reservation."
                ) from exc
            self._enqueue_notification(
                booking,
                Notification.Type.SUBMITTED,
                "A booking was rescheduled.",
            )
            return booking

    def get_student_bookings(self, student_id: int) -> list[Booking]:
        """Return all bookings for a representative or participant student."""

        return list(
            self._student_bookings(student_id).select_related("room", "representative").distinct()
        )

    def get_pending_bookings(self) -> list[Booking]:
        """Return pending bookings ordered for librarian review."""

        return list(
            Booking.objects.filter(status=Booking.Status.PENDING)
            .select_related("room", "representative")
            .order_by("created_at")
        )

    def set_auto_approval(self, enabled: bool, librarian: Librarian) -> None:
        """Update the global manual/FCFS approval setting."""

        if librarian.user.role != User.Role.LIBRARIAN or not librarian.user.is_active:
            raise PermissionDeniedError("You are not allowed to change approval mode.")
        Setting.objects.update_or_create(
            setting_name="auto_approval_enabled",
            defaults={"setting_value": "true" if enabled else "false"},
        )

    def get_booking_for_representative(self, booking_id: int, user: User) -> Booking:
        """Return a booking only when owned by the representative user."""

        return Booking.objects.select_related("room", "representative").get(
            booking_id=booking_id,
            representative=user,
        )

    def _validate_purpose(self, purpose: str) -> None:
        if not isinstance(purpose, str) or not purpose.strip():
            raise BookingValidationError("Purpose is required.")
        if len(purpose.strip()) > 255:
            raise BookingValidationError("Invalid group member information or member count.")

    def _validate_representative(self, student: Student) -> None:
        if not student.user.is_active or student.user.role != User.Role.STUDENT:
            raise PermissionDeniedError("You are not allowed to create this booking.")

    def _validate_members(
        self,
        members: list[Student],
        representative: Student,
        room: Room,
    ) -> None:
        if not members:
            raise BookingValidationError("Invalid group member information or member count.")
        unique_ids = {member.pk for member in members}
        if len(unique_ids) != len(members):
            raise BookingValidationError("Invalid group member information or member count.")
        if representative.pk not in unique_ids:
            raise BookingValidationError("Invalid group member information or member count.")
        if len(unique_ids) > room.capacity:
            raise BookingValidationError("Invalid group member information or member count.")

    def _validate_slot(self, start_time: datetime, end_time: datetime) -> None:
        if end_time <= start_time:
            raise QuotaExceededError("End time must be later than start time.")
        if start_time.date() != end_time.date():
            raise BookingValidationError(
                "Bookings are only allowed within official library operating hours (08:00–17:00)."
            )
        start_clock = start_time.time().replace(tzinfo=None)
        end_clock = end_time.time().replace(tzinfo=None)
        if start_clock < OPEN_TIME or end_clock > CLOSE_TIME or start_clock >= end_clock:
            raise BookingValidationError(
                "Bookings are only allowed within official library operating hours (08:00–17:00)."
            )
        duration = (end_time - start_time).total_seconds() / 3600.0
        if duration > 4.0:
            raise QuotaExceededError("Maximum session duration is 4 hours.")

    def _validate_room(self, room: Room) -> None:
        if room.status != Room.Status.ACTIVE:
            raise BookingConflictError(
                "The selected time slot is unavailable due to scheduled room maintenance."
            )

    def _validate_duration_and_quotas(
        self,
        members: list[Student],
        start_time: datetime,
        end_time: datetime,
    ) -> None:
        for member in members:
            self._validate_participant_quota(
                member.user_id,
                start_time,
                end_time,
            )

    def _validate_participant_quota(
        self,
        student_id: int,
        start_time: datetime,
        end_time: datetime,
        exclude_booking_id: int | None = None,
    ) -> None:
        duration = Decimal(str((end_time - start_time).total_seconds() / 3600.0))

        daily = self._student_bookings(student_id)
        if exclude_booking_id is not None:
            daily = daily.exclude(pk=exclude_booking_id)
        daily = daily.filter(
            start_time__date=start_time.date(),
            status__in=[
                Booking.Status.PENDING,
                Booking.Status.APPROVED,
                Booking.Status.COMPLETED,
            ],
        )
        daily_hours = sum(
            (booking.end_time - booking.start_time).total_seconds() / 3600.0 for booking in daily
        )
        if Decimal(str(daily_hours)) + duration > Decimal("4.0"):
            raise QuotaExceededError("Daily booking limit exceeded.")

        week_start = start_time - timedelta(days=start_time.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        week_end = week_start + timedelta(days=7)
        weekly = self._student_bookings(student_id)
        if exclude_booking_id is not None:
            weekly = weekly.exclude(pk=exclude_booking_id)
        weekly = weekly.filter(
            start_time__gte=week_start,
            start_time__lt=week_end,
        ).exclude(
            status__in=[
                Booking.Status.REJECTED,
                Booking.Status.CANCELLED,
                Booking.Status.CANCELLED_BY_LIBRARY,
            ]
        )
        weekly_hours = sum(
            (booking.end_time - booking.start_time).total_seconds() / 3600.0 for booking in weekly
        )
        if Decimal(str(weekly_hours)) + duration > Decimal("8.0"):
            raise QuotaExceededError("Weekly booking limit exceeded.")

    def _student_bookings(self, student_id: int):
        return Booking.objects.filter(
            Q(representative_id=student_id) | Q(members__user_id=student_id)
        ).distinct()

    def _enqueue_notification(
        self,
        booking: Booking,
        notification_type: str,
        message: str,
    ) -> Notification:
        return Notification.objects.create(
            booking=booking,
            recipient_email=booking.representative.email,
            type=notification_type,
            message=message,
            status=Notification.Status.NOT_SENT,
        )
