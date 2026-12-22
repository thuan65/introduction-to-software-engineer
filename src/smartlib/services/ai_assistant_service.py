"""AI-assisted room discovery and booking declarations for UC-14–UC-16."""

from datetime import datetime
import re

from django.db.models import Q

from smartlib.adapters.vlm_client import IVLMClient
from smartlib.models import Booking, Equipment, Floor, Room, Student, User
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

    GENERIC_SEARCH_KEYWORDS = {
        "about",
        "all",
        "available",
        "book",
        "bookable",
        "detail",
        "details",
        "find",
        "floor",
        "floors",
        "give",
        "info",
        "information",
        "list",
        "room",
        "rooms",
        "search",
        "show",
        "spec",
        "specs",
        "study",
        "tell",
        "what",
        "where",
    }

    SPATIAL_INTENT_RE = re.compile(
        r"\b("
        r"floor\s*plan|map|layout|diagram|blueprint|sơ\s*đồ|bản\s*đồ|"
        r"where\s+(?:is|are)|directions?|how\s+to\s+get|wayfinding|"
        r"near|next\s+to|beside|adjacent|across\s+from|opposite|between|"
        r"hallway|corridor|stairs?|stairway|elevator|lift|exits?|entrance|"
        r"restrooms?|bathrooms?|toilets?|wc|lobby|"
        r"phòng\s*đọc|phòng\s*làm\s*việc|hành\s*lang|"
        r"cầu\s*thang|lối\s*ra|nhà\s*vệ\s*sinh"
        r")\b",
        re.IGNORECASE,
    )

    ROOM_REFERENCE_RE = re.compile(
        r"(?:\b(?:room|rooms|study\s*room|floor|level|tầng|phòng)\s*#?\s*[a-z0-9-]+\b"
        r"|\b(?:capacity|seats?|equipment|amenities|available|availability"
        r"|book|booking|reserve)\b)",
        re.IGNORECASE,
    )

    ROOM_LOOKUP_NOUN_RE = re.compile(
        r"\b(?:details?|info(?:rmation)?|specs?|specifications?|status|summary|overview)\b",
        re.IGNORECASE,
    )

    ROOM_SPECS_INTENT_RE = re.compile(
        r"\b(?:capacit(?:y|ies)|seats?|people|students?|equipment|amenities|projector|whiteboard|"
        r"tv|monitor|hdmi|pc|workstation|ac|air\s*cond|available|availability|maintenance|"
        r"status|description|notes?|details?|info|specs?)\b",
        re.IGNORECASE,
    )

    CLARIFICATION_MESSAGE = (
        "Could you clarify what you'd like to do? For example:\n"
        '• Room info / booking (UC-14/16): "Give me room 1 details" '
        'or "Find rooms for 4 seats on floor 2"\n'
        '• Floor plan / layout (UC-15): "Where is Room 201?" '
        'or "Show layout and hallways on floor 2"'
    )

    @classmethod
    def classify_intent(cls, query: str) -> str:
        """Classify into 'floor_plan', 'search', or 'clarify' using structural signals."""
        cleaned = " ".join((query or "").strip().split())
        if not cleaned:
            return "clarify"

        has_spatial = cls.SPATIAL_INTENT_RE.search(cleaned) is not None
        has_room_ref = cls.ROOM_REFERENCE_RE.search(cleaned) is not None
        has_lookup_noun = cls.ROOM_LOOKUP_NOUN_RE.search(cleaned) is not None

        if has_spatial and not (has_lookup_noun and not has_room_ref):
            return "floor_plan"
        if has_room_ref or has_lookup_noun:
            return "search"
        return "clarify"

    @staticmethod
    def _is_floor_listing_query(query: str) -> bool:
        lowered = " ".join(query.lower().split())
        has_floor = re.search(r"\b(?:floor|level|tầng)\s*\d+\b", lowered) is not None
        is_listing = (
            re.search(r"\b(?:what\s+are|list|show|all|available|which)\b.*\brooms?\b", lowered)
            is not None
        )
        has_extra_constraints = (
            re.search(
                r"\b(?:for|at\s+least|min(?:imum)?|seats?|people|students?|"
                r"projector|whiteboard|tv|monitor|hdmi|ac|quiet)\b",
                lowered,
            )
            is not None
        )
        return has_floor and is_listing and not has_extra_constraints

    @staticmethod
    def _normalize_room_token(value: str) -> str:
        """Normalize room identifiers like '01' / '1' or 'room-01' so zero-padded codes match."""
        token = (value or "").strip().lower()
        if not token:
            return ""
        if token.isdigit():
            return token.lstrip("0") or "0"
        return re.sub(r"(^|[-_])0+(?=[1-9a-z])", r"\1", token)

    @classmethod
    def _extract_room_tokens(cls, query: str) -> set[str]:
        """Extract normalized room identifiers like '1' / '01' from 'room 1' queries."""
        matches = re.findall(r"\b(?:room|phòng)\s*#?\s*([a-z0-9-]+)\b", query.lower())
        tokens: set[str] = set()
        for raw in matches:
            normalized_raw = raw.strip().lower()
            if normalized_raw:
                tokens.add(normalized_raw)
            normalized_token = cls._normalize_room_token(raw)
            if normalized_token:
                tokens.add(normalized_token)
        return tokens

    def search_by_natural_language(self, query: str) -> list[Room]:
        """Search rooms using VLM hints + grounded ORM filtering (UC-14)."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return []

        requested_rooms = self._extract_room_tokens(cleaned_query)
        hints = self.vlm_client.interpret_search(cleaned_query) or {}
        capacity = self._parse_capacity(hints, cleaned_query)
        floor_number = self._parse_floor_number(hints, cleaned_query)
        equipment_ids = self._resolve_equipment_ids(hints, cleaned_query)
        keywords = [
            kw
            for kw in self._extract_keywords(hints, cleaned_query)
            if kw.lower() not in self.GENERIC_SEARCH_KEYWORDS
        ]
        start_dt, end_dt = self._parse_time_window(hints)

        # Explicit room codes should not be dropped by guessed VLM floor/capacity hints.
        if requested_rooms:
            all_rooms = list(
                Room.objects.select_related("floor")
                .prefetch_related("equipment")
                .order_by("floor__floor_number", "room_number")
            )
            exact_matches = [
                room
                for room in all_rooms
                if room.room_number.lower() in requested_rooms
                or self._normalize_room_token(room.room_number) in requested_rooms
            ]
            if floor_number is not None:
                floor_scoped = [r for r in exact_matches if r.floor.floor_number == floor_number]
                if floor_scoped:
                    return floor_scoped
            if exact_matches:
                return exact_matches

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
            queryset = Room.objects.all().select_related("floor").prefetch_related("equipment")

        if floor_number is not None:
            queryset = queryset.filter(floor__floor_number=floor_number)

        if not (start_dt and end_dt and end_dt > start_dt):
            if capacity is not None:
                queryset = queryset.filter(capacity__gte=capacity)
            for eq_id in equipment_ids:
                queryset = queryset.filter(equipment__equipment_id=eq_id)

        base_rooms = list(queryset.distinct().order_by("floor__floor_number", "room_number"))

        if keywords and not (floor_number is not None and not equipment_ids and capacity is None):
            keyword_q = Q()
            for kw in keywords:
                keyword_q |= (
                    Q(room_number__icontains=kw)
                    | Q(description__icontains=kw)
                    | Q(equipment__name__icontains=kw)
                )
            narrowed = list(
                queryset.filter(keyword_q).distinct().order_by("floor__floor_number", "room_number")
            )
            if narrowed:
                return narrowed

        return base_rooms

    def ask_floor_plan_question(self, floor: Floor, question: str) -> str:
        """Answer a floor-plan question matched to the user's intent (UC-15)."""
        cleaned_question = (question or "").strip()
        if not cleaned_question:
            raise ValueError("Question is required.")

        active_rooms = list(
            Room.objects.filter(floor=floor, status=Room.Status.ACTIVE)
            .prefetch_related("equipment")
            .order_by("room_number")
        )
        room_numbers = [r.room_number for r in active_rooms]
        rooms_ref = ", ".join(room_numbers) if room_numbers else "none"

        image_url = floor.floor_plan_url or ""
        if not image_url:
            return (
                f"No floor-plan image is attached for Floor {floor.floor_number}. "
                f"Active room numbers: {rooms_ref}."
            )

        wants_specs = self.ROOM_SPECS_INTENT_RE.search(cleaned_question) is not None
        if wants_specs:
            room_lines = [
                (
                    f"- Room {r.room_number} (cap. {r.capacity}, "
                    f"equipment: {', '.join(r.equipment.values_list('name', flat=True)) or 'none'}"
                    f"{f', note: {r.description}' if r.description else ''})"
                )
                for r in active_rooms
            ]
            context_block = "Known DB room specs:\n" + (
                "\n".join(room_lines) if room_lines else "- (none)"
            )
            format_rule = (
                "Include requested capacity/equipment/status details concisely, "
                "and note non-bookable areas "
                "(stairs, restrooms, hallways, offices) if relevant."
            )
        else:
            context_block = (
                f"Valid active room numbers on this floor (for reference only): {rooms_ref}"
            )
            format_rule = (
                "Focus only on spatial layout, relative positions, hallways, "
                "and non-bookable areas visible on the floor plan. "
                "Do NOT list capacities, equipment, notes, or a full room "
                "inventory unless explicitly asked. Never invent room numbers."
            )

        grounded_prompt = (
            "Answer concisely in plain text (no reasoning or meta-commentary) "
            f"about Floor {floor.floor_number}.\n"
            f"{context_block}\n"
            f"{format_rule}\n"
            f"Question: {cleaned_question}"
        )

        return self.vlm_client.answer_floor_plan_question(image_url, grounded_prompt)

    def prepare_ai_booking(
        self,
        student: Student | User,
        booking_parameters: dict[str, object],
    ) -> Booking:
        """Validate and create a booking through BookingService (UC-16, BR-01–BR-05)."""
        if isinstance(student, User):
            student = Student.objects.select_related("user").get(user=student)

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
        match = re.search(r"\b(?:floor|level|tầng)\s*(\d+)\b", query, re.IGNORECASE)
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
            "a",
            "an",
            "the",
            "for",
            "with",
            "room",
            "rooms",
            "floor",
            "find",
            "search",
            "need",
            "want",
            "show",
            "me",
            "on",
            "in",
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
