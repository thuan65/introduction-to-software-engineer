"""Student portal view skeletons for UC-02–UC-06 and UC-10."""

from django.http import HttpRequest, HttpResponse
from django.views import View


class RoomSearchView(View):
    """Room search view delegated to RoomService for UC-02 and BR-04–BR-05."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Declare the available-room search response for UC-02."""
        ...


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
