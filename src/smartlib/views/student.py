"""Student portal view skeletons for UC-02–UC-06 and UC-10."""

from django.http import HttpRequest, HttpResponse
from django.views import View

from datetime import datetime

from django.shortcuts import render
from django.utils import timezone

from smartlib.forms_student import RoomSearchForm
from smartlib.services.room_service import RoomService, RoomValidationError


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
    """Booking submission view delegated to BookingService for UC-03 and BR-01–BR-05."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """Declare booking submission for UC-03."""
        ...


class MyBookingsView(View):
    """Student booking history view for UC-05."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Declare the student's booking list response for UC-05."""
        ...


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
