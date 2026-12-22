"""AI assistant routes for UC-14–UC-16."""

from django.urls import path

from smartlib.views.ai import (
    AIAssistantIndexView,
    AIBookingPromptView,
    AISearchView,
    FloorPlanQuestionView,
)

app_name = "ai"

urlpatterns = [
    path("", AIAssistantIndexView.as_view(), name="index"),
    path("search/", AISearchView.as_view(), name="search"),
    path(
        "floors/<int:floor_number>/questions/",
        FloorPlanQuestionView.as_view(),
        name="floor-plan-question",
    ),
    path("booking-prompt/", AIBookingPromptView.as_view(), name="booking-prompt"),
]
