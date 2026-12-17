"""Student presentation layer for search and booking workflows."""

from datetime import datetime, timedelta

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from smartlib.forms_student import (
    BookingCancelForm,
    BookingCreateForm,
    BookingRescheduleForm,
    RoomSearchForm,
)
from smartlib.models import Booking, Room, Student, User
from smartlib.services.booking_service import (
    BookingConflictError,
    BookingService,
    BookingValidationError,
    PermissionDeniedError,
)
from smartlib.services.room_service import RoomService, RoomValidationError


def _student_redirect(request, route):
    """Let modal submissions navigate without consuming flash messages twice."""
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"redirect": reverse(route)})
    return redirect(route)


def _quota_summary(request, day):
    """Present current usage; BookingService remains responsible for enforcement."""
    user = getattr(request, "smartlib_user", None)
    if not user or user.role != User.Role.STUDENT:
        return None
    student = Student.objects.filter(user=user).first()
    if student is None:
        return None
    week_start = day - timedelta(days=day.weekday())
    week_end = week_start + timedelta(days=7)
    daily = weekly = 0.0
    counted = (Booking.Status.PENDING, Booking.Status.APPROVED, Booking.Status.COMPLETED)
    for booking in BookingService().get_student_bookings(student.pk):
        if booking.status not in counted:
            continue
        booked_day = timezone.localtime(booking.start_time).date()
        hours = (booking.end_time - booking.start_time).total_seconds() / 3600
        if booked_day == day:
            daily += hours
        if week_start <= booked_day < week_end:
            weekly += hours
    return {"daily": daily, "weekly": weekly, "date": day}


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
                "quota": _quota_summary(
                    request, getattr(form, "cleaned_data", {}).get("date")
                    or timezone.localdate(),
                ),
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

        return self.render_form(request, BookingCreateForm(initial=initial))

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
                return _student_redirect(request, "student:room-search")

        return self.render_form(request, form)

    def render_form(self, request, form):
        """Keep the selected room visible in the booking confirmation."""
        selected_room = None
        if form.is_bound:
            form.is_valid()
            selected_room = form.cleaned_data.get("room")
        else:
            try:
                room_id = int(form.initial.get("room", ""))
            except (TypeError, ValueError):
                pass
            else:
                selected_room = Room.objects.select_related("floor").filter(pk=room_id).first()
        return render(
            request,
            "student/booking_form.html",
            {"form": form, "selected_room": selected_room},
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

        now = timezone.now()

        for booking in bookings:
            booking.can_cancel = (
                booking.representative_id == student.pk
                and booking.status in (
                    Booking.Status.PENDING,
                    Booking.Status.APPROVED,
                )
                and booking.start_time > now
            )

        selected_status = request.GET.get("status", "all")
        categories = (
            ("all", "All"), ("upcoming", "Upcoming"), ("completed", "Completed"),
            ("cancelled", "Cancelled"), ("rejected", "Rejected"),
        )
        if selected_status not in {key for key, _ in categories}:
            selected_status = "all"
        if selected_status == "upcoming":
            bookings = [booking for booking in bookings if booking.start_time > now
                        and booking.status in (Booking.Status.PENDING, Booking.Status.APPROVED)]
        elif selected_status == "completed":
            bookings = [booking for booking in bookings
                        if booking.status == Booking.Status.COMPLETED]
        elif selected_status == "cancelled":
            bookings = [booking for booking in bookings if booking.status in (
                Booking.Status.CANCELLED, Booking.Status.CANCELLED_BY_LIBRARY)]
        elif selected_status == "rejected":
            bookings = [booking for booking in bookings
                        if booking.status == Booking.Status.REJECTED]
        return render(
            request,
            "student/my_bookings.html",
            {"bookings": bookings, "selected_status": selected_status,
             "categories": categories},
        )


class BookingCancelView(View):
    """Display cancellation confirmation and cancel eligible bookings."""

    def dispatch(self, request, *args, **kwargs):
        """Require an active student profile."""
        user = getattr(request, "smartlib_user", None)

        if (
            user is None
            or not user.is_active
            or user.role != User.Role.STUDENT
        ):
            return HttpResponseForbidden(
                "Only students can access this page."
            )

        self.student = Student.objects.filter(user=user).first()

        if self.student is None:
            return HttpResponseForbidden(
                "Your student profile is unavailable."
            )

        return super().dispatch(request, *args, **kwargs)

    def get_owned_booking(self, booking_id):
        """Find a booking owned by the current representative."""
        return get_object_or_404(
            Booking.objects.select_related("room"),
            pk=booking_id,
            representative_id=self.student.pk,
        )

    def get(self, request: HttpRequest, booking_id: int) -> HttpResponse:
        """Show confirmation without changing the booking."""
        booking = self.get_owned_booking(booking_id)

        if (
            booking.status not in (
                Booking.Status.PENDING,
                Booking.Status.APPROVED,
            )
            or booking.start_time <= timezone.now()
        ):
            messages.error(
                request,
                "This booking can no longer be cancelled.",
            )
            return _student_redirect(request, "student:my-bookings")

        return render(
            request,
            "student/booking_cancel.html",
            {
                "booking": booking,
                "form": BookingCancelForm(),
            },
        )

    def post(self, request: HttpRequest, booking_id: int) -> HttpResponse:
        """Delegate cancellation to BookingService."""
        booking = self.get_owned_booking(booking_id)
        form = BookingCancelForm(request.POST)

        if form.is_valid():
            try:
                BookingService().cancel_booking(
                    booking_id=booking.pk,
                    student=self.student,
                    reason=form.cleaned_data["reason"],
                )
            except PermissionDeniedError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(
                    request,
                    f"Booking #{booking.pk} cancelled.",
                )

            return _student_redirect(request, "student:my-bookings")

        return render(
            request,
            "student/booking_cancel.html",
            {
                "booking": booking,
                "form": form,
            },
        )


class BookingRescheduleView(BookingCancelView):
    """Reschedule an owned booking using the existing ownership checks."""

    def get(self, request: HttpRequest, booking_id: int) -> HttpResponse:
        """Display the current date and time for editing."""
        booking = self.get_owned_booking(booking_id)

        if (
            booking.status not in (
                Booking.Status.PENDING,
                Booking.Status.APPROVED,
            )
            or booking.start_time <= timezone.now()
        ):
            messages.error(
                request,
                "This booking can no longer be rescheduled.",
            )
            return _student_redirect(request, "student:my-bookings")

        start = timezone.localtime(booking.start_time)
        end = timezone.localtime(booking.end_time)

        form = BookingRescheduleForm(
            initial={
                "date": start.date(),
                "start_time": start.time().replace(tzinfo=None),
                "end_time": end.time().replace(tzinfo=None),
            }
        )

        return render(
            request,
            "student/booking_reschedule.html",
            {"booking": booking, "form": form},
        )

    def post(self, request: HttpRequest, booking_id: int) -> HttpResponse:
        """Submit the new interval to BookingService."""
        booking = self.get_owned_booking(booking_id)
        form = BookingRescheduleForm(request.POST)

        if form.is_valid():
            data = form.cleaned_data

            start_time = timezone.make_aware(
                datetime.combine(data["date"], data["start_time"])
            )
            end_time = timezone.make_aware(
                datetime.combine(data["date"], data["end_time"])
            )

            try:
                updated = BookingService().reschedule_booking(
                    booking_id=booking.pk,
                    student=self.student,
                    start_time=start_time,
                    end_time=end_time,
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
                    f"Booking #{updated.pk} rescheduled. "
                    f"Status: {updated.get_status_display()}.",
                )
                return _student_redirect(request, "student:my-bookings")

        return render(
            request,
            "student/booking_reschedule.html",
            {"booking": booking, "form": form},
        )
