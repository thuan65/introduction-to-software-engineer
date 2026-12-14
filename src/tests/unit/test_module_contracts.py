"""Structural tests for the SmartLib scaffold contracts."""

from django.template.loader import get_template
from django.urls import resolve
from django.apps import apps

from smartlib import models
from smartlib.adapters.auth_adapter import IAuthAdapter, UniversityIdPAdapter
from smartlib.adapters.notification_adapter import (
    EmailNotificationSender,
    EmailOutboxWorker,
    INotificationSender,
)
from smartlib.adapters.vlm_client import IVLMClient, LocalVLMClient
from smartlib.middleware import AuthAndRBACMiddleware
from smartlib.services.ai_assistant_service import AIAssistantService
from smartlib.services.approval_strategy import (
    FCFSApprovalStrategy,
    IApprovalStrategy,
    ManualApprovalStrategy,
)
from smartlib.services.auth_service import AuthService
from smartlib.services.booking_service import BookingService
from smartlib.services.room_service import RoomService


def test_all_domain_models_are_registered():
    expected_models = {
        "User",
        "Student",
        "Librarian",
        "Floor",
        "Room",
        "Equipment",
        "RoomEquipment",
        "MaintenancePeriod",
        "Booking",
        "BookingMember",
        "Setting",
        "Notification",
    }

    assert expected_models.issubset(
        {
            model.__name__
            for model in apps.get_models()
            if model.__module__ == models.__name__
        }
    )


def test_adapter_and_service_contracts_are_importable():
    assert IAuthAdapter
    assert UniversityIdPAdapter
    assert INotificationSender
    assert EmailNotificationSender
    assert EmailOutboxWorker
    assert IVLMClient
    assert LocalVLMClient
    assert IApprovalStrategy
    assert ManualApprovalStrategy
    assert FCFSApprovalStrategy
    assert BookingService
    assert RoomService
    assert AuthService
    assert AIAssistantService


def test_presentation_routes_middleware_and_template_are_discoverable():
    assert resolve("/auth/login/")
    assert resolve("/student/rooms/")
    assert resolve("/librarian/bookings/pending/")
    assert resolve("/ai/search/")
    assert AuthAndRBACMiddleware
    assert get_template("base.html")
