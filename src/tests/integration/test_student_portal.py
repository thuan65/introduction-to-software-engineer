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
    Setting,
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


def test_cancel_confirmation_does_not_change_booking(
    student_client,
    student,
    make_list_booking,
):
    """Opening confirmation must not cancel the booking."""
    booking = make_list_booking(student, 8, "Study")

    response = student_client.get(
        reverse("student:booking-cancel", args=[booking.pk])
    )

    assert response.status_code == 200
    assert b"Confirm cancellation" in response.content
    assert b"csrfmiddlewaretoken" in response.content

    booking.refresh_from_db()
    assert booking.status == Booking.Status.PENDING
    assert Notification.objects.count() == 0


def test_representative_can_cancel_upcoming_booking(
    student_client,
    student,
    make_list_booking,
):
    """Cancel an owned booking, retain membership and create a notification."""
    booking = make_list_booking(student, 8, "Study")
    BookingMember.objects.create(
        booking=booking,
        student=student,
    )

    response = student_client.post(
        reverse("student:booking-cancel", args=[booking.pk]),
        {"reason": "  Meeting moved online  "},
        follow=True,
    )

    assert response.redirect_chain == [
        (reverse("student:my-bookings"), 302)
    ]

    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED
    assert booking.status_reason == "Meeting moved online"
    assert booking.members.filter(pk=student.pk).exists()
    assert Notification.objects.filter(
        booking=booking,
        type=Notification.Type.CANCELLED,
    ).count() == 1

    message = f"Booking #{booking.pk} cancelled."
    assert message.encode() in response.content


def test_group_member_cannot_cancel_representative_booking(
    student_client,
    student,
    other_student,
    make_list_booking,
):
    """Group membership does not grant cancellation ownership."""
    booking = make_list_booking(other_student, 8, "Group study")
    BookingMember.objects.create(
        booking=booking,
        student=student,
    )
    booking.member_count = 2
    booking.save(update_fields=["member_count"])

    response = student_client.post(
        reverse("student:booking-cancel", args=[booking.pk]),
        {"reason": "Not allowed"},
    )

    assert response.status_code == 404

    booking.refresh_from_db()
    assert booking.status == Booking.Status.PENDING
    assert booking.status_reason is None
    assert Notification.objects.count() == 0


@pytest.mark.parametrize(
    ("status", "already_started"),
    [
        (Booking.Status.CANCELLED, False),
        (Booking.Status.REJECTED, False),
        (Booking.Status.PENDING, True),
    ],
    ids=["already-cancelled", "rejected", "already-started"],
)
def test_ineligible_booking_cannot_be_cancelled(
    student_client,
    student,
    make_list_booking,
    status,
    already_started,
):
    """Reject cancellation after the booking becomes ineligible."""
    booking = make_list_booking(student, 8, "Study")
    booking.status = status

    if already_started:
        booking.start_time = timezone.now() - timedelta(hours=1)
        booking.end_time = timezone.now() + timedelta(hours=1)

    booking.save()

    response = student_client.post(
        reverse("student:booking-cancel", args=[booking.pk]),
        {"reason": "Cancellation attempt"},
        follow=True,
    )

    assert response.redirect_chain == [
        (reverse("student:my-bookings"), 302)
    ]

    booking.refresh_from_db()
    assert booking.status == status
    assert booking.status_reason is None
    assert Notification.objects.count() == 0
    assert (
        b"You are not allowed to cancel this booking."
        in response.content
    )


@pytest.mark.parametrize(
    ("auto_approval", "expected_status"),
    [
        ("false", Booking.Status.PENDING),
        ("true", Booking.Status.APPROVED),
    ],
)
def test_reschedule_updates_existing_booking(
    student_client,
    student,
    make_list_booking,
    booking_payload,
    auto_approval,
    expected_status,
):
    """Update the same booking and retain its room and members."""
    Setting.objects.update_or_create(
        setting_name="auto_approval_enabled",
        defaults={"setting_value": auto_approval},
    )

    booking = make_list_booking(student, 8, "Study")
    booking.status = Booking.Status.APPROVED
    booking.reviewed_at = timezone.now()
    booking.save()

    BookingMember.objects.create(
        booking=booking,
        student=student,
    )
    original_pk = booking.pk
    original_room_id = booking.room_id

    response = student_client.post(
        reverse("student:booking-reschedule", args=[booking.pk]),
        {
            "date": booking_payload["date"],
            "start_time": "14:00",
            "end_time": "16:00",
        },
        follow=True,
    )

    assert response.redirect_chain == [
        (reverse("student:my-bookings"), 302)
    ]

    booking.refresh_from_db()

    expected_start = timezone.make_aware(
        datetime.strptime(
            f"{booking_payload['date']} 14:00",
            "%Y-%m-%d %H:%M",
        )
    )

    assert Booking.objects.count() == 1
    assert booking.pk == original_pk
    assert booking.room_id == original_room_id
    assert booking.representative_id == student.pk
    assert booking.purpose == "Study"
    assert booking.member_count == 1
    assert booking.start_time == expected_start
    assert booking.end_time == expected_start + timedelta(hours=2)
    assert booking.status == expected_status
    assert booking.reviewed_at is None
    assert booking.reviewed_by_id is None
    assert set(
        booking.members.values_list("pk", flat=True)
    ) == {student.pk}

    assert Notification.objects.filter(
        booking=booking,
        type=Notification.Type.SUBMITTED,
    ).count() == 1

    assert f"Booking #{booking.pk} rescheduled.".encode() in response.content


def test_reschedule_conflict_preserves_original_booking(
    student_client,
    student,
    other_student,
    make_list_booking,
    booking_payload,
):
    """Keep the original schedule when the new interval conflicts."""
    booking = make_list_booking(student, 8, "My booking")
    make_list_booking(other_student, 12, "Another booking")

    original_start = booking.start_time
    original_end = booking.end_time

    response = student_client.post(
        reverse("student:booking-reschedule", args=[booking.pk]),
        {
            "date": booking_payload["date"],
            "start_time": "12:00",
            "end_time": "14:00",
        },
    )

    assert response.status_code == 200
    assert (
        "The selected time slot conflicts with an existing reservation."
        in response.context["form"].non_field_errors()
    )

    booking.refresh_from_db()
    assert booking.start_time == original_start
    assert booking.end_time == original_end
    assert booking.status == Booking.Status.PENDING
    assert Booking.objects.count() == 2
    assert Notification.objects.count() == 0


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        ("08:00", "13:00", "Maximum session duration is 4 hours."),
        (
            "07:00",
            "09:00",
            "Bookings are only allowed within official library operating "
            "hours (08:00–17:00).",
        ),
    ],
    ids=["duration-over-limit", "outside-opening-hours"],
)
def test_invalid_reschedule_preserves_original_booking(
    student_client,
    student,
    make_list_booking,
    booking_payload,
    start,
    end,
    message,
):
    """Display service errors without changing the old interval."""
    booking = make_list_booking(student, 8, "Study")
    original_start = booking.start_time
    original_end = booking.end_time

    response = student_client.post(
        reverse("student:booking-reschedule", args=[booking.pk]),
        {
            "date": booking_payload["date"],
            "start_time": start,
            "end_time": end,
        },
    )

    assert response.status_code == 200
    assert message in response.context["form"].non_field_errors()

    booking.refresh_from_db()
    assert booking.start_time == original_start
    assert booking.end_time == original_end
    assert Notification.objects.count() == 0


@pytest.mark.parametrize("method", ["get", "post"])
def test_member_cannot_reschedule_another_representative_booking(
    student_client,
    student,
    other_student,
    make_list_booking,
    booking_payload,
    method,
):
    """Only the representative may access the rescheduling operation."""
    booking = make_list_booking(other_student, 8, "Group booking")
    BookingMember.objects.create(
        booking=booking,
        student=student,
    )
    booking.member_count = 2
    booking.save(update_fields=["member_count"])
    original_start = booking.start_time

    response = getattr(student_client, method)(
        reverse("student:booking-reschedule", args=[booking.pk]),
        {
            "date": booking_payload["date"],
            "start_time": "14:00",
            "end_time": "16:00",
        },
    )

    assert response.status_code == 404

    booking.refresh_from_db()
    assert booking.start_time == original_start
    assert booking.status == Booking.Status.PENDING
    assert Notification.objects.count() == 0


@pytest.mark.parametrize(
    ("status", "already_started"),
    [
        (Booking.Status.CANCELLED, False),
        (Booking.Status.REJECTED, False),
        (Booking.Status.PENDING, True),
    ],
    ids=["cancelled", "rejected", "already-started"],
)
def test_ineligible_booking_cannot_be_rescheduled(
    student_client,
    student,
    make_list_booking,
    booking_payload,
    status,
    already_started,
):
    """Reject changes to terminal or already-started bookings."""
    booking = make_list_booking(student, 8, "Study")
    booking.status = status

    if already_started:
        booking.start_time = timezone.now() - timedelta(hours=1)
        booking.end_time = timezone.now() + timedelta(hours=1)

    booking.save()
    original_start = booking.start_time
    original_end = booking.end_time

    response = student_client.post(
        reverse("student:booking-reschedule", args=[booking.pk]),
        {
            "date": booking_payload["date"],
            "start_time": "14:00",
            "end_time": "16:00",
        },
    )

    assert response.status_code == 200
    assert (
        "You are not allowed to reschedule this booking."
        in response.context["form"].non_field_errors()
    )

    booking.refresh_from_db()
    assert booking.start_time == original_start
    assert booking.end_time == original_end
    assert booking.status == status
    assert Notification.objects.count() == 0


def test_booking_confirmation_shows_selected_room_and_representative(
    student_client, student, room, booking_payload
):
    """The modal source identifies the chosen room and authenticated representative."""
    response = student_client.get(reverse("student:booking-create"), booking_payload)

    assert response.status_code == 200
    assert response.context["selected_room"] == room
    assert b'data-modal-content' in response.content
    assert b'<input type="hidden" name="room"' in response.content
    assert student.student_code.encode() in response.content
    assert b'readonly' in response.content
    assert Booking.objects.count() == 0


def test_modal_booking_redirect_keeps_success_message(student_client, booking_payload):
    """AJAX submission returns a target; only the actual navigation consumes messages."""
    response = student_client.post(
        reverse("student:booking-create"), booking_payload,
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert response.status_code == 200
    assert response.json() == {"redirect": reverse("student:room-search")}
    booking = Booking.objects.get()
    landing = student_client.get(response.json()["redirect"])
    assert f"Booking #{booking.pk} submitted.".encode() in landing.content


def test_modal_booking_error_retains_input(student_client, other_student, booking_payload):
    """Validation errors return HTML for the open modal without dropping member input."""
    payload = {**booking_payload, "member_codes": other_student.student_code, "purpose": ""}
    response = student_client.post(
        reverse("student:booking-create"), payload, HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    assert response.context["form"].errors["purpose"]
    assert response.context["form"]["member_codes"].value() == other_student.student_code
    assert b'role="alert"' in response.content
    assert b'data-modal-content' in response.content
    assert Booking.objects.count() == 0


@pytest.mark.parametrize("operation", ["cancel", "reschedule"])
def test_modal_booking_action_returns_navigation_target(
    student_client, student, make_list_booking, booking_payload, operation
):
    """Both booking actions support the modal transport and retain success feedback."""
    booking = make_list_booking(student, 8, "Study")
    if operation == "cancel":
        payload = {"reason": "Moved online"}
    else:
        payload = {"date": booking_payload["date"], "start_time": "14:00", "end_time": "16:00"}
    response = student_client.post(
        reverse(f"student:booking-{operation}", args=[booking.pk]), payload,
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert response.status_code == 200
    assert response.json() == {"redirect": reverse("student:my-bookings")}
    landing = student_client.get(response.json()["redirect"])
    expected = "cancelled" if operation == "cancel" else "rescheduled"
    assert f"Booking #{booking.pk} {expected}.".encode() in landing.content


@pytest.mark.parametrize("category", ["all", "upcoming", "completed", "cancelled", "rejected"])
def test_personal_booking_status_filters(
    student_client, student, make_list_booking, category
):
    """Keep every state reachable, including library cancellations and rejected requests."""
    statuses = [Booking.Status.COMPLETED, Booking.Status.CANCELLED,
                Booking.Status.CANCELLED_BY_LIBRARY, Booking.Status.REJECTED,
                Booking.Status.PENDING, Booking.Status.APPROVED]
    records = {}
    for status in statuses:
        booking = make_list_booking(
            student, 10 if status == Booking.Status.APPROVED else 8, status,
        )
        booking.status = status
        booking.save(update_fields=["status"])
        records[status] = booking.pk
    expected_statuses = {
        "all": statuses,
        "upcoming": [Booking.Status.PENDING, Booking.Status.APPROVED],
        "completed": [Booking.Status.COMPLETED],
        "cancelled": [Booking.Status.CANCELLED, Booking.Status.CANCELLED_BY_LIBRARY],
        "rejected": [Booking.Status.REJECTED],
    }
    response = student_client.get(reverse("student:my-bookings"), {"status": category})
    assert response.status_code == 200
    assert response.context["selected_status"] == category
    assert {booking.pk for booking in response.context["bookings"]} == {
        records[status] for status in expected_statuses[category]
    }
    if category == "cancelled":
        assert b"Cancelled by library" in response.content


def test_search_displays_usage_without_counting_rejected_bookings(
    student_client, student, make_list_booking, booking_payload
):
    """Quota display counts each relevant booking once and excludes rejected requests."""
    completed = make_list_booking(student, 8, "Completed")
    completed.status = Booking.Status.COMPLETED
    completed.save(update_fields=["status"])
    rejected = make_list_booking(student, 8, "Rejected")
    rejected.status = Booking.Status.REJECTED
    rejected.save(update_fields=["status"])
    pending = make_list_booking(student, 10, "Pending")
    BookingMember.objects.create(booking=pending, student=student)

    response = student_client.get(reverse("student:room-search"), {
        "date": booking_payload["date"], "start_time": "14:00", "end_time": "16:00",
    })
    assert response.status_code == 200
    assert response.context["quota"]["daily"] == 4
    assert response.context["quota"]["weekly"] == 4


def test_booking_submission_enforces_csrf(student, booking_payload):
    """The JavaScript transport must not bypass the normal CSRF boundary."""
    from django.test import Client

    client = Client(enforce_csrf_checks=True)
    session = client.session
    session[SESSION_USER_KEY] = student.pk
    session.save()
    client.get(reverse("student:booking-create"), booking_payload)
    rejected = client.post(
        reverse("student:booking-create"), booking_payload,
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert rejected.status_code == 403
    assert Booking.objects.count() == 0
    accepted = client.post(
        reverse("student:booking-create"), booking_payload,
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
    )
    assert accepted.status_code == 200
    assert accepted.json() == {"redirect": reverse("student:room-search")}
    assert Booking.objects.count() == 1


@pytest.mark.parametrize(("start", "end"), [("07:59", "09:00"), ("16:00", "17:01")])
def test_search_rejects_intervals_outside_opening_hours(
    student_client, booking_payload, start, end
):
    """Do not advertise availability outside the shared library operating policy."""
    response = student_client.get(reverse("student:room-search"), {
        "date": booking_payload["date"], "start_time": start, "end_time": end,
    })
    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    assert response.context["rooms"] == []


def test_reschedule_form_prefills_iso_date_and_minute_precision(
    student_client, student, make_list_booking, booking_payload
):
    """Native date/time controls receive unambiguous values on initial display."""
    booking = make_list_booking(student, 8, "Study")
    response = student_client.get(
        reverse("student:booking-reschedule", args=[booking.pk])
    )
    assert response.status_code == 200
    assert f'value="{booking_payload["date"]}"'.encode() in response.content
    assert b'value="08:00"' in response.content
    assert b'value="10:00"' in response.content
    assert Booking.objects.get(pk=booking.pk).start_time == booking.start_time
