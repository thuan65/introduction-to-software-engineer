"""Librarian routes for UC-07–UC-09 and UC-11."""

from django.urls import path

from smartlib.views.librarian import (
    ApprovalModeView,
    BookingReviewView,
    MaintenanceView,
    PendingBookingQueueView,
    RoomDeleteView,
    RoomDisableView,
    RoomInventoryView,
)

app_name = "librarian"

urlpatterns = [
    path(
        "bookings/pending/", PendingBookingQueueView.as_view(), name="pending-bookings"
    ),
    path(
        "bookings/<int:booking_id>/review/",
        BookingReviewView.as_view(),
        name="booking-review",
    ),
    path("approval-mode/", ApprovalModeView.as_view(), name="approval-mode"),
    path("rooms/", RoomInventoryView.as_view(), name="room-inventory"),
    path(
        "rooms/<int:room_id>/disable/",
        RoomDisableView.as_view(),
        name="room-disable",
    ),
    path(
        "rooms/<int:room_id>/delete/",
        RoomDeleteView.as_view(),
        name="room-delete",
    ),
    path(
        "rooms/<int:room_id>/maintenance/",
        MaintenanceView.as_view(),
        name="maintenance",
    ),
]
