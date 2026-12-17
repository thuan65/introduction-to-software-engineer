"""Librarian portal views for UC-07–UC-09 and UC-11."""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views import View

from smartlib.models import Equipment, Room, Setting
from smartlib.services.booking_service import (
    BookingConflictError,
    BookingService,
    BookingValidationError,
    PermissionDeniedError,
)
from smartlib.services.room_service import (
    RoomPermissionDeniedError,
    RoomService,
    RoomValidationError,
)


def _get_librarian(request: HttpRequest):
    """Return the Librarian profile for the authenticated request user."""
    return request.smartlib_user.librarian_profile


def _parse_aware_datetime(raw_value: str | None):
    """Parse an ISO/HTML datetime-local string into a timezone-aware datetime."""
    if not raw_value:
        return None
    parsed = parse_datetime(raw_value)
    if parsed is None:
        return None
    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


class PendingBookingQueueView(View):
    """Pending review queue delegated to BookingService for UC-07."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Render pending bookings ordered by submission time and current approval mode."""
        booking_service = BookingService()
        pending_bookings = booking_service.get_pending_bookings()
        setting = Setting.objects.filter(setting_name="auto_approval_enabled").first()
        auto_approval_enabled = bool(setting and setting.setting_value.lower() == "true")

        return render(
            request,
            "librarian/pending_bookings.html",
            {
                "pending_bookings": pending_bookings,
                "auto_approval_enabled": auto_approval_enabled,
            },
        )


class BookingReviewView(View):
    """Booking approval/rejection view delegated to BookingService for UC-07."""

    def post(self, request: HttpRequest, booking_id: int) -> HttpResponse:
        """Approve or reject a pending booking request."""
        action = request.POST.get("action", "").strip().lower()
        reason = request.POST.get("reason", "").strip()
        approve = action == "approve"

        if action not in ("approve", "reject"):
            messages.error(request, "Invalid review action.")
            return redirect("librarian:pending-bookings")

        booking_service = BookingService()
        try:
            booking_service.review_booking(
                booking_id=booking_id,
                librarian=_get_librarian(request),
                approve=approve,
                reason=reason or None,
            )
            status_text = "approved" if approve else "rejected"
            messages.success(request, f"Booking #{booking_id} has been {status_text}.")
        except (
            BookingValidationError,
            BookingConflictError,
            PermissionDeniedError,
        ) as exc:
            messages.error(request, str(exc))

        return redirect("librarian:pending-bookings")


class ApprovalModeView(View):
    """Approval-mode setting view for UC-11 and UC-12."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """Toggle manual vs. FCFS auto-approval mode through BookingService."""
        enabled = request.POST.get("auto_approval_enabled", "").lower() in (
            "true",
            "1",
            "on",
        )
        booking_service = BookingService()
        try:
            booking_service.set_auto_approval(
                enabled=enabled,
                librarian=_get_librarian(request),
            )
            mode_label = "FCFS Auto-Approval" if enabled else "Manual Review"
            messages.success(request, f"Approval mode updated to {mode_label}.")
        except PermissionDeniedError as exc:
            messages.error(request, str(exc))

        return redirect("librarian:pending-bookings")


class RoomInventoryView(View):
    """Librarian room inventory view delegated to RoomService for UC-08."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Render the room inventory table, equipment catalog, and maintenance forms."""
        rooms = (
            Room.objects.select_related("floor")
            .prefetch_related("equipment", "maintenance_periods")
            .order_by("floor_id", "room_number")
        )
        equipments = Equipment.objects.order_by("name")
        return render(
            request,
            "librarian/room_inventory.html",
            {
                "rooms": rooms,
                "equipments": equipments,
            },
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Create or update a room profile via RoomService."""
        raw_room_id = request.POST.get("room_id", "").strip()
        equipment_ids = [
            int(eq_id)
            for eq_id in request.POST.getlist("equipment_ids")
            if eq_id.isdigit()
        ]
        room_data: dict[str, object] = {
            "room_id": int(raw_room_id) if raw_room_id.isdigit() else None,
            "floor_number": request.POST.get("floor_number"),
            "room_number": request.POST.get("room_number", ""),
            "capacity": request.POST.get("capacity"),
            "status": request.POST.get("status", Room.Status.ACTIVE),
            "description": request.POST.get("description", "").strip() or None,
            "photo_url": request.POST.get("photo_url", "").strip() or None,
            "equipment_ids": equipment_ids,
        }

        room_service = RoomService()
        try:
            room = room_service.save_room_profile(
                librarian=_get_librarian(request),
                room_data=room_data,
            )
            messages.success(
                request,
                f"Room {room.room_number} (Floor {room.floor_id}) saved successfully.",
            )
        except (RoomValidationError, RoomPermissionDeniedError) as exc:
            messages.error(request, str(exc))

        return redirect("librarian:room-inventory")


class RoomDisableView(View):
    """Soft-disable a room via RoomService for UC-08 (TC-34)."""

    def post(self, request: HttpRequest, room_id: int) -> HttpResponse:
        """Set a room's status to INACTIVE."""
        room_service = RoomService()
        try:
            room_service.disable_room(
                librarian=_get_librarian(request),
                room_id=room_id,
            )
            messages.success(request, f"Room #{room_id} has been disabled.")
        except (RoomValidationError, RoomPermissionDeniedError, Room.DoesNotExist) as exc:
            messages.error(request, str(exc))

        return redirect("librarian:room-inventory")


class RoomDeleteView(View):
    """Delete a room only when no future active bookings exist (UC-08, TC-35)."""

    def post(self, request: HttpRequest, room_id: int) -> HttpResponse:
        """Attempt to delete a room via RoomService."""
        room_service = RoomService()
        try:
            room_service.delete_room(
                librarian=_get_librarian(request),
                room_id=room_id,
            )
            messages.success(request, f"Room #{room_id} has been deleted.")
        except (RoomValidationError, RoomPermissionDeniedError, Room.DoesNotExist) as exc:
            messages.error(request, str(exc))

        return redirect("librarian:room-inventory")


class MaintenanceView(View):
    """Room maintenance view delegated to RoomService for UC-09 and BR-06."""

    def post(self, request: HttpRequest, room_id: int) -> HttpResponse:
        """Schedule a maintenance window and cancel overlapping bookings."""
        start_time = _parse_aware_datetime(request.POST.get("start_time"))
        end_time = _parse_aware_datetime(request.POST.get("end_time"))
        reason = request.POST.get("reason", "")

        room_service = RoomService()
        try:
            room_service.schedule_maintenance(
                librarian=_get_librarian(request),
                room_id=room_id,
                start_time=start_time,
                end_time=end_time,
                reason=reason,
            )
            messages.success(
                request,
                f"Maintenance scheduled for Room #{room_id}. Conflicting bookings were cancelled.",
            )
        except (RoomValidationError, RoomPermissionDeniedError, Room.DoesNotExist) as exc:
            messages.error(request, str(exc))

        return redirect("librarian:room-inventory")
