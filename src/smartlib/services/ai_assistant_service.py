"""AI-assisted room discovery and booking declarations for UC-14–UC-16."""

from smartlib.adapters.vlm_client import IVLMClient
from smartlib.models import Booking, Floor, Room, Student
from smartlib.services.booking_service import BookingService
from smartlib.services.room_service import RoomService


class AIAssistantService:
    """AI assistant facade; booking requests continue through BookingService under BR-01–BR-05."""

    def __init__(
        self,
        vlm_client: IVLMClient,
        room_service: RoomService,
        booking_service: BookingService,
    ) -> None:
        """Declare replaceable VLM, room, and booking dependencies for UC-14–UC-16."""
        ...

    def search_by_natural_language(self, query: str) -> list[Room]:
        """Declare natural-language room search with keyword fallback for UC-14."""
        ...

    def ask_floor_plan_question(self, floor: Floor, question: str) -> str:
        """Declare floor-plan Q&A for UC-15."""
        ...

    def prepare_ai_booking(
        self,
        student: Student,
        booking_parameters: dict[str, object],
    ) -> Booking:
        """Declare booking preparation routed through BookingService for UC-16 and BR-01–BR-05."""
        ...
