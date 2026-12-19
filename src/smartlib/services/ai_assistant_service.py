"""AI-assisted room discovery and booking declarations for UC-14–UC-16."""

from datetime import datetime
import re

from django.db.models import Q

from smartlib.adapters.vlm_client import IVLMClient
from smartlib.models import Booking, Equipment, Floor, Room, Student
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
        """Store replaceable VLM, room, and booking dependencies for UC-14–UC-16."""
        self.vlm_client = vlm_client
        self.room_service = room_service
        self.booking_service = booking_service

    def search_by_natural_language(self, query: str) -> list[Room]:
        """Search ACTIVE rooms using VLM interpretation with keyword fallback (UC-14)."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return []

        hints = self.vlm_client.interpret_search(cleaned_query) or {}
        capacity = self._parse_capacity(hints, cleaned_query)
        floor_number = self._parse_floor_number(hints, cleaned_query)
        equipment_ids = self._resolve_equipment_ids(hints, cleaned_query)
        keywords = self._extract_keywords(hints, cleaned_query)
        start_dt, end_dt = self._parse_time_window(hints)

        if start_dt and end_dt and end_dt > start_dt:
            candidates = self.room_service.search_available_rooms(
                start_time=start_dt,
                end_time=end_dt,
                capacity=capacity or 1,
                equipment_ids=equipment_ids,
            )
            candidate_ids = [room.room_id for room in candidates]
            queryset = (
                Room.objects.filter(room_id__in=candidate_ids)
                .select_related("floor")
                .prefetch_related("equipment")
            )
        else:
            queryset = (
                Room.objects.filter(status=Room.Status.ACTIVE)
                .select_related("floor")
                .prefetch_related("equipment")
            )
            if capacity is not None:
                queryset = queryset.filter(capacity__gte=capacity)
            for eq_id in equipment_ids:
                queryset = queryset.filter(equipment__equipment_id=eq_id)

        if floor_number is not None:
            queryset = queryset.filter(floor__floor_number=floor_number)

        if keywords:
            keyword_q = Q()
            for kw in keywords:
                keyword_q |= (
                    Q(room_number__icontains=kw)
                    | Q(description__icontains=kw)
                    | Q(equipment__name__icontains=kw)
                )
            filtered = queryset.filter(keyword_q).distinct()
            if filtered.exists():
                queryset = filtered

        return list(queryset.distinct().order_by("floor_id", "room_number"))

    def ask_floor_plan_question(self, floor: Floor, question: str) -> str:
        """Deferred to FR-15 task."""
        raise NotImplementedError("Floor-plan Q&A (UC-15) is not implemented yet.")

    def prepare_ai_booking(
        self,
        student: Student,
        booking_parameters: dict[str, object],
    ) -> Booking:
        """Validate and create a booking through BookingService (UC-16, BR-01–BR-05)."""
        room = self._resolve_room(booking_parameters)
        start_time = self._parse_required_datetime(booking_parameters, "start_time")
        end_time = self._parse_required_datetime(booking_parameters, "end_time")
        purpose = str(booking_parameters.get("purpose", "")).strip()
        members = self._resolve_members(student, booking_parameters)

        return self.booking_service.create_booking(
            student=student,
            room=room,
            start_time=start_time,
            end_time=end_time,
            members=members,
            purpose=purpose,
        )

    @staticmethod
    def _resolve_room(booking_parameters: dict[str, object]) -> Room:
        raw_room = booking_parameters.get("room")
        if isinstance(raw_room, Room):
            return raw_room

        room_id = booking_parameters.get("room_id")
        if room_id is not None:
            return Room.objects.get(pk=int(room_id))

        floor_number = booking_parameters.get("floor_number")
        room_number = str(booking_parameters.get("room_number", "")).strip()
        if floor_number is not None and room_number:
            return Room.objects.get(
                floor__floor_number=int(floor_number),
                room_number=room_number,
            )

        raise ValueError("Room or room_id is required.")

    @staticmethod
    def _parse_required_datetime(
        booking_parameters: dict[str, object],
        key: str,
    ) -> datetime:
        value = booking_parameters.get(key)
        if isinstance(value, datetime):
            return value
        if isinstance(value, str) and value.strip():
            return datetime.fromisoformat(value.strip())
        raise ValueError(f"{key} is required.")

    @staticmethod
    def _resolve_members(
        student: Student,
        booking_parameters: dict[str, object],
    ) -> list[Student]:
        raw_members = booking_parameters.get("members")
        if isinstance(raw_members, list) and raw_members:
            resolved: list[Student] = []
            for item in raw_members:
                if isinstance(item, Student):
                    resolved.append(item)
                else:
                    resolved.append(Student.objects.get(pk=int(item)))
            return resolved

        raw_ids = booking_parameters.get("member_ids")
        if isinstance(raw_ids, list) and raw_ids:
            return [Student.objects.get(pk=int(member_id)) for member_id in raw_ids]

        return [student]


    @staticmethod
    def _parse_capacity(hints: dict[str, object], query: str) -> int | None:
        raw_cap = hints.get("capacity")
        if isinstance(raw_cap, int) and raw_cap > 0:
            return raw_cap
        match = re.search(
            r"\b(?:for|at least|min(?:imum)?|seats?|people|students?)\s*(\d+)\b",
            query,
            re.IGNORECASE,
        )
        return int(match.group(1)) if match else None

    @staticmethod
    def _parse_floor_number(hints: dict[str, object], query: str) -> int | None:
        raw_floor = hints.get("floor_number")
        if isinstance(raw_floor, int):
            return raw_floor
        match = re.search(
            r"\b(?:floor|level)\s*(\d+)\b",
            query,
            re.IGNORECASE,
        )
        return int(match.group(1)) if match else None

    @staticmethod
    def _resolve_equipment_ids(hints: dict[str, object], query: str) -> list[int]:
        names: list[str] = []
        raw_names = hints.get("equipment_names")
        if isinstance(raw_names, list):
            names.extend(str(item).strip() for item in raw_names if str(item).strip())

        catalog = list(Equipment.objects.values_list("equipment_id", "name"))
        matched_ids: list[int] = []
        lowered_query = query.lower()
        lowered_hints = {name.lower() for name in names}

        for eq_id, eq_name in catalog:
            eq_lower = eq_name.lower()
            if eq_lower in lowered_hints or eq_lower in lowered_query:
                matched_ids.append(eq_id)
        return matched_ids

    @staticmethod
    def _extract_keywords(hints: dict[str, object], query: str) -> list[str]:
        raw_keywords = hints.get("keywords")
        if isinstance(raw_keywords, list):
            cleaned = [str(k).strip() for k in raw_keywords if str(k).strip()]
            if cleaned:
                return cleaned
        stop_words = {
            "a", "an", "the", "for", "with", "room", "rooms", "floor",
            "find", "search", "need", "want", "show", "me", "on", "in",
        }
        tokens = re.findall(r"[a-zA-Z0-9-]+", query.lower())
        return [t for t in tokens if len(t) > 2 and t not in stop_words]

    @staticmethod
    def _parse_time_window(
        hints: dict[str, object],
    ) -> tuple[datetime | None, datetime | None]:
        start_raw = hints.get("start_time")
        end_raw = hints.get("end_time")
        if not isinstance(start_raw, str) or not isinstance(end_raw, str):
            return None, None
        try:
            return datetime.fromisoformat(start_raw), datetime.fromisoformat(end_raw)
        except ValueError:
            return None, None
