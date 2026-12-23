"""PostgreSQL integration tests for SmartLib booking rules."""

from datetime import datetime, timedelta, timezone

import pytest
from django.db import IntegrityError, transaction

from smartlib.models import (
    Booking,
    BookingMember,
    Floor,
    Librarian,
    MaintenancePeriod,
    Notification,
    Room,
    Student,
    User,
)
from smartlib.services.booking_service import (
    BookingConflictError,
    BookingService,
    BookingValidationError,
    PermissionDeniedError,
    QuotaExceededError,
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


class TestBookingExclusionAndMaintenance:
    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "existing_status",
        [
            Booking.Status.PENDING,
            Booking.Status.APPROVED,
        ],
    )
    def test_overlapping_active_bookings_are_rejected(self, room, student, existing_status):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        other_user = User.objects.create(
            full_name="Student B",
            email="studentb@example.edu",
            role=User.Role.STUDENT,
        )
        other_student = Student.objects.create(user=other_user, student_code="S-101")

        create_raw_booking(
            room,
            other_student,
            make_datetime(day, 9),
            make_datetime(day, 11),
            existing_status,
        )

        with pytest.raises(BookingConflictError, match="conflicts"):
            BookingService().create_booking(
                student,
                room,
                make_datetime(day, 10),
                make_datetime(day, 12),
                [student],
                "Group study",
            )

        assert Booking.objects.count() == 1
        assert BookingMember.objects.count() == 0
        assert Notification.objects.count() == 0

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
    def test_database_gist_exclusion_constraint_blocks_direct_overlap(
        self, room, student, first_status, second_status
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
    def test_adjacent_bookings_are_allowed(self, room, student):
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
    def test_inactive_statuses_do_not_conflict(self, room, student, inactive_status):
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
    def test_maintenance_overlap_is_rejected(self, room, student):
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


class TestBookingValidationAndQuotas:
    @pytest.mark.django_db
    def test_create_booking_rejects_whitespace_purpose(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        service = BookingService()
        start = make_datetime(day, 9)
        end = make_datetime(day, 10)

        invalid_payloads = [
            (student, room, start, end, [student], ""),
            (student, room, start, end, [student], "   "),
            (student, room, start, end, [student], None),
            (student, room, start, start, [student], "Study"),
            (student, room, end, start, [student], "Study"),
            (student, room, None, end, [student], "Study"),
            (student, room, start, None, [student], "Study"),
            (student, None, start, end, [student], "Study"),
            (None, room, start, end, [student], "Study"),
        ]

        for rep, target_room, s_time, e_time, members, purpose in invalid_payloads:
            with pytest.raises((ValueError, BookingValidationError)):
                service.create_booking(
                    rep,
                    target_room,
                    s_time,
                    e_time,
                    members,
                    purpose,
                )

        assert Booking.objects.count() == 0
        assert BookingMember.objects.count() == 0
        assert Notification.objects.count() == 0

    @pytest.mark.django_db
    def test_create_booking_rejects_member_count_above_capacity(self, room, student):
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
    def test_daily_quota_boundary_rejects_more_than_four_hours(self, room, student):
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
    def test_weekly_quota_boundary_rejects_more_than_eight_hours(self, room, student):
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
    def test_create_booking_happy_path_persists_members_and_notification(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        extra_users = [
            User.objects.create(
                full_name=f"Member {index}",
                email=f"member{index}@example.edu",
                role=User.Role.STUDENT,
            )
            for index in range(1, 3)
        ]
        members = [student] + [
            Student.objects.create(user=user, student_code=f"S-30{index}")
            for index, user in enumerate(extra_users)
        ]

        booking = BookingService().create_booking(
            student,
            room,
            make_datetime(day, 9),
            make_datetime(day, 11),
            members,
            "Group study",
        )

        assert Booking.objects.filter(pk=booking.pk).exists()
        assert BookingMember.objects.filter(booking=booking).count() == 3
        assert Notification.objects.filter(booking=booking).count() >= 1

    @pytest.mark.django_db
    def test_create_booking_rejects_invalid_member_list(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        service = BookingService()
        extra_user = User.objects.create(
            full_name="Other Student",
            email="other@example.edu",
            role=User.Role.STUDENT,
        )
        other = Student.objects.create(user=extra_user, student_code="S-300")

        with pytest.raises(ValueError):
            service.create_booking(
                student,
                room,
                make_datetime(day, 9),
                make_datetime(day, 10),
                [],
                "Study",
            )
        with pytest.raises(ValueError):
            service.create_booking(
                student,
                room,
                make_datetime(day, 9),
                make_datetime(day, 10),
                [student, student],
                "Study",
            )
        with pytest.raises(ValueError):
            service.create_booking(
                student,
                room,
                make_datetime(day, 9),
                make_datetime(day, 10),
                [other],
                "Study",
            )

    @pytest.mark.django_db
    def test_weekly_quota_boundary_allows_exact_eight_hours(self, room, student):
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
            make_datetime(monday + timedelta(days=1), 10),
            Booking.Status.COMPLETED,
        )

        booking = BookingService().create_booking(
            student,
            room,
            make_datetime(monday + timedelta(days=2), 13),
            make_datetime(monday + timedelta(days=2), 15),
            [student],
            "Study",
        )
        assert booking.pk is not None

    @pytest.mark.django_db
    def test_single_session_boundary_allows_exact_four_hours(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        booking = BookingService().create_booking(
            student,
            room,
            make_datetime(day, 8),
            make_datetime(day, 12),
            [student],
            "Study",
        )
        assert booking.pk is not None

    @pytest.mark.django_db
    def test_single_session_boundary_rejects_more_than_four_hours(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        with pytest.raises(
            QuotaExceededError,
            match="Maximum session duration is 4 hours",
        ):
            BookingService().create_booking(
                student,
                room,
                make_datetime(day, 9),
                make_datetime(day, 14),
                [student],
                "Study",
            )

    @pytest.mark.django_db
    def test_daily_quota_boundary_allows_exact_four_hours(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        create_raw_booking(
            room,
            student,
            make_datetime(day, 8),
            make_datetime(day, 10),
            Booking.Status.COMPLETED,
        )
        booking = BookingService().create_booking(
            student,
            room,
            make_datetime(day, 10),
            make_datetime(day, 12),
            [student],
            "Study",
        )
        assert booking.pk is not None

    @pytest.mark.django_db
    def test_operating_hours_rejects_outside_08_to_17(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        service = BookingService()

        with pytest.raises(BookingValidationError, match="08:00"):
            service.create_booking(
                student,
                room,
                make_datetime(day, 7),
                make_datetime(day, 9),
                [student],
                "Too early",
            )
        with pytest.raises(BookingValidationError, match="08:00"):
            service.create_booking(
                student,
                room,
                make_datetime(day, 16),
                make_datetime(day, 18),
                [student],
                "Too late",
            )


class TestBookingLifecycleAndReview:
    @pytest.mark.django_db
    def test_cancel_own_upcoming_pending_booking_succeeds(self, room, student):
        day = datetime(2027, 12, 14, tzinfo=timezone.utc)
        service = BookingService()

        # Existing 3h booking (13:00 - 16:00) + 1h PENDING booking (09:00 - 10:00) = 4h daily limit
        create_raw_booking(
            room,
            student,
            make_datetime(day, 13),
            make_datetime(day, 16),
            Booking.Status.APPROVED,
        )
        booking = create_raw_booking(
            room,
            student,
            make_datetime(day, 9),
            make_datetime(day, 10),
            Booking.Status.PENDING,
        )

        service.cancel_booking(booking.booking_id, student)

        booking.refresh_from_db()
        assert booking.status == Booking.Status.CANCELLED
        assert Notification.objects.filter(booking=booking).count() >= 1

        rebooked = service.create_booking(
            student,
            room,
            make_datetime(day, 9),
            make_datetime(day, 10),
            [student],
            "Re-booked after cancellation",
        )
        assert rebooked.pk is not None
        assert rebooked.status == Booking.Status.PENDING

    @pytest.mark.django_db
    def test_cancel_own_upcoming_approved_booking_succeeds(self, room, student):
        day = datetime(2027, 12, 14, tzinfo=timezone.utc)
        service = BookingService()

        # Existing 3h booking (13:00 - 16:00) + 1h APPROVED booking (09:00 - 10:00) = 4h daily limit
        create_raw_booking(
            room,
            student,
            make_datetime(day, 13),
            make_datetime(day, 16),
            Booking.Status.APPROVED,
        )
        booking = create_raw_booking(
            room,
            student,
            make_datetime(day, 9),
            make_datetime(day, 10),
            Booking.Status.APPROVED,
        )

        service.cancel_booking(booking.booking_id, student)

        booking.refresh_from_db()
        assert booking.status == Booking.Status.CANCELLED
        assert Notification.objects.filter(booking=booking).count() >= 1

        rebooked = service.create_booking(
            student,
            room,
            make_datetime(day, 9),
            make_datetime(day, 10),
            [student],
            "Re-booked after cancellation",
        )
        assert rebooked.pk is not None
        assert rebooked.status == Booking.Status.PENDING

    @pytest.mark.django_db
    def test_cancel_other_student_booking_is_rejected(self, room, student):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        booking = create_raw_booking(
            room,
            student,
            make_datetime(day, 9),
            make_datetime(day, 10),
            Booking.Status.PENDING,
        )
        other_user = User.objects.create(
            full_name="Other Student",
            email="other-cancel@example.edu",
            role=User.Role.STUDENT,
        )
        other = Student.objects.create(user=other_user, student_code="S-400")

        with pytest.raises(PermissionDeniedError, match="not allowed to cancel"):
            BookingService().cancel_booking(booking.booking_id, other)

    @pytest.mark.django_db
    def test_cancel_past_or_terminal_booking_is_rejected(self, room, student):
        # TC-27
        now = datetime.now(timezone.utc)
        past_day = now - timedelta(days=1)
        future_day = now + timedelta(days=1)
        service = BookingService()

        past = create_raw_booking(
            room,
            student,
            make_datetime(past_day, 9),
            make_datetime(past_day, 10),
            Booking.Status.PENDING,
        )
        cancelled = create_raw_booking(
            room,
            student,
            make_datetime(future_day, 13),
            make_datetime(future_day, 14),
            Booking.Status.CANCELLED,
        )

        rejected = create_raw_booking(
            room,
            student,
            make_datetime(future_day, 15),
            make_datetime(future_day, 16),
            Booking.Status.REJECTED,
        )

        with pytest.raises(PermissionDeniedError, match="not allowed to cancel"):
            service.cancel_booking(past.booking_id, student)
        with pytest.raises(PermissionDeniedError, match="not allowed to cancel"):
            service.cancel_booking(cancelled.booking_id, student)
        with pytest.raises(PermissionDeniedError, match="not allowed to cancel"):
            service.cancel_booking(rejected.booking_id, student)

    @pytest.mark.django_db
    def test_review_booking_approve_pending_succeeds(self, room, student, librarian):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        booking = create_raw_booking(
            room,
            student,
            make_datetime(day, 9),
            make_datetime(day, 10),
            Booking.Status.PENDING,
        )

        BookingService().review_booking(booking.booking_id, librarian, approve=True)

        booking.refresh_from_db()
        assert booking.status == Booking.Status.APPROVED
        assert booking.reviewed_by == librarian
        assert booking.reviewed_at is not None
        assert Notification.objects.filter(booking=booking).count() >= 1

    @pytest.mark.django_db
    def test_review_booking_reject_with_reason_succeeds_and_blank_fails(
        self, room, student, librarian
    ):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        blank_booking = create_raw_booking(
            room,
            student,
            make_datetime(day, 9),
            make_datetime(day, 10),
            Booking.Status.PENDING,
        )

        with pytest.raises(BookingValidationError, match="Rejection reason is required"):
            BookingService().review_booking(
                blank_booking.booking_id, librarian, approve=False, reason="   "
            )

        reject_booking = create_raw_booking(
            room,
            student,
            make_datetime(day, 11),
            make_datetime(day, 12),
            Booking.Status.PENDING,
        )
        BookingService().review_booking(
            reject_booking.booking_id,
            librarian,
            approve=False,
            reason="Room unavailable",
        )

        reject_booking.refresh_from_db()
        assert reject_booking.status == Booking.Status.REJECTED
        assert reject_booking.status_reason == "Room unavailable"
        assert Notification.objects.filter(booking=reject_booking).count() >= 1

    @pytest.mark.django_db
    def test_review_already_processed_booking_is_rejected(self, room, student, librarian):
        day = datetime(2026, 12, 14, tzinfo=timezone.utc)
        booking = create_raw_booking(
            room,
            student,
            make_datetime(day, 9),
            make_datetime(day, 10),
            Booking.Status.APPROVED,
        )

        with pytest.raises(
            BookingValidationError,
            match="This request has already been processed",
        ):
            BookingService().review_booking(booking.booking_id, librarian, approve=True)
