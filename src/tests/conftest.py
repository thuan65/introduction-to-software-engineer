"""Shared PostgreSQL-backed fixtures for SmartLib tests."""

import pytest

from smartlib.models import Floor, Room, Student, User

from datetime import timedelta

from django.utils import timezone

from smartlib.models import Booking, Floor, Librarian, Room, Student, User




@pytest.fixture
def librarian(db):
    user = User.objects.create(
        full_name="Test Librarian",
        email="librarian@example.edu",
        role=User.Role.LIBRARIAN,
    )
    return Librarian.objects.create(user=user, staff_code="L-100")


@pytest.fixture
def existing_booking(db, student, room):
    start_time = timezone.now() + timedelta(days=1)
    start_time = start_time.replace(hour=9, minute=0, second=0, microsecond=0)

    return Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=start_time,
        end_time=start_time + timedelta(hours=2),
        purpose="Existing booking",
        member_count=1,
        status=Booking.Status.PENDING,
    )


@pytest.fixture
def student(db):
    """Provide a student account for booking integration scenarios."""
    user = User.objects.create(
        full_name="Test Student",
        email="student@example.edu",
        role=User.Role.STUDENT,
    )
    return Student.objects.create(user=user, student_code="S-100")


@pytest.fixture
def room(db):
    """Provide an active room for availability and booking scenarios."""
    floor = Floor.objects.create(floor_number=1)
    return Room.objects.create(
        floor=floor,
        room_number="101",
        capacity=4,
        status=Room.Status.ACTIVE,
    )
