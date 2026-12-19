"""AI assistant views for UC-14–UC-16."""

import json

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views import View
from django.shortcuts import render

from smartlib.adapters.vlm_client import LocalVLMClient
from smartlib.services.ai_assistant_service import AIAssistantService
from smartlib.services.booking_service import BookingService
from smartlib.services.room_service import RoomService

from django.core.exceptions import ObjectDoesNotExist

from smartlib.models import Student, User, Floor, Room
from smartlib.services.booking_service import (
    BookingConflictError,
    BookingValidationError,
    PermissionDeniedError,
    QuotaExceededError,
)
import re



class AIBookingPromptView(View):
    """AI booking preparation/submission view delegated to AIAssistantService for UC-16."""

    service_class = AIAssistantService

    def _build_service(self) -> AIAssistantService:
        return self.service_class(
            vlm_client=LocalVLMClient(),
            room_service=RoomService(),
            booking_service=BookingService(),
        )

    def post(self, request: HttpRequest, floor_number: int) -> HttpResponse:
        """Handle floor-plan Q&A for UC-15."""
        question = ""
        if request.content_type and "application/json" in request.content_type:
            try:
                body = json.loads(request.body.decode("utf-8") or "{}")
                question = str(body.get("question", "")).strip()
            except (UnicodeDecodeError, ValueError):
                return JsonResponse({"error": "Invalid JSON payload."}, status=400)
        else:
            question = str(request.POST.get("question", "")).strip()

        if not question:
            return JsonResponse({"error": "Question is required."}, status=400)

        try:
            floor = Floor.objects.get(floor_number=floor_number)
        except Floor.DoesNotExist:
            return JsonResponse(
                {"error": f"Floor {floor_number} not found."},
                status=404,
            )

        service = self._build_service()
        answer = service.ask_floor_plan_question(floor=floor, question=question)

        unavailable_msg = "The local vision model is currently unavailable."
        is_fallback = answer.startswith(unavailable_msg)

        floor_rooms = (
            Room.objects.filter(floor=floor)
            .select_related("floor")
            .prefetch_related("equipment")
            .order_by("room_number")
        )
        search_corpus = (
            question.lower() if is_fallback else f"{question}\n{answer}".lower()
        )
        matched_rooms = [
            {
                "room_id": room.room_id,
                "floor_number": room.floor.floor_number,
                "room_number": room.room_number,
                "capacity": room.capacity,
                "status": room.status,
                "description": room.description,
                "equipment": list(room.equipment.values_list("name", flat=True)),
            }
            for room in floor_rooms
            if re.search(
                rf"(?<!\w){re.escape(room.room_number.lower())}(?!\w)",
                search_corpus,
            )
        ]

        return JsonResponse(
            {
                "floor_number": floor.floor_number,
                "question": question,
                "answer": answer,
                "matched_rooms": matched_rooms,
            }
        )



class AIAssistantIndexView(View):
    """Server-rendered AI Assistant workspace page (SCR-07)."""

    template_name = "ai/assistant.html"

    def get(self, request: HttpRequest) -> HttpResponse:
        return render(request, self.template_name)

class AISearchView(View):
    """AI room-search view delegated to AIAssistantService for UC-14."""

    service_class = AIAssistantService

    def _build_service(self) -> AIAssistantService:
        return self.service_class(
            vlm_client=LocalVLMClient(),
            room_service=RoomService(),
            booking_service=BookingService(),
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Handle natural-language room search for UC-14."""
        query = ""
        if request.content_type and "application/json" in request.content_type:
            try:
                body = json.loads(request.body.decode("utf-8") or "{}")
                query = str(body.get("query", "")).strip()
            except (UnicodeDecodeError, ValueError):
                return JsonResponse({"error": "Invalid JSON payload."}, status=400)
        else:
            query = str(request.POST.get("query", "")).strip()

        if not query:
            return JsonResponse({"error": "Query is required."}, status=400)

        service = self._build_service()
        rooms = service.search_by_natural_language(query)
        results = [
            {
                "room_id": room.room_id,
                "floor_number": room.floor.floor_number,
                "room_number": room.room_number,
                "capacity": room.capacity,
                "status": room.status,
                "description": room.description,
                "equipment": list(room.equipment.values_list("name", flat=True)),
            }
            for room in rooms
        ]
    
        return JsonResponse({"query": query, "results": results})


class FloorPlanQuestionView(View):
    """Floor-plan question view delegated to AIAssistantService for UC-15."""

    service_class = AIAssistantService

    def _build_service(self) -> AIAssistantService:
        return self.service_class(
            vlm_client=LocalVLMClient(),
            room_service=RoomService(),
            booking_service=BookingService(),
        )

    def post(self, request: HttpRequest, floor_number: int) -> HttpResponse:
        """Handle floor-plan Q&A for UC-15."""
        question = ""
        if request.content_type and "application/json" in request.content_type:
            try:
                body = json.loads(request.body.decode("utf-8") or "{}")
                question = str(body.get("question", "")).strip()
            except (UnicodeDecodeError, ValueError):
                return JsonResponse({"error": "Invalid JSON payload."}, status=400)
        else:
            question = str(request.POST.get("question", "")).strip()

        if not question:
            return JsonResponse({"error": "Question is required."}, status=400)

        try:
            floor = Floor.objects.get(floor_number=floor_number)
        except Floor.DoesNotExist:
            return JsonResponse(
                {"error": f"Floor {floor_number} not found."},
                status=404,
            )

        service = self._build_service()
        answer = service.ask_floor_plan_question(floor=floor, question=question)

        floor_rooms = (
            Room.objects.filter(floor=floor)
            .select_related("floor")
            .prefetch_related("equipment")
            .order_by("room_number")
        )
        combined_text = f"{question}\n{answer}".lower()
        matched_rooms = [
            {
                "room_id": room.room_id,
                "floor_number": room.floor.floor_number,
                "room_number": room.room_number,
                "capacity": room.capacity,
                "status": room.status,
                "description": room.description,
                "equipment": list(room.equipment.values_list("name", flat=True)),
            }
            for room in floor_rooms
            if re.search(
                rf"(?<!\w){re.escape(room.room_number.lower())}(?!\w)",
                combined_text,
            )
        ]

        return JsonResponse(
            {
                "floor_number": floor.floor_number,
                "question": question,
                "answer": answer,
                "matched_rooms": matched_rooms,
            }
        )
