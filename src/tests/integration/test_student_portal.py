"""Student portal integration tests for room search."""

import pytest
from datetime import datetime, timedelta

from django.utils import timezone
from django.urls import reverse

from smartlib.models import (
    Booking,
    BookingMember,
    Equipment,
    Notification,
    Room,
    RoomEquipment,
    Student,
    User,
)
from smartlib.services.booking_service import BookingService
from smartlib.services.auth_service import SESSION_USER_KEY

pytestmark = pytest.mark.django_db


@pytest.fixture
def student_client(client, student):
    """Provide a client with an authenticated student session."""
    session = client.session
    session[SESSION_USER_KEY] = student.user_id
    session.save()
    return client


@pytest.fixture
def search_rooms(room):
    """Provide rooms that differ in capacity, equipment and status."""
    room.capacity = 6
    room.save(update_fields=["capacity"])

    tv = Equipment.objects.create(name="TV")
    board = Equipment.objects.create(name="Whiteboard")

    tv_only = Room.objects.create(
        floor=room.floor,
        room_number="202",
        capacity=8,
        status=Room.Status.ACTIVE,
    )
    small = Room.objects.create(
        floor=room.floor,
        room_number="203",
        capacity=2,
        status=Room.Status.ACTIVE,
    )
    inactive = Room.objects.create(
        floor=room.floor,
        room_number="204",
        capacity=10,
        status=Room.Status.INACTIVE,
    )

    for candidate, equipment in [
        (room, tv),
        (room, board),
        (tv_only, tv),
        (small, tv),
        (small, board),
        (inactive, tv),
        (inactive, board),
    ]:
        RoomEquipment.objects.create(
            room=candidate,
            equipment=equipment,
        )

    return {
        "matching": room,
        "tv_only": tv_only,
        "small": small,
        "inactive": inactive,
        "tv": tv,
        "board": board,
    }


def test_tc_05_search_returns_rooms_matching_all_filters(
    student_client, search_rooms
):
    """Return only rooms meeting capacity and every selected equipment."""
    response = student_client.get(
        reverse("student:room-search"),
        {
            "date": "2027-01-15",
            "start_time": "08:00",
            "end_time": "10:00",
            "capacity": "5",
            "equipment": [
                search_rooms["tv"].pk,
                search_rooms["board"].pk,
            ],
        },
    )

    assert response.status_code == 200
    assert not response.context["form"].errors
    assert list(response.context["rooms"]) == [
        search_rooms["matching"]
    ]
    assert b"Room 101" in response.content
    assert b"Room 202" not in response.content
    assert b"Room 203" not in response.content
    assert b"Room 204" not in response.content


def test_tc_06_search_without_optional_filters_returns_active_rooms(
    student_client, search_rooms
):
    """Allow searches without capacity or equipment filters."""
    response = student_client.get(
        reverse("student:room-search"),
        {
            "date": "2027-01-15",
            "start_time": "08:00",
            "end_time": "10:00",
        },
    )

    assert response.status_code == 200
    assert not response.context["form"].errors
    assert list(response.context["rooms"]) == [
        search_rooms["matching"],
        search_rooms["tv_only"],
        search_rooms["small"],
    ]
    assert b"Room 101" in response.content
    assert b"Room 202" in response.content
    assert b"Room 203" in response.content
    assert b"Room 204" not in response.content


def test_tc_07_search_without_matching_rooms_displays_empty_state(
    student_client, search_rooms
):
    """Display a useful message when no rooms satisfy the criteria."""
    response = student_client.get(
        reverse("student:room-search"),
        {
            "date": "2027-01-15",
            "start_time": "08:00",
            "end_time": "10:00",
            "capacity": "20",
        },
    )

    assert response.status_code == 200
    assert not response.context["form"].errors
    assert list(response.context["rooms"]) == []
    assert (
        b"No rooms match your search. Try different criteria."
        in response.content
    )


@pytest.fixture
def other_student():
    """Provide another valid student for group-booking tests."""
    user = User.objects.create(
        full_name="Other Student",
        email="other-student@example.edu",
        role=User.Role.STUDENT,
    )
    return Student.objects.create(
        user=user,
        student_code="S-200",
    )


@pytest.fixture
def booking_payload(room):
    """Provide valid input for a future two-hour booking."""
    booking_date = timezone.localdate() + timedelta(days=2)

    return {
        "room": str(room.pk),
        "date": booking_date.isoformat(),
        "start_time": "08:00",
        "end_time": "10:00",
        "member_codes": "",
        "purpose": "Study software engineering",
    }


@pytest.mark.parametrize("with_group", [False, True])
def test_booking_submission_saves_booking_and_members(
    student_client,
    student,
    other_student,
    room,
    booking_payload,
    with_group,
):
    """Persist a solo or group booking and include its representative once."""
    payload = booking_payload.copy()
    expected_members = {student.pk}

    if with_group:
        payload["member_codes"] = (
            f"{student.student_code}, {other_student.student_code}"
        )
        expected_members.add(other_student.pk)

    response = student_client.post(
        reverse("student:booking-create"),
        payload,
        follow=True,
    )

    assert response.redirect_chain == [
        (reverse("student:room-search"), 302)
    ]
    assert response.status_code == 200

    booking = Booking.objects.get()

    assert booking.room_id == room.pk
    assert booking.representative_id == student.pk
    assert booking.purpose == payload["purpose"]
    assert booking.member_count == len(expected_members)
    assert booking.status in (
        Booking.Status.PENDING,
        Booking.Status.APPROVED,
    )
    assert set(
        booking.members.values_list("pk", flat=True)
    ) == expected_members

    expected_start = timezone.make_aware(
        datetime.strptime(
            f"{payload['date']} 08:00",
            "%Y-%m-%d %H:%M",
        )
    )
    assert booking.start_time == expected_start
    assert booking.end_time == expected_start + timedelta(hours=2)

    assert BookingMember.objects.count() == len(expected_members)
    assert Notification.objects.filter(
        booking=booking,
        type=Notification.Type.SUBMITTED,
    ).count() == 1

    message = (
        f"Booking #{booking.pk} submitted. "
        f"Status: {booking.get_status_display()}."
    )
    assert message.encode() in response.content


@pytest.mark.parametrize(
    ("changes", "error_field", "expected_message"),
    [
        (
            {"member_codes": "UNKNOWN-ID"},
            "member_codes",
            "One or more student IDs are invalid or inactive.",
        ),
        (
            {"member_codes": "S-200, S-200"},
            "member_codes",
            "Each student ID must appear only once.",
        ),
        (
            {"purpose": ""},
            "purpose",
            "This field is required.",
        ),
        (
            {"end_time": "13:00"},
            "__all__",
            "Maximum session duration is 4 hours.",
        ),
    ],
    ids=[
        "unknown-student",
        "duplicate-student",
        "missing-purpose",
        "duration-over-limit",
    ],
)
def test_invalid_booking_displays_error_without_saving(
    student_client,
    other_student,
    booking_payload,
    changes,
    error_field,
    expected_message,
):
    """Keep invalid submissions on the form without creating records."""
    payload = {**booking_payload, **changes}

    response = student_client.post(
        reverse("student:booking-create"),
        payload,
    )

    assert response.status_code == 200

    form = response.context["form"]
    assert expected_message in form.errors[error_field]
    assert expected_message.encode() in response.content
    assert form["purpose"].value() == payload["purpose"]

    assert Booking.objects.count() == 0
    assert BookingMember.objects.count() == 0
    assert Notification.objects.count() == 0


def test_booking_exceeding_room_capacity_is_not_saved(
    student_client,
    other_student,
    room,
    booking_payload,
):
    """Count the representative when checking room capacity."""
    room.capacity = 1
    room.save(update_fields=["capacity"])

    payload = {
        **booking_payload,
        "member_codes": other_student.student_code,
    }

    response = student_client.post(
        reverse("student:booking-create"),
        payload,
    )

    assert response.status_code == 200
    assert (
        "Invalid group member information or member count."
        in response.context["form"].non_field_errors()
    )

    assert Booking.objects.count() == 0
    assert BookingMember.objects.count() == 0
    assert Notification.objects.count() == 0


@pytest.mark.parametrize(
    "existing_status",
    [Booking.Status.PENDING, Booking.Status.APPROVED],
)
def test_conflicting_booking_displays_error_without_extra_records(
    student_client,
    other_student,
    room,
    booking_payload,
    existing_status,
):
    """Reject a stale form if the room has already been reserved."""
    start_time = timezone.make_aware(
        datetime.strptime(
            f"{booking_payload['date']} 08:00",
            "%Y-%m-%d %H:%M",
        )
    )

    existing = BookingService().create_booking(
        student=other_student,
        room=room,
        start_time=start_time,
        end_time=start_time + timedelta(hours=2),
        members=[other_student],
        purpose="Existing reservation",
    )
    existing.status = existing_status
    existing.save(update_fields=["status"])

    counts_before = (
        Booking.objects.count(),
        BookingMember.objects.count(),
        Notification.objects.count(),
    )

    response = student_client.post(
        reverse("student:booking-create"),
        booking_payload,
    )

    assert response.status_code == 200
    assert (
        "The selected time slot conflicts with an existing reservation."
        in response.context["form"].non_field_errors()
    )

    assert counts_before == (
        Booking.objects.count(),
        BookingMember.objects.count(),
        Notification.objects.count(),
    )

    existing.refresh_from_db()
    assert existing.status == existing_status


@pytest.fixture
def make_list_booking(room, booking_payload):
    """Create booking records for testing the listing page."""
    day = datetime.strptime(
        booking_payload["date"],
        "%Y-%m-%d",
    )

    def create(representative, start_hour, purpose):
        start = timezone.make_aware(
            day.replace(hour=start_hour)
        )

        return Booking.objects.create(
            room=room,
            representative=representative.user,
            start_time=start,
            end_time=start + timedelta(hours=2),
            purpose=purpose,
            member_count=1,
            status=Booking.Status.PENDING,
        )

    return create


def test_tc_22_my_bookings_displays_owned_and_member_bookings(
    student_client,
    student,
    other_student,
    make_list_booking,
):
    """Show the student's bookings without exposing unrelated bookings."""
    owned = make_list_booking(
        student,
        8,
        "Representative booking",
    )
    member_booking = make_list_booking(
        other_student,
        10,
        "Group member booking",
    )
    BookingMember.objects.create(
        booking=member_booking,
        student=student,
    )
    member_booking.member_count = 2
    member_booking.save(update_fields=["member_count"])

    make_list_booking(
        other_student,
        12,
        "Unrelated private booking",
    )

    response = student_client.get(
        reverse("student:my-bookings")
    )

    assert response.status_code == 200
    assert {
        booking.pk for booking in response.context["bookings"]
    } == {owned.pk, member_booking.pk}

    assert b"Representative booking" in response.content
    assert b"Group member booking" in response.content
    assert b"Unrelated private booking" not in response.content
    assert b"No bookings yet" not in response.content


def test_tc_23_my_bookings_displays_empty_state(
    student_client,
    other_student,
    make_list_booking,
):
    """Show an empty state when only other students have bookings."""
    make_list_booking(
        other_student,
        8,
        "Another student's booking",
    )

    response = student_client.get(
        reverse("student:my-bookings")
    )

    assert response.status_code == 200
    assert list(response.context["bookings"]) == []
    assert b"No bookings yet" in response.content
    assert b"You have no room bookings." in response.content
    assert b"Find a room" in response.content
    assert b"Another student's booking" not in response.content
