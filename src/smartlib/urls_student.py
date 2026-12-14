"""Student routes for UC-02–UC-06 and UC-10."""

from django.urls import path

from smartlib.views.student import (
    BookingCancelView,
    BookingCreateView,
    BookingRescheduleView,
    MyBookingsView,
    RoomSearchView,
)

app_name = "student"

urlpatterns = [
    path("rooms/", RoomSearchView.as_view(), name="room-search"),
    path("bookings/", MyBookingsView.as_view(), name="my-bookings"),
    path("bookings/create/", BookingCreateView.as_view(), name="booking-create"),
    path(
        "bookings/<int:booking_id>/cancel/",
        BookingCancelView.as_view(),
        name="booking-cancel",
    ),
    path(
        "bookings/<int:booking_id>/reschedule/",
        BookingRescheduleView.as_view(),
        name="booking-reschedule",
    ),
]
