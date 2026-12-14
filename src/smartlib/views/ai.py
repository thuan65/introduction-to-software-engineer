"""AI assistant view skeletons for UC-14–UC-16."""

from django.http import HttpRequest, HttpResponse
from django.views import View


class AISearchView(View):
    """AI room-search view delegated to AIAssistantService for UC-14."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """Declare natural-language room search for UC-14."""
        ...


class FloorPlanQuestionView(View):
    """Floor-plan question view delegated to AIAssistantService for UC-15."""

    def post(self, request: HttpRequest, floor_number: int) -> HttpResponse:
        """Declare floor-plan Q&A for UC-15."""
        ...


class AIBookingPromptView(View):
    """AI booking preparation view delegated to AIAssistantService for UC-16."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """Declare booking prompt preparation for UC-16 and BR-01–BR-05."""
        ...
