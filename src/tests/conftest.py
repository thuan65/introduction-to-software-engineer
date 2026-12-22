"""Shared PostgreSQL-backed fixtures for SmartLib tests."""

import pytest

from smartlib.models import Floor, Room, Student, User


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
