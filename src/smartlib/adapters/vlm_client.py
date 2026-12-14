"""Local vision-language model boundary for UC-14 and UC-15."""

from abc import ABC, abstractmethod


class IVLMClient(ABC):
    """Local VLM interface for room search and floor-plan questions."""

    @abstractmethod
    def interpret_search(self, query: str) -> dict[str, object]:
        """Declare natural-language search interpretation for UC-14."""
        ...

    @abstractmethod
    def answer_floor_plan_question(
        self,
        image_url: str,
        question: str,
    ) -> str:
        """Declare floor-plan question answering for UC-15."""
        ...


class LocalVLMClient(IVLMClient):
    """Local-only VLM adapter declaration for UC-14 and UC-15."""

    def interpret_search(self, query: str) -> dict[str, object]:
        """Declare local query interpretation for UC-14."""
        ...

    def answer_floor_plan_question(
        self,
        image_url: str,
        question: str,
    ) -> str:
        """Declare local image-based question answering for UC-15."""
        ...
