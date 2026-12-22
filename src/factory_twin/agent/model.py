"""The language model. It runs on your own computer through Ollama, so no data leaves it."""

from __future__ import annotations

from typing import Any, Protocol

import httpx


class ModelError(RuntimeError):
    """The model did not answer in time or not in the right form."""


class ChatModel(Protocol):
    name: str

    def chat(
        self, system: str, user: str, *, seconds: float, schema: dict[str, Any] | None = None
    ) -> str: ...


class OllamaModel:
    def __init__(self, name: str, url: str, **options: Any) -> None:
        """`options` are passed on to Ollama, such as num_gpu=0 to use only the processor."""
        self.name, self.url, self.options = name, url, options

    def chat(
        self, system: str, user: str, *, seconds: float, schema: dict[str, Any] | None = None
    ) -> str:
        """With a schema, the answer is JSON that follows it."""
        if seconds <= 0:
            raise ModelError("no time left")
        body: dict[str, Any] = {
            "model": self.name,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": 400}
            | self.options,
        }
        if schema is not None:
            body["format"] = schema
        try:
            response = httpx.post(f"{self.url}/api/chat", json=body, timeout=seconds)
            if response.is_error:
                raise ModelError(f"Ollama says: {response.text[:300]}")
            return str(response.json()["message"]["content"])
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ModelError(f"{type(error).__name__}: {error}") from error
