"""Integration tests for Librarian Admin, RoomService, and Outbox Worker (TC-08, TC-31–TC-40)."""

from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from smartlib.adapters.notification_adapter import EmailOutboxWorker
from smartlib.models import (
    Booking,
    Equipment,
    Librarian,
    MaintenancePeriod,
    Notification,
    Room,
    User,
)
from smartlib.services.room_service import RoomService, RoomValidationError


@pytest.fixture
def librarian(db):
    """Provide an active librarian account for admin scenarios."""
    user = User.objects.create(
        full_name="Test Librarian",
        email="librarian@example.edu",
        role=User.Role.LIBRARIAN,
    )
    return Librarian.objects.create(user=user, staff_code="LIB-001")


@pytest.fixture
def future_slot():
    """Provide a deterministic future 2-hour slot."""
    start = (timezone.now() + timedelta(days=2)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    return start, start + timedelta(hours=2)


@pytest.mark.django_db
def test_tc08_search_excludes_room_under_maintenance(librarian, room, future_slot):
    """TC-08: Room search excludes rooms that have an overlapping maintenance period."""
    start, end = future_slot
    service = RoomService()

    # Initially available
    assert room in service.search_available_rooms(start, end, capacity=2)

    # Schedule maintenance overlapping the slot
    service.schedule_maintenance(
        librarian=librarian,
        room_id=room.room_id,
        start_time=start,
        end_time=end,
        reason="AC repair",
    )

    assert room not in service.search_available_rooms(start, end, capacity=2)


@pytest.mark.django_db
def test_tc31_create_room_with_unique_number(librarian):
    """TC-31: Librarian creates a room with a unique (floor, room_number)."""
    eq = Equipment.objects.create(name="Projector")
    service = RoomService()

    created = service.save_room_profile(
        librarian=librarian,
        room_data={
            "floor_number": 2,
            "room_number": "201",
            "capacity": 6,
            "description": "Group study room",
            "equipment_ids": [eq.equipment_id],
        },
    )

    assert created.floor_id == 2
    assert created.room_number == "201"
    assert created.capacity == 6
    assert created.status == Room.Status.ACTIVE
    assert list(created.equipment.all()) == [eq]


@pytest.mark.django_db
def test_tc32_create_room_fails_on_duplicate_number(librarian, room):
    """TC-32: Creating a room with an existing (floor, room_number) raises RoomValidationError."""
    service = RoomService()

    with pytest.raises(RoomValidationError, match="already exists"):
        service.save_room_profile(
            librarian=librarian,
            room_data={
                "floor_number": room.floor_id,
                "room_number": room.room_number,
                "capacity": 8,
            },
        )


@pytest.mark.django_db
def test_tc33_edit_room_profile_reflected_in_search(librarian, room, future_slot):
    """TC-33: Editing a room profile updates search results immediately."""
    start, end = future_slot
    service = RoomService()

    # Initially capacity=4, so searching for capacity=8 excludes it
    assert room not in service.search_available_rooms(start, end, capacity=8)

    service.save_room_profile(
        librarian=librarian,
        room_data={
            "room_id": room.room_id,
            "floor_number": room.floor_id,
            "room_number": room.room_number,
            "capacity": 10,
            "status": Room.Status.ACTIVE,
        },
    )

    results = service.search_available_rooms(start, end, capacity=8)
    assert any(r.room_id == room.room_id and r.capacity == 10 for r in results)


@pytest.mark.django_db
def test_tc34_disable_room_excludes_from_search(librarian, room, future_slot):
    """TC-34: Soft-disabling a room sets status to INACTIVE and hides it from search."""
    start, end = future_slot
    service = RoomService()

    service.disable_room(librarian=librarian, room_id=room.room_id)
    room.refresh_from_db()

    assert room.status == Room.Status.INACTIVE
    assert room not in service.search_available_rooms(start, end, capacity=1)


@pytest.mark.django_db
def test_tc35_delete_room_prevented_with_future_bookings(librarian, student, room, future_slot):
    """TC-35: Hard-deleting a room with future active bookings is blocked."""
    start, end = future_slot
    Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=start,
        end_time=end,
        member_count=2,
        status=Booking.Status.APPROVED,
    )
    service = RoomService()

    with pytest.raises(RoomValidationError, match="future active bookings"):
        service.delete_room(librarian=librarian, room_id=room.room_id)

    assert Room.objects.filter(room_id=room.room_id).exists()


@pytest.mark.django_db
def test_tc36_schedule_maintenance_valid_period(librarian, room, future_slot):
    """TC-36: Scheduling a valid maintenance window persists a MaintenancePeriod."""
    start, end = future_slot
    service = RoomService()

    period = service.schedule_maintenance(
        librarian=librarian,
        room_id=room.room_id,
        start_time=start,
        end_time=end,
        reason="Electrical inspection",
    )

    assert isinstance(period, MaintenancePeriod)
    assert period.room_id == room.room_id
    assert period.reason == "Electrical inspection"


@pytest.mark.django_db
def test_tc37_schedule_maintenance_fails_when_end_before_start(librarian, room, future_slot):
    """TC-37: Maintenance scheduling fails when end_time <= start_time."""
    start, end = future_slot
    service = RoomService()

    with pytest.raises(RoomValidationError, match="later than start time"):
        service.schedule_maintenance(
            librarian=librarian,
            room_id=room.room_id,
            start_time=end,
            end_time=start,
            reason="Invalid range",
        )


@pytest.mark.django_db
def test_tc38_maintenance_cancels_overlapping_pending_booking(
    librarian, student, room, future_slot
):
    """TC-38: Overlapping PENDING booking is cancelled and queued in Notification outbox."""
    start, end = future_slot
    booking = Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=start,
        end_time=end,
        member_count=2,
        status=Booking.Status.PENDING,
    )
    service = RoomService()

    service.schedule_maintenance(
        librarian=librarian,
        room_id=room.room_id,
        start_time=start - timedelta(minutes=30),
        end_time=end + timedelta(minutes=30),
        reason="Window replacement",
    )

    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED_BY_LIBRARY
    assert booking.status_reason == "Window replacement"

    notif = Notification.objects.get(booking=booking)
    assert notif.type == Notification.Type.MAINTENANCE_CANCELLED
    assert notif.status == Notification.Status.NOT_SENT
    assert notif.recipient_email == student.user.email


@pytest.mark.django_db
def test_tc39_maintenance_cancels_overlapping_approved_booking_and_worker_sends(
    librarian, student, room, future_slot
):
    """TC-39: Overlapping APPROVED booking is cancelled and EmailOutboxWorker dispatches email."""
    start, end = future_slot
    booking = Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=start,
        end_time=end,
        member_count=2,
        status=Booking.Status.APPROVED,
    )
    service = RoomService()

    service.schedule_maintenance(
        librarian=librarian,
        room_id=room.room_id,
        start_time=start,
        end_time=end,
        reason="Deep cleaning",
    )

    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED_BY_LIBRARY

    worker = EmailOutboxWorker()
    sent_count = worker.run_once()
    assert sent_count == 1
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [student.user.email]

    notif = Notification.objects.get(booking=booking)
    assert notif.status == Notification.Status.SENT


@pytest.mark.django_db
def test_tc40_maintenance_leaves_non_overlapping_booking_unchanged(
    librarian, student, room, future_slot
):
    """TC-40: Non-overlapping bookings remain unchanged when maintenance is scheduled."""
    start, end = future_slot
    later_start = end + timedelta(hours=1)
    later_end = later_start + timedelta(hours=2)

    booking = Booking.objects.create(
        room=room,
        representative=student.user,
        start_time=later_start,
        end_time=later_end,
        member_count=2,
        status=Booking.Status.APPROVED,
    )
    service = RoomService()

    service.schedule_maintenance(
        librarian=librarian,
        room_id=room.room_id,
        start_time=start,
        end_time=end,
        reason="Morning check",
    )

    booking.refresh_from_db()
    assert booking.status == Booking.Status.APPROVED
    assert not Notification.objects.filter(booking=booking).exists()
