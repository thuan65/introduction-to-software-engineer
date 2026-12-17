"""Room inventory and availability service for UC-02, UC-08, and UC-09."""

from datetime import datetime
from typing import Iterable

from django.db import IntegrityError, transaction
from django.utils import timezone

from smartlib.adapters.notification_adapter import (
    EmailNotificationSender,
    INotificationSender,
)
from smartlib.models import (
    Booking,
    Equipment,
    Floor,
    Librarian,
    MaintenancePeriod,
    Notification,
    Room,
    RoomEquipment,
    User,
)


class RoomValidationError(ValueError):
    """Raised when room or maintenance input violates domain rules."""


class RoomPermissionDeniedError(PermissionError):
    """Raised when a non-librarian or inactive user attempts room administration."""


class RoomService:
    """Room and maintenance operations; scheduling rules belong here under BR-04–BR-06."""

    def __init__(self, notifier: INotificationSender | None = None) -> None:
        """Initialize RoomService with a pluggable notification sender."""
        self.notifier = notifier or EmailNotificationSender()

    def search_available_rooms(
        self,
        start_time: datetime,
        end_time: datetime,
        capacity: int = 1,
        equipment_ids: Iterable[int] = (),
    ) -> list[Room]:
        """Return ACTIVE rooms matching capacity, equipment, and free of conflicts (UC-02/TC-08)."""
        if start_time >= end_time:
            raise RoomValidationError("End time must be later than start time.")

        conflicting_booking_room_ids = Booking.objects.filter(
            status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
            start_time__lt=end_time,
            end_time__gt=start_time,
        ).values_list("room_id", flat=True)

        maintenance_room_ids = MaintenancePeriod.objects.filter(
            start_time__lt=end_time,
            end_time__gt=start_time,
        ).values_list("room_id", flat=True)

        queryset = (
            Room.objects.filter(
                status=Room.Status.ACTIVE,
                capacity__gte=capacity,
            )
            .exclude(room_id__in=conflicting_booking_room_ids)
            .exclude(room_id__in=maintenance_room_ids)
            .select_related("floor")
            .prefetch_related("equipment")
        )

        for eq_id in equipment_ids:
            queryset = queryset.filter(equipment__equipment_id=eq_id)

        return list(queryset.distinct().order_by("floor_id", "room_number"))

    def save_room_profile(
        self, librarian: Librarian, room_data: dict[str, object]
    ) -> Room:
        """Create or update a study room profile and its equipment (UC-08, TC-31–TC-33)."""
        self._validate_librarian(librarian)

        room_id = room_data.get("room_id")
        floor_number = room_data.get("floor_number")
        room_number = str(room_data.get("room_number", "")).strip()
        capacity = room_data.get("capacity")
        description = room_data.get("description")
        photo_url = room_data.get("photo_url")
        status = room_data.get("status", Room.Status.ACTIVE)
        equipment_ids = room_data.get("equipment_ids")

        if floor_number is None or not room_number:
            raise RoomValidationError("Floor number and room number are required.")

        try:
            floor_num_int = int(floor_number)
            capacity_int = int(capacity)
        except (TypeError, ValueError) as exc:
            raise RoomValidationError(
                "Floor number and capacity must be valid integers."
            ) from exc

        if capacity_int <= 0:
            raise RoomValidationError("Room capacity must be greater than 0.")

        if status not in (Room.Status.ACTIVE, Room.Status.INACTIVE):
            raise RoomValidationError("Invalid room status.")

        with transaction.atomic():
            floor, _ = Floor.objects.get_or_create(floor_number=floor_num_int)

            duplicate_qs = Room.objects.filter(floor=floor, room_number=room_number)
            if room_id is not None:
                duplicate_qs = duplicate_qs.exclude(room_id=room_id)
            if duplicate_qs.exists():
                raise RoomValidationError(
                    f"Room {room_number} already exists on floor {floor_num_int}."
                )

            try:
                if room_id is not None:
                    room = Room.objects.select_for_update().get(room_id=room_id)
                    room.floor = floor
                    room.room_number = room_number
                    room.capacity = capacity_int
                    room.status = status
                    room.description = description
                    room.photo_url = photo_url or None
                    room.save()
                else:
                    room = Room.objects.create(
                        floor=floor,
                        room_number=room_number,
                        capacity=capacity_int,
                        status=status,
                        description=description,
                        photo_url=photo_url or None,
                    )
            except IntegrityError as exc:
                raise RoomValidationError(
                    f"Room {room_number} already exists on floor {floor_num_int}."
                ) from exc

            if equipment_ids is not None:
                RoomEquipment.objects.filter(room=room).delete()
                valid_equipment = Equipment.objects.filter(
                    equipment_id__in=equipment_ids
                )
                RoomEquipment.objects.bulk_create(
                    [RoomEquipment(room=room, equipment=eq) for eq in valid_equipment]
                )

            return room

    def disable_room(self, librarian: Librarian, room_id: int) -> None:
        """Soft-disable a room by setting status to INACTIVE while keeping history (TC-34)."""
        self._validate_librarian(librarian)

        with transaction.atomic():
            room = Room.objects.select_for_update().get(room_id=room_id)
            room.status = Room.Status.INACTIVE
            room.save(update_fields=["status"])

    def delete_room(self, librarian: Librarian, room_id: int) -> None:
        """Hard-delete a room only if it has no future active bookings (UC-08, TC-35)."""
        self._validate_librarian(librarian)

        with transaction.atomic():
            room = Room.objects.select_for_update().get(room_id=room_id)
            has_future_bookings = Booking.objects.filter(
                room=room,
                status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
                end_time__gt=timezone.now(),
            ).exists()
            if has_future_bookings:
                raise RoomValidationError(
                    "Cannot delete a room that has future active bookings. Disable it instead."
                )
            room.delete()

    def schedule_maintenance(
        self,
        librarian: Librarian,
        room_id: int,
        start_time: datetime,
        end_time: datetime,
        reason: str,
    ) -> MaintenancePeriod:
        """Schedule maintenance, cancel overlapping bookings, and enqueue emails (BR-06)."""
        self._validate_librarian(librarian)

        if not start_time or not end_time or end_time <= start_time:
            raise RoomValidationError(
                "Maintenance end time must be later than start time."
            )

        cleaned_reason = (reason or "").strip()
        if not cleaned_reason:
            raise RoomValidationError("Maintenance reason is required.")

        with transaction.atomic():
            room = Room.objects.select_for_update().get(room_id=room_id)
            maintenance = MaintenancePeriod.objects.create(
                room=room,
                start_time=start_time,
                end_time=end_time,
                reason=cleaned_reason,
            )

            overlapping_bookings = (
                Booking.objects.select_for_update()
                .select_related("representative")
                .filter(
                    room=room,
                    status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
                    start_time__lt=end_time,
                    end_time__gt=start_time,
                )
            )

            now = timezone.now()
            for booking in overlapping_bookings:
                booking.status = Booking.Status.CANCELLED_BY_LIBRARY
                booking.status_reason = cleaned_reason
                booking.updated_at = now
                booking.save(update_fields=["status", "status_reason", "updated_at"])
                self.notifier.enqueue(
                    recipient_email=booking.representative.email,
                    notification_type=Notification.Type.MAINTENANCE_CANCELLED,
                    message=(
                        f"Your booking for Room {room.room_number} "
                        f"({booking.start_time:%Y-%m-%d %H:%M} - {booking.end_time:%H:%M}) "
                        f"was cancelled due to scheduled maintenance: {cleaned_reason}"
                    ),
                    booking=booking,
                )

            return maintenance

    @staticmethod
    def _validate_librarian(librarian: Librarian) -> None:
        """Ensure the acting user is an active librarian."""
        if (
            not librarian
            or not librarian.user.is_active
            or librarian.user.role != User.Role.LIBRARIAN
        ):
            raise RoomPermissionDeniedError(
                "You are not allowed to perform librarian room operations."
            )
