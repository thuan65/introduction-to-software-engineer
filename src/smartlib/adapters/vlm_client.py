"""Local vision-language model boundary for UC-14 and UC-15."""

from abc import ABC, abstractmethod
import json
import os
from urllib import error, request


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
    """Local-only VLM adapter for UC-14 and UC-15."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self.base_url = (
            base_url
            or os.getenv("VLM_BASE_URL", "http://127.0.0.1:11434")
        ).rstrip("/")
        self.model = model or os.getenv("VLM_MODEL", "qwen2.5vl:7b")
        self.timeout_seconds = timeout_seconds

    def interpret_search(self, query: str) -> dict[str, object]:
        """Parse a natural-language room query into structured search hints (UC-14)."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return {}

        prompt = (
            "Extract room search filters from the user query as a JSON object with keys: "
            "capacity (int or null), floor_number (int or null), "
            "equipment_names (list of strings), keywords (list of strings), "
            "start_time (ISO-8601 or null), end_time (ISO-8601 or null).\n"
            f"Query: {cleaned_query}"
        )
        payload = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
            }
        ).encode("utf-8")

        req = request.Request(
            url=f"{self.base_url}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw_body = resp.read().decode("utf-8")
        except (error.URLError, TimeoutError, OSError):
            return {}

        try:
            outer = json.loads(raw_body)
            response_text = outer.get("response", "{}")
            parsed = (
                response_text
                if isinstance(response_text, dict)
                else json.loads(str(response_text))
            )
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}

    def answer_floor_plan_question(
        self,
        image_url: str,
        question: str,
    ) -> str:
        """Deferred to FR-15 task."""
        raise NotImplementedError("Floor-plan Q&A (UC-15) is not implemented yet.")
