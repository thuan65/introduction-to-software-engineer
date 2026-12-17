"""Student portal view skeletons for UC-02–UC-06 and UC-10."""

from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.views import View

from django.contrib import messages

from django.shortcuts import render, redirect
from django.utils import timezone

from datetime import datetime

from smartlib.forms_student import RoomSearchForm, BookingCreateForm
from smartlib.services.room_service import RoomService, RoomValidationError

from smartlib.services.booking_service import (
    BookingConflictError,
    BookingService,
    BookingValidationError,
    PermissionDeniedError,
)

from smartlib.models import Student, User


class RoomSearchView(View):
    """Display the room-search form and available rooms."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Validate search input and delegate availability to RoomService."""
        searched = bool(request.GET)
        form = RoomSearchForm(request.GET if searched else None)
        rooms = []

        if searched and form.is_valid():
            data = form.cleaned_data

            start_time = timezone.make_aware(
                datetime.combine(data["date"], data["start_time"])
            )
            end_time = timezone.make_aware(
                datetime.combine(data["date"], data["end_time"])
            )

            equipment_ids = list(
                data["equipment"].values_list("equipment_id", flat=True)
            )

            try:
                rooms = RoomService().search_available_rooms(
                    start_time=start_time,
                    end_time=end_time,
                    capacity=data["capacity"] or 1,
                    equipment_ids=equipment_ids,
                )
            except RoomValidationError as exc:
                form.add_error(None, str(exc))

        return render(
            request,
            "student/room_search.html",
            {
                "form": form,
                "rooms": rooms,
                "searched": searched,
            },
        )


class BookingCreateView(View):
    """Display and submit a student booking request."""

    def dispatch(self, request, *args, **kwargs):
        """Require an active student profile."""
        user = getattr(request, "smartlib_user", None)

        if (
            user is None
            or not user.is_active
            or user.role != User.Role.STUDENT
        ):
            return HttpResponseForbidden(
                "Only students can submit booking requests."
            )

        self.student = Student.objects.select_related("user").filter(
            user=user
        ).first()

        if self.student is None:
            return HttpResponseForbidden(
                "Your student profile is unavailable."
            )

        return super().dispatch(request, *args, **kwargs)

    def get(self, request: HttpRequest) -> HttpResponse:
        """Prefill the booking form from room-search criteria."""
        initial = {
            key: request.GET[key]
            for key in ("room", "date", "start_time", "end_time")
            if key in request.GET
        }

        return render(
            request,
            "student/booking_form.html",
            {"form": BookingCreateForm(initial=initial)},
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Create a booking through BookingService."""
        form = BookingCreateForm(request.POST)

        if form.is_valid():
            data = form.cleaned_data

            start_time = timezone.make_aware(
                datetime.combine(data["date"], data["start_time"])
            )
            end_time = timezone.make_aware(
                datetime.combine(data["date"], data["end_time"])
            )

            members = list(data["member_codes"])

            if not any(
                member.pk == self.student.pk for member in members
            ):
                members.append(self.student)

            try:
                booking = BookingService().create_booking(
                    student=self.student,
                    room=data["room"],
                    start_time=start_time,
                    end_time=end_time,
                    members=members,
                    purpose=data["purpose"],
                )
            except (
                BookingValidationError,
                BookingConflictError,
                PermissionDeniedError,
            ) as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(
                    request,
                    f"Booking #{booking.pk} submitted. "
                    f"Status: {booking.get_status_display()}.",
                )
                return redirect("student:room-search")

        return render(
            request,
            "student/booking_form.html",
            {"form": form},
        )


class MyBookingsView(View):
    """Display bookings belonging to the current student."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """List bookings where the student is representative or member."""
        user = getattr(request, "smartlib_user", None)

        if (
            user is None
            or not user.is_active
            or user.role != User.Role.STUDENT
        ):
            return HttpResponseForbidden(
                "Only students can access this page."
            )

        student = Student.objects.filter(user=user).first()

        if student is None:
            return HttpResponseForbidden(
                "Your student profile is unavailable."
            )

        bookings = BookingService().get_student_bookings(
            student_id=student.pk
        )
        bookings = sorted(
            bookings,
            key=lambda booking: booking.start_time,
            reverse=True,
        )

        return render(
            request,
            "student/my_bookings.html",
            {"bookings": bookings},
        )


class BookingCancelView(View):
    """Student cancellation view delegated to BookingService for UC-06."""

    def post(self, request: HttpRequest, booking_id: int) -> HttpResponse:
        """Declare booking cancellation for UC-06."""
        ...


class BookingRescheduleView(View):
    """Student rescheduling view delegated to BookingService for UC-10 and BR-01–BR-05."""

    def post(self, request: HttpRequest, booking_id: int) -> HttpResponse:
        """Declare booking rescheduling for UC-10."""
        ...
