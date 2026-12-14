"""Room inventory and availability service declarations for UC-02, UC-08, and UC-09."""

from datetime import datetime
from typing import Iterable

from smartlib.models import Librarian, MaintenancePeriod, Room


class RoomService:
    """Room and maintenance operations; scheduling rules belong here under BR-04–BR-06."""

    def search_available_rooms(
        self,
        start_time: datetime,
        end_time: datetime,
        capacity: int,
        equipment_ids: Iterable[int] = (),
    ) -> list[Room]:
        """Declare active-room availability search for UC-02 under BR-04 and BR-05."""
        ...

    def save_room_profile(
        self, librarian: Librarian, room_data: dict[str, object]
    ) -> Room:
        """Declare librarian room-profile management for UC-08."""
        ...

    def disable_room(self, librarian: Librarian, room_id: int) -> None:
        """Declare room soft-disable behavior for UC-08."""
        ...

    def schedule_maintenance(
        self,
        librarian: Librarian,
        room_id: int,
        start_time: datetime,
        end_time: datetime,
        reason: str,
    ) -> MaintenancePeriod:
        """Declare maintenance scheduling and affected-booking handling for UC-09 and BR-06."""
        ...
