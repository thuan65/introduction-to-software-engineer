"""PostgreSQL integration tests for the BR-05 exclusion constraint."""

from datetime import datetime, timezone as datetime_timezone

import pytest
from django.db import IntegrityError, transaction

from smartlib.models import Booking


def _time(hour: int) -> datetime:
    return datetime(2026, 12, 14, hour, 0, tzinfo=datetime_timezone.utc)


def _create_booking(room, student, start_hour, end_hour, status):
    return Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=_time(start_hour),
        end_time=_time(end_hour),
        purpose="Study group",
        member_count=1,
        status=status,
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("first_status", "second_status"),
    [
        (Booking.Status.PENDING, Booking.Status.PENDING),
        (Booking.Status.PENDING, Booking.Status.APPROVED),
        (Booking.Status.APPROVED, Booking.Status.PENDING),
        (Booking.Status.APPROVED, Booking.Status.APPROVED),
    ],
)
def test_overlapping_active_bookings_for_same_room_are_rejected(
    room,
    student,
    first_status,
    second_status,
):
    _create_booking(room, student, 9, 11, first_status)

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            _create_booking(room, student, 10, 12, second_status)


@pytest.mark.django_db
def test_adjacent_active_bookings_are_allowed(room, student):
    _create_booking(room, student, 9, 10, Booking.Status.APPROVED)

    adjacent = _create_booking(room, student, 10, 11, Booking.Status.PENDING)

    assert adjacent.pk is not None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "inactive_status",
    [
        Booking.Status.REJECTED,
        Booking.Status.CANCELLED,
        Booking.Status.CANCELLED_BY_LIBRARY,
        Booking.Status.COMPLETED,
    ],
)
def test_non_active_booking_statuses_do_not_block_active_booking(
    room,
    student,
    inactive_status,
):
    _create_booking(room, student, 9, 11, inactive_status)

    active = _create_booking(room, student, 10, 12, Booking.Status.APPROVED)

    assert active.pk is not None
