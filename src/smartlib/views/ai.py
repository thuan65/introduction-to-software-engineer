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

from smartlib.models import Student, User
from smartlib.services.booking_service import (
    BookingConflictError,
    BookingValidationError,
    PermissionDeniedError,
    QuotaExceededError,
)


class AIBookingPromptView(View):
    """AI booking preparation/submission view delegated to AIAssistantService for UC-16."""

    service_class = AIAssistantService

    def _build_service(self) -> AIAssistantService:
        return self.service_class(
            vlm_client=LocalVLMClient(),
            room_service=RoomService(),
            booking_service=BookingService(),
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Create a booking via AIAssistantService -> BookingService (UC-16)."""
        smartlib_user = getattr(request, "smartlib_user", None)
        if smartlib_user is None or not smartlib_user.is_active:
            return JsonResponse({"error": "Authentication required."}, status=401)

        if smartlib_user.role != User.Role.STUDENT:
            return JsonResponse(
                {"error": "Only students can book rooms through the AI assistant."},
                status=403,
            )

        try:
            student = Student.objects.select_related("user").get(user=smartlib_user)
        except ObjectDoesNotExist:
            return JsonResponse({"error": "Student profile not found."}, status=403)

        if request.content_type and "application/json" in request.content_type:
            try:
                payload = json.loads(request.body.decode("utf-8") or "{}")
            except (UnicodeDecodeError, ValueError):
                return JsonResponse({"error": "Invalid JSON payload."}, status=400)
        else:
            payload = request.POST.dict()

        if not isinstance(payload, dict):
            return JsonResponse({"error": "Invalid booking payload."}, status=400)

        service = self._build_service()
        try:
            booking = service.prepare_ai_booking(
                student=student,
                booking_parameters=payload,
            )
        except PermissionDeniedError as exc:
            return JsonResponse({"error": str(exc)}, status=403)
        except (BookingValidationError, QuotaExceededError, ValueError, TypeError) as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        except BookingConflictError as exc:
            return JsonResponse({"error": str(exc)}, status=409)
        except ObjectDoesNotExist:
            return JsonResponse({"error": "Referenced room or member not found."}, status=404)

        return JsonResponse(
            {
                "booking_id": booking.booking_id,
                "room_id": booking.room_id,
                "status": booking.status,
                "member_count": booking.member_count,
                "start_time": booking.start_time.isoformat(),
                "end_time": booking.end_time.isoformat(),
                "purpose": booking.purpose,
            },
            status=201,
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
                "floor_number": room.floor_id,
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

    def post(self, request: HttpRequest, floor_number: int) -> HttpResponse:
        """Deferred to FR-15 task."""
        raise NotImplementedError("Floor-plan Q&A (UC-15) is not implemented yet.")
