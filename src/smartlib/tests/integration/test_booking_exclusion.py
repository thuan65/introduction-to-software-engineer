"""PostgreSQL integration tests for SmartLib booking rules."""

from datetime import datetime, timedelta, timezone

import pytest
from django.db import IntegrityError, transaction

from smartlib.models import (
    Booking,
    Floor,
    Librarian,
    MaintenancePeriod,
    Room,
    Setting,
    Student,
    User,
)
from smartlib.services.booking_service import (
    BookingConflictError,
    QuotaExceededError,
    BookingService,
)


def make_datetime(day: datetime, hour: int, minute: int = 0) -> datetime:
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


@pytest.fixture
def student(db):
    user = User.objects.create(
        full_name="Test Student",
        email="student@example.edu",
        role=User.Role.STUDENT,
    )
    return Student.objects.create(user=user, student_code="S-100")


@pytest.fixture
def librarian(db):
    user = User.objects.create(
        full_name="Test Librarian",
        email="librarian@example.edu",
        role=User.Role.LIBRARIAN,
    )
    return Librarian.objects.create(user=user, staff_code="L-100")


@pytest.fixture
def room(db):
    floor = Floor.objects.create(floor_number=1)
    return Room.objects.create(
        floor=floor,
        room_number="101",
        capacity=4,
        status=Room.Status.ACTIVE,
    )


def create_raw_booking(room, student, start, end, status=Booking.Status.PENDING):
    return Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=start,
        end_time=end,
        purpose="Study",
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
def test_overlapping_active_bookings_are_rejected(
    room, student, first_status, second_status
):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    create_raw_booking(
        room,
        student,
        make_datetime(day, 9),
        make_datetime(day, 11),
        first_status,
    )

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            create_raw_booking(
                room,
                student,
                make_datetime(day, 10),
                make_datetime(day, 12),
                second_status,
            )


@pytest.mark.django_db
def test_adjacent_bookings_are_allowed(room, student):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    create_raw_booking(
        room,
        student,
        make_datetime(day, 9),
        make_datetime(day, 10),
        Booking.Status.APPROVED,
    )
    adjacent = create_raw_booking(
        room,
        student,
        make_datetime(day, 10),
        make_datetime(day, 11),
        Booking.Status.PENDING,
    )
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
def test_inactive_statuses_do_not_conflict(room, student, inactive_status):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    create_raw_booking(
        room,
        student,
        make_datetime(day, 9),
        make_datetime(day, 11),
        inactive_status,
    )
    active = create_raw_booking(
        room,
        student,
        make_datetime(day, 10),
        make_datetime(day, 12),
        Booking.Status.APPROVED,
    )
    assert active.pk is not None


@pytest.mark.django_db
def test_create_booking_rejects_whitespace_purpose(room, student):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    service = BookingService()

    with pytest.raises(ValueError):
        service.create_booking(
            student,
            room,
            make_datetime(day, 9),
            make_datetime(day, 10),
            [student],
            "   ",
        )


@pytest.mark.django_db
def test_create_booking_rejects_member_count_above_capacity(room, student):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    service = BookingService()
    extra_users = [
        User.objects.create(
            full_name=f"Student {index}",
            email=f"student{index}@example.edu",
            role=User.Role.STUDENT,
        )
        for index in range(1, 5)
    ]
    members = [student] + [
        Student.objects.create(user=user, student_code=f"S-20{index}")
        for index, user in enumerate(extra_users)
    ]

    with pytest.raises(ValueError):
        service.create_booking(
            student,
            room,
            make_datetime(day, 9),
            make_datetime(day, 10),
            members,
            "Study",
        )


@pytest.mark.django_db
def test_daily_quota_boundary_rejects_more_than_four_hours(room, student):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    first = create_raw_booking(
        room,
        student,
        make_datetime(day, 8),
        make_datetime(day, 10),
        Booking.Status.COMPLETED,
    )
    second = create_raw_booking(
        room,
        student,
        make_datetime(day, 10),
        make_datetime(day, 12),
        Booking.Status.COMPLETED,
    )
    assert first.pk and second.pk

    with pytest.raises(QuotaExceededError, match="Daily booking limit exceeded"):
        BookingService().create_booking(
            student,
            room,
            make_datetime(day, 13),
            make_datetime(day, 14),
            [student],
            "Study",
        )


@pytest.mark.django_db
def test_weekly_quota_boundary_rejects_more_than_eight_hours(room, student):
    monday = datetime(2026, 12, 14, tzinfo=timezone.utc)
    create_raw_booking(
        room,
        student,
        make_datetime(monday, 8),
        make_datetime(monday, 12),
        Booking.Status.COMPLETED,
    )
    create_raw_booking(
        room,
        student,
        make_datetime(monday + timedelta(days=1), 8),
        make_datetime(monday + timedelta(days=1), 12),
        Booking.Status.COMPLETED,
    )

    with pytest.raises(QuotaExceededError, match="Weekly booking limit exceeded"):
        BookingService().create_booking(
            student,
            room,
            make_datetime(monday + timedelta(days=2), 13),
            make_datetime(monday + timedelta(days=2), 14),
            [student],
            "Study",
        )


@pytest.mark.django_db
def test_maintenance_overlap_is_rejected(room, student):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    MaintenancePeriod.objects.create(
        room=room,
        start_time=make_datetime(day, 10),
        end_time=make_datetime(day, 12),
        reason="Deep cleaning",
    )

    with pytest.raises(BookingConflictError, match="maintenance"):
        BookingService().create_booking(
            student,
            room,
            make_datetime(day, 9),
            make_datetime(day, 11),
            [student],
            "Study",
        )


@pytest.mark.django_db
def test_manual_and_fcfs_mode_switching(room, student, librarian):
    day = datetime(2026, 12, 14, tzinfo=timezone.utc)
    service = BookingService()

    service.set_auto_approval(False, librarian)
    manual = service.create_booking(
        student,
        room,
        make_datetime(day, 8),
        make_datetime(day, 9),
        [student],
        "Manual",
    )
    assert manual.status == Booking.Status.PENDING

    service.set_auto_approval(True, librarian)
    fcfs = service.create_booking(
        student,
        room,
        make_datetime(day, 9),
        make_datetime(day, 10),
        [student],
        "FCFS",
    )
    assert fcfs.status == Booking.Status.APPROVED
    assert Setting.objects.get(setting_name="auto_approval_enabled").setting_value == "true"
    assert fcfs.reviewed_by is None
    assert fcfs.reviewed_at is None
