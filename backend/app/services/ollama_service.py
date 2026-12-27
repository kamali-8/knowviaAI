from typing import Any
import json
import httpx

from app.config import settings

SYSTEM_INSTRUCTION = (
    "You are KNOWVIA AI, a document question-answering assistant. "
    "Answer only using the supplied document context. "
    "Do not invent facts or use unsupported external knowledge. "
    "If the context does not contain sufficient information, clearly state that "
    "the uploaded documents do not provide enough information to answer."
)


class OllamaError(Exception):
    """Base error for Ollama communication issues."""


class OllamaUnavailableError(OllamaError):
    """Raised when the local Ollama server cannot be reached."""


class OllamaModelNotFoundError(OllamaError):
    """Raised when the configured model is not available in Ollama."""


def _model_matches(configured: str, available: list[str]) -> bool:
    configured_lower = configured.lower()
    available_lower = {name.lower() for name in available}
    if configured_lower in available_lower:
        return True
    # Match bare model names like "llama3.2" against "llama3.2:latest"
    if ":" not in configured_lower:
        if f"{configured_lower}:latest" in available_lower:
            return True
    return False


class OllamaService:
    def __init__(self) -> None:
        self.base_url = settings.OLLAMA_BASE_URL
        self.model = settings.OLLAMA_MODEL
        self.timeout_seconds = settings.OLLAMA_TIMEOUT_SECONDS

    def check_status(self) -> dict[str, Any]:
        url = f"{self.base_url}/api/tags"
        try:
            with httpx.Client(timeout=3.0) as client:
                response = client.get(url)
                response.raise_for_status()
                payload = response.json()
        except httpx.RequestError:
            return {
                "available": False,
                "model_available": False,
                "base_url": self.base_url,
                "configured_model": self.model,
                "available_models": [],
                "error": (
                    f"Ollama is not reachable at {self.base_url}. "
                    "Make sure Ollama is installed and running locally."
                ),
            }
        except Exception as exc:
            return {
                "available": False,
                "model_available": False,
                "base_url": self.base_url,
                "configured_model": self.model,
                "available_models": [],
                "error": f"Failed to inspect Ollama status: {exc}",
            }

        models_raw = payload.get("models", []) if isinstance(payload, dict) else []
        model_names = [
            str(m.get("name", "")).strip()
            for m in models_raw
            if isinstance(m, dict) and m.get("name")
        ]
        model_available = _model_matches(self.model, model_names)
        error = None
        if not model_available:
            error = (
                f"Model '{self.model}' is not installed in Ollama. "
                f"Run 'ollama pull {self.model}' to download it."
            )

        return {
            "available": True,
            "model_available": model_available,
            "base_url": self.base_url,
            "configured_model": self.model,
            "available_models": model_names,
            "error": error,
        }

    def generate_answer(self, question: str, context_blocks: list[str]) -> str:
        joined_context = "\n\n---\n\n".join(context_blocks)
        user_prompt = (
            "DOCUMENT CONTEXT:\n"
            f"{joined_context}\n\n"
            "QUESTION:\n"
            f"{question}\n\n"
            "Answer strictly using the context above. Be concise and accurate. "
            "Do not use outside knowledge. Cite source numbers like [Source 1]."
        )

        payload = {
            "model": self.model,
            "stream": True,
            "keep_alive": "15m",
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTION},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": 0.1,
                "num_ctx": 2048,
                "num_predict": 220,
            },
        }

        url = f"{self.base_url}/api/chat"
        timeout = httpx.Timeout(
            connect=10.0,
            read=float(self.timeout_seconds),
            write=15.0,
            pool=10.0,
        )
        parts: list[str] = []
        try:
            with httpx.Client(timeout=timeout) as client:
                with client.stream("POST", url, json=payload) as response:
                    if response.status_code == 404:
                        raise OllamaModelNotFoundError(
                            f"Configured Ollama model '{self.model}' was not found. "
                            f"Run 'ollama pull {self.model}'."
                        )
                    if response.status_code >= 400:
                        body = response.read().decode("utf-8", errors="ignore").strip()
                        detail = body or f"HTTP {response.status_code}"
                        raise OllamaError(f"Ollama returned an error: {detail}")

                    for line in response.iter_lines():
                        if not line:
                            continue
                        try:
                            chunk = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(chunk, dict) and chunk.get("error"):
                            raise OllamaError(f"Ollama returned an error: {chunk['error']}")
                        message = chunk.get("message", {}) if isinstance(chunk, dict) else {}
                        piece = message.get("content")
                        if piece:
                            parts.append(str(piece))
                        if isinstance(chunk, dict) and chunk.get("done"):
                            break
        except (OllamaModelNotFoundError, OllamaError):
            raise
        except httpx.TimeoutException as exc:
            raise OllamaError(
                f"Ollama stopped responding for over {self.timeout_seconds} seconds while generating an answer."
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaUnavailableError(
                f"Ollama is not reachable at {self.base_url}. "
                f"Make sure Ollama is installed and running locally ({exc})."
            ) from exc

        content = "".join(parts).strip()
        if not content:
            raise OllamaError("Ollama returned an empty response.")
        return content


ollama_service = OllamaService()
