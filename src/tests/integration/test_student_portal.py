"""Student portal integration tests for room search."""

import pytest
from django.urls import reverse

from smartlib.models import Equipment, Room, RoomEquipment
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
