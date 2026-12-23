from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.utils import timezone

from smartlib.models import Equipment, Floor, Room, Student, User
from smartlib.services.ai_assistant_service import AIAssistantService


@pytest.fixture
def ai_service():
    vlm = Mock()
    room_service = Mock()
    booking_service = Mock()
    service = AIAssistantService(vlm, room_service, booking_service)
    return service, vlm, room_service, booking_service


# ---------------------------------------------------------------------
# Intent classification and parsing helpers
# ---------------------------------------------------------------------

@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", "clarify"),
        ("   ", "clarify"),
        ("Find rooms for 4 seats", "search"),
        ("Give me room 101 details", "search"),
        ("Where is Room 201?", "floor_plan"),
        ("Show the layout on floor 2", "floor_plan"),
        ("Tell me about the library", "clarify"),
    ],
)
def test_classify_intent(query, expected):
    assert AIAssistantService.classify_intent(query) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("01", "1"),
        ("000", "0"),
        ("room-01", "room-1"),
        ("A-002", "a-2"),
        ("  ", ""),
    ],
)
def test_normalize_room_token(value, expected):
    assert AIAssistantService._normalize_room_token(value) == expected


def test_extract_room_tokens():
    tokens = AIAssistantService._extract_room_tokens(
        "Find room 01 and phòng 002"
    )

    assert tokens == {"01", "1", "002", "2"}


@pytest.mark.parametrize(
    ("hints", "query", "expected"),
    [
        ({"capacity": 6}, "Find a room", 6),
        ({}, "Find a room for 4 people", 4),
        ({}, "Find a room", None),
        ({"capacity": 0}, "Find a room", None),
    ],
)
def test_parse_capacity(hints, query, expected):
    assert AIAssistantService._parse_capacity(hints, query) == expected


@pytest.mark.parametrize(
    ("hints", "query", "expected"),
    [
        ({"floor_number": 3}, "Find a room", 3),
        ({}, "Find a room on floor 2", 2),
        ({}, "Find a room", None),
    ],
)
def test_parse_floor_number(hints, query, expected):
    assert AIAssistantService._parse_floor_number(hints, query) == expected


def test_parse_time_window_valid():
    start = timezone.now()
    end = start + timedelta(hours=2)

    result = AIAssistantService._parse_time_window(
        {
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        }
    )

    assert result == (start, end)


@pytest.mark.parametrize(
    "hints",
    [
        {},
        {"start_time": "invalid", "end_time": "invalid"},
        {"start_time": "2026-12-23T09:00:00"},
    ],
)
def test_parse_time_window_invalid_or_incomplete(hints):
    assert AIAssistantService._parse_time_window(hints) == (None, None)


def test_extract_keywords_from_hints():
    result = AIAssistantService._extract_keywords(
        {"keywords": [" projector ", "", "quiet"]},
        "Find a room",
    )

    assert result == ["projector", "quiet"]


def test_extract_keywords_from_query():
    result = AIAssistantService._extract_keywords(
        {},
        "Find rooms with projector on floor 2",
    )

    assert "projector" in result
    assert "rooms" not in result
    assert "floor" not in result


# ---------------------------------------------------------------------
# Natural-language room search
# ---------------------------------------------------------------------

def test_search_returns_empty_for_blank_query(ai_service):
    service, vlm, _, _ = ai_service

    assert service.search_by_natural_language("  ") == []
    vlm.interpret_search.assert_not_called()


def test_search_by_explicit_room_number(room, ai_service):
    service, vlm, _, _ = ai_service
    vlm.interpret_search.return_value = {
        "floor_number": 99,
        "capacity": 100,
    }

    results = service.search_by_natural_language("Give me room 101")

    assert [item.room_id for item in results] == [room.room_id]


def test_search_filters_by_floor_and_capacity(room, ai_service):
    service, vlm, _, _ = ai_service
    vlm.interpret_search.return_value = {
        "floor_number": 1,
        "capacity": 4,
    }

    results = service.search_by_natural_language(
        "Find rooms for 4 seats on floor 1"
    )

    assert room in results


def test_search_filters_by_equipment(room, ai_service, db):
    service, vlm, _, _ = ai_service
    projector = Equipment.objects.create(name="Projector")
    room.equipment.add(projector)

    vlm.interpret_search.return_value = {
        "equipment_names": ["Projector"],
    }

    results = service.search_by_natural_language(
        "Find rooms with projector"
    )

    assert room in results


def test_search_uses_room_service_for_valid_time_window(
    room, ai_service
):
    service, vlm, room_service, _ = ai_service
    start = timezone.now() + timedelta(days=1)
    end = start + timedelta(hours=2)

    vlm.interpret_search.return_value = {
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
        "capacity": 2,
    }
    room_service.search_available_rooms.return_value = [room]

    results = service.search_by_natural_language("Find an available room")

    assert [item.room_id for item in results] == [room.room_id]
    room_service.search_available_rooms.assert_called_once_with(
        start_time=start,
        end_time=end,
        capacity=2,
        equipment_ids=[],
    )


# ---------------------------------------------------------------------
# Floor-plan question answering
# ---------------------------------------------------------------------

def test_floor_plan_question_requires_question(room, ai_service):
    service, _, _, _ = ai_service

    with pytest.raises(ValueError, match="Question is required"):
        service.ask_floor_plan_question(room.floor, "  ")


def test_floor_plan_question_without_image_returns_room_list(
    room, ai_service
):
    service, vlm, _, _ = ai_service

    result = service.ask_floor_plan_question(
        room.floor,
        "Where is the room?",
    )

    assert "No floor-plan image is attached" in result
    assert room.room_number in result
    vlm.answer_floor_plan_question.assert_not_called()


def test_floor_plan_question_with_specs_calls_vlm(
    room, ai_service
):
    service, vlm, _, _ = ai_service
    room.floor.floor_plan_url = "https://example.com/floor-1.png"
    room.floor.save()

    vlm.answer_floor_plan_question.return_value = "Room information."

    result = service.ask_floor_plan_question(
        room.floor,
        "What is the capacity and equipment of each room?",
    )

    assert result == "Room information."
    prompt = vlm.answer_floor_plan_question.call_args.args[1]
    assert "Known DB room specs" in prompt
    assert f"Room {room.room_number}" in prompt
    assert "capacity/equipment/status" in prompt


def test_floor_plan_question_spatial_prompt_excludes_specs(
    room, ai_service
):
    service, vlm, _, _ = ai_service
    room.floor.floor_plan_url = "https://example.com/floor-1.png"
    room.floor.save()

    vlm.answer_floor_plan_question.return_value = "Room layout."

    result = service.ask_floor_plan_question(
        room.floor,
        "Where are the hallways?",
    )

    assert result == "Room layout."
    prompt = vlm.answer_floor_plan_question.call_args.args[1]
    assert "Valid active room numbers" in prompt
    assert "Do NOT list capacities" in prompt


# ---------------------------------------------------------------------
# AI-assisted booking
# ---------------------------------------------------------------------

def test_prepare_booking_resolves_user_and_member_ids(
    student, room, ai_service
):
    service, _, _, booking_service = ai_service
    start = timezone.now() + timedelta(days=1)
    end = start + timedelta(hours=2)
    booking_service.create_booking.return_value = "created-booking"

    result = service.prepare_ai_booking(
        student.user,
        {
            "room_id": room.room_id,
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "purpose": "  Group study  ",
            "member_ids": [student.pk],
        },
    )

    assert result == "created-booking"
    booking_service.create_booking.assert_called_once_with(
        student=student,
        room=room,
        start_time=start,
        end_time=end,
        members=[student],
        purpose="Group study",
    )


def test_prepare_booking_accepts_room_and_student_objects(
    student, room, ai_service
):
    service, _, _, booking_service = ai_service
    start = timezone.now() + timedelta(days=1)
    end = start + timedelta(hours=1)

    service.prepare_ai_booking(
        student,
        {
            "room": room,
            "start_time": start,
            "end_time": end,
            "members": [student],
            "purpose": "Study",
        },
    )

    booking_service.create_booking.assert_called_once_with(
        student=student,
        room=room,
        start_time=start,
        end_time=end,
        members=[student],
        purpose="Study",
    )


def test_prepare_booking_requires_room(student, ai_service):
    service, _, _, _ = ai_service

    with pytest.raises(ValueError, match="Room or room_id is required"):
        service.prepare_ai_booking(student, {})


@pytest.mark.parametrize("key", ["start_time", "end_time"])
def test_prepare_booking_requires_datetime(
    student, room, ai_service, key
):
    service, _, _, _ = ai_service
    params = {
        "room": room,
        "start_time": timezone.now().isoformat(),
        "end_time": (timezone.now() + timedelta(hours=1)).isoformat(),
    }
    params.pop(key)

    with pytest.raises(ValueError, match=f"{key} is required"):
        service.prepare_ai_booking(student, params)


def test_resolve_room_by_floor_and_room_number(room):
    result = AIAssistantService._resolve_room(
        {
            "floor_number": room.floor.floor_number,
            "room_number": room.room_number,
        }
    )

    assert result == room


def test_resolve_members_defaults_to_representative(student):
    result = AIAssistantService._resolve_members(student, {})

    assert result == [student]


def test_resolve_members_accepts_student_ids(student):
    result = AIAssistantService._resolve_members(
        student,
        {"member_ids": [student.pk]},
    )

    assert result == [student]


def test_is_floor_listing_query():
    assert AIAssistantService._is_floor_listing_query(
        "List all rooms on floor 2"
    )
    assert not AIAssistantService._is_floor_listing_query(
        "List rooms on floor 2 for 4 seats"
    )