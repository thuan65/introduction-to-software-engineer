"""Local vision-language model boundary for UC-14 and UC-15."""

from abc import ABC, abstractmethod
import json
import os
from urllib import error, request
import base64
from pathlib import Path
import re
from django.conf import settings
import io
try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None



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
        self.model = model or os.getenv("VLM_MODEL", "qwen3-vl:8b")
        self.timeout_seconds = timeout_seconds

    def interpret_search(self, query: str) -> dict[str, object]:
        """Parse a natural-language room query into structured search hints (UC-14)."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return {}

        prompt = (
            "Return ONLY a JSON object with keys: "
            "capacity (int|null), floor_number (int|null), "
            "equipment_names (list[str]), keywords (list[str]), "
            "start_time (ISO-8601|null), end_time (ISO-8601|null).\n"
            "Rules: leave equipment_names and keywords as [] for broad floor/room listings. "
            "Never invent equipment or room numbers.\n"
            f"Query: {cleaned_query}"
        )
        payload = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "keep_alive": "30m",
                "options": {"temperature": 0, "num_predict": 160},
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
            raw_text = outer.get("response") or outer.get("thinking") or "{}"
            parsed = (
                raw_text
                if isinstance(raw_text, dict)
                else json.loads(str(raw_text).strip())
            )
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}

    @classmethod
    def _load_image_b64(cls, image_url: str) -> str | None:
        raw = (image_url or "").strip()
        if not raw:
            return None

        # Local path / Django /media/... URL (handles src/media/... under BASE_DIR=src)
        if not raw.startswith(("http://", "https://")):
            rel = raw.lstrip("/")
            if rel.startswith("src/"):
                rel = rel[len("src/") :]
            if rel.startswith("media/"):
                rel = rel[len("media/") :]

            raw_media_root = getattr(settings, "MEDIA_ROOT", None)
            if raw_media_root:
                media_root = Path(raw_media_root)
            else:
                base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
                media_root = base_dir / "media"

            raw_path = Path(raw)
            if raw_path.is_absolute() and raw_path.is_file():
                candidate = raw_path
            else:
                candidate = (media_root / rel).resolve()

            if candidate.is_file():
                return cls._encode_image_bytes(candidate.read_bytes())

            print(
                f"[VLM Image missing] url={raw!r} media_root={media_root!r} resolved={candidate}"
            )
            return None

        # Remote HTTP(S) URL (with basic Google Drive share-link rewrite)
        drive_match = re.search(r"drive\.google\.com/file/d/([^/]+)", raw)
        fetch_url = (
            f"https://drive.google.com/uc?export=download&id={drive_match.group(1)}"
            if drive_match
            else raw
        )
        try:
            with request.urlopen(fetch_url, timeout=10.0) as resp:
                content_type = resp.headers.get("Content-Type", "")
                if "text/html" in content_type:
                    return None
                return cls._encode_image_bytes(resp.read())
        except (error.URLError, TimeoutError, OSError):
            return None


    def answer_floor_plan_question(
        self,
        image_url: str,
        question: str,
    ) -> str:
        """Send a floor-plan image and grounded question to the local Ollama VLM (UC-15)."""
        cleaned_question = (question or "").strip()
        if not cleaned_question:
            return "Please provide a question about the floor plan."

        image_b64 = self._load_image_b64(image_url)

        def _call_chat(prompt_text: str, num_predict: int) -> dict[str, object] | str:
            user_msg: dict[str, object] = {
                "role": "user",
                "content": prompt_text,
            }
            if image_b64:
                user_msg["images"] = [image_b64]

            body: dict[str, object] = {
                "model": self.model,
                "messages": [user_msg],
                "stream": False,
                "keep_alive": "30m",
                "options": {
                    "temperature": 0.45,
                    "top_p": 0.9,
                    "repeat_penalty": 1.2,
                    "repeat_last_n": 128,
                    "num_predict": 384,
                },
            }

            payload = json.dumps(body).encode("utf-8")
            req = request.Request(
                url=f"{self.base_url}/api/chat",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            try:
                with request.urlopen(req, timeout=max(self.timeout_seconds, 90.0)) as resp:
                    raw_body = resp.read().decode("utf-8")
            except error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")
                print(f"[VLM HTTPError {exc.code}] {err_body}")
                return (
                    "The local vision model is currently unavailable. "
                    "Please refer to the listed active study rooms for this floor."
                )
            except (error.URLError, TimeoutError, OSError) as exc:
                print(f"[VLM Error {type(exc).__name__}] {exc}")
                return (
                    "The local vision model is currently unavailable. "
                    "Please refer to the listed active study rooms for this floor."
                )

            try:
                outer = json.loads(raw_body)
            except (ValueError, TypeError):
                return "Could not parse the response from the local vision model."

            if isinstance(outer, dict) and outer.get("error"):
                print(f"[VLM Ollama error] {outer.get('error')}")
                return (
                    "The local vision model is currently unavailable. "
                    "Please refer to the listed active study rooms for this floor."
                )
            return outer if isinstance(outer, dict) else {}

        outer = _call_chat(cleaned_question, num_predict=2048)
        if isinstance(outer, str):
            return outer

        message = outer.get("message") if isinstance(outer.get("message"), dict) else {}
        answer = str(message.get("content") or outer.get("response") or "").strip()

        if not answer and outer.get("done_reason") == "length":
            compact_prompt = (
                f"{cleaned_question}\n"
                "Reply in at most 4 short bullet points with no preamble."
            )
            retry = _call_chat(compact_prompt, num_predict=1024)
            if isinstance(retry, str):
                return retry
            retry_msg = retry.get("message") if isinstance(retry.get("message"), dict) else {}
            answer = str(retry_msg.get("content") or retry.get("response") or "").strip()
            outer = retry

        if not answer:
            print(
                "[VLM Empty response]",
                {
                    "model": self.model,
                    "done_reason": outer.get("done_reason"),
                    "has_thinking": bool(message.get("thinking") or outer.get("thinking")),
                    "eval_count": outer.get("eval_count"),
                },
            )
            if outer.get("done_reason") == "length":
                return (
                    "The vision model hit its output limit before finishing a reply. "
                    "Try a shorter floor-plan question."
                )
            return "No answer was returned by the local vision model."

        return answer



    @classmethod
    def _encode_image_bytes(cls, raw_bytes: bytes, max_edge: int = 1280) -> str:
        if Image is None:
            return base64.b64encode(raw_bytes).decode("ascii")

        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                if img.mode in ("RGBA", "LA") or (
                    img.mode == "P" and "transparency" in img.info
                ):
                    rgba = img.convert("RGBA")
                    bg = Image.new("RGB", rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.split()[-1])
                    work = bg
                else:
                    work = img.convert("RGB")

                width, height = work.size
                longest = max(width, height)
                if longest > max_edge:
                    scale = max_edge / float(longest)
                    work = work.resize(
                        (max(1, int(width * scale)), max(1, int(height * scale))),
                        Image.Resampling.LANCZOS,
                    )

                buf = io.BytesIO()
                work.save(buf, format="JPEG", quality=85, optimize=True)
                return base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            return base64.b64encode(raw_bytes).decode("ascii")
