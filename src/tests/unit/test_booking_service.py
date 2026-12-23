import pytest

from smartlib.services.booking_service import BookingService

from datetime import datetime, time, timedelta

import pytest
from django.utils import timezone

from smartlib.models import Booking, MaintenancePeriod, Notification
from smartlib.services.booking_service import (
    BookingConflictError,
    BookingService,
    BookingValidationError,
    QuotaExceededError,
    PermissionDeniedError,
)


def _next_monday():
    today = timezone.localdate()
    return today + timedelta(days=7 - today.weekday())


def _at(day, hour):
    return timezone.make_aware(datetime.combine(day, time(hour, 0)))


def _create_booking(student, room, start_time, end_time, status=Booking.Status.PENDING):
    return Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=start_time,
        end_time=end_time,
        purpose="Unit test booking",
        member_count=1,
        status=status,
    )

def _create_cancellation_booking(student, room, status, start_time=None):
    start_time = start_time or (timezone.now() + timedelta(days=1))

    return Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=start_time,
        end_time=start_time + timedelta(hours=2),
        purpose="Cancellation unit test",
        member_count=1,
        status=status,
    )


# ── Booking quota ──────────────────────────────────────────

@pytest.mark.django_db
def test_tc_12_weekly_quota_at_limit_is_accepted(student, room):
    monday = _next_monday()

    _create_booking(
        student, room,
        _at(monday, 8), _at(monday, 12),
    )

    result = BookingService().validate_quota(
        student.user_id,
        _at(monday + timedelta(days=1), 8),
        _at(monday + timedelta(days=1), 12),
    )

    assert result is True


@pytest.mark.django_db
def test_tc_13_weekly_quota_exceeding_limit_is_rejected(student, room):
    monday = _next_monday()

    _create_booking(student, room, _at(monday, 8), _at(monday, 12))
    _create_booking(
        student, room,
        _at(monday + timedelta(days=1), 8),
        _at(monday + timedelta(days=1), 11),
    )

    with pytest.raises(QuotaExceededError, match="Weekly booking limit"):
        BookingService().validate_quota(
            student.user_id,
            _at(monday + timedelta(days=2), 8),
            _at(monday + timedelta(days=2), 10),
        )


@pytest.mark.django_db
def test_tc_15_session_duration_exceeding_limit_is_rejected(student):
    monday = _next_monday()

    with pytest.raises(QuotaExceededError, match="Maximum session duration"):
        BookingService().validate_quota(
            student.user_id,
            _at(monday, 8),
            _at(monday, 13),
        )


@pytest.mark.django_db
def test_tc_17_daily_quota_exceeding_limit_is_rejected(student, room):
    monday = _next_monday()

    _create_booking(
        student, room,
        _at(monday, 8), _at(monday, 11),
    )

    with pytest.raises(QuotaExceededError, match="Daily booking limit"):
        BookingService().validate_quota(
            student.user_id,
            _at(monday, 11),
            _at(monday, 13),
        )


# ── Booking conflict ───────────────────────────────────────

@pytest.mark.django_db
def test_tc_20_booking_outside_operating_hours_is_rejected(student, room):
    monday = _next_monday()

    with pytest.raises(BookingValidationError, match="operating hours"):
        BookingService().create_booking(
            student=student,
            room=room,
            start_time=_at(monday, 7),
            end_time=_at(monday, 9),
            members=[student],
            purpose="Outside operating hours",
        )


@pytest.mark.django_db
def test_tc_21_booking_overlapping_maintenance_is_rejected(student, room):
    monday = _next_monday()

    MaintenancePeriod.objects.create(
        room=room,
        start_time=_at(monday, 10),
        end_time=_at(monday, 12),
        reason="Scheduled maintenance",
    )

    with pytest.raises(BookingConflictError, match="scheduled room maintenance"):
        BookingService().create_booking(
            student=student,
            room=room,
            start_time=_at(monday, 9),
            end_time=_at(monday, 11),
            members=[student],
            purpose="Maintenance conflict",
        )


# ── Booking approval ───────────────────────────────────────

@pytest.mark.django_db
def test_tc_28_pending_booking_can_be_approved(
    student, room, librarian
):
    monday = _next_monday()
    booking = _create_booking(
        student, room,
        _at(monday, 8), _at(monday, 10),
    )

    BookingService().review_booking(
        booking_id=booking.pk,
        librarian=librarian,
        approve=True,
    )

    booking.refresh_from_db()

    assert booking.status == Booking.Status.APPROVED
    assert booking.reviewed_by == librarian
    assert booking.reviewed_at is not None


@pytest.mark.django_db
def test_tc_29_pending_booking_can_be_rejected_with_reason(
    student, room, librarian
):
    monday = _next_monday()
    booking = _create_booking(
        student, room,
        _at(monday, 8), _at(monday, 10),
    )

    BookingService().review_booking(
        booking_id=booking.pk,
        librarian=librarian,
        approve=False,
        reason="Insufficient information",
    )

    booking.refresh_from_db()

    assert booking.status == Booking.Status.REJECTED
    assert booking.status_reason == "Insufficient information"
    assert booking.reviewed_by == librarian


@pytest.mark.django_db
def test_tc_29_rejection_without_reason_is_rejected(
    student, room, librarian
):
    monday = _next_monday()
    booking = _create_booking(
        student, room,
        _at(monday, 8), _at(monday, 10),
    )

    with pytest.raises(BookingValidationError, match="Rejection reason is required"):
        BookingService().review_booking(
            booking_id=booking.pk,
            librarian=librarian,
            approve=False,
            reason="   ",
        )

    booking.refresh_from_db()
    assert booking.status == Booking.Status.PENDING


@pytest.mark.django_db
def test_tc_30_already_reviewed_booking_cannot_be_reviewed_again(
    student, room, librarian
):
    monday = _next_monday()
    booking = _create_booking(
        student, room,
        _at(monday, 8), _at(monday, 10),
        status=Booking.Status.APPROVED,
    )

    with pytest.raises(BookingValidationError, match="already been processed"):
        BookingService().review_booking(
            booking_id=booking.pk,
            librarian=librarian,
            approve=False,
            reason="Duplicate review",
        )

    booking.refresh_from_db()
    assert booking.status == Booking.Status.APPROVED

@pytest.mark.django_db
def test_tc_18_overlapping_existing_booking_is_detected(
    existing_booking,
):
    service = BookingService()

    # Partially overlaps the existing booking.
    start_time = existing_booking.start_time.replace(minute=30)
    end_time = existing_booking.end_time

    result = service.check_conflict(
        room_id=existing_booking.room_id,
        start_time=start_time,
        end_time=end_time,
    )

    assert result is True



@pytest.mark.django_db
def test_tc_24_pending_booking_can_be_cancelled(student, room):
    booking = _create_cancellation_booking(
        student, room, Booking.Status.PENDING
    )

    BookingService().cancel_booking(booking.booking_id, student)

    booking.refresh_from_db()

    assert booking.status == Booking.Status.CANCELLED
    assert Notification.objects.filter(
        booking=booking,
        type=Notification.Type.CANCELLED,
    ).exists()


@pytest.mark.django_db
def test_tc_25_approved_booking_can_be_cancelled(student, room):
    booking = _create_cancellation_booking(
        student, room, Booking.Status.APPROVED
    )

    BookingService().cancel_booking(booking.booking_id, student)

    booking.refresh_from_db()

    assert booking.status == Booking.Status.CANCELLED
    assert Notification.objects.filter(
        booking=booking,
        type=Notification.Type.CANCELLED,
    ).exists()


@pytest.mark.django_db
def test_tc_27_past_booking_cannot_be_cancelled(student, room):
    past_start_time = timezone.now() - timedelta(days=1)

    booking = _create_cancellation_booking(
        student,
        room,
        Booking.Status.PENDING,
        start_time=past_start_time,
    )

    with pytest.raises(PermissionDeniedError, match="not allowed to cancel"):
        BookingService().cancel_booking(booking.booking_id, student)

    booking.refresh_from_db()

    assert booking.status == Booking.Status.PENDING
    assert not Notification.objects.filter(
        booking=booking,
        type=Notification.Type.CANCELLED,
    ).exists()