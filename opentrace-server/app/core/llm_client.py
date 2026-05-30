"""LLM client — supports none / ollama / openai-compatible."""

from __future__ import annotations

import logging
from typing import Literal

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

Provider = Literal["none", "ollama", "openai-compatible"]


class LLMClient:
    """Unified LLM API; errors do not propagate — callers use fallback."""

    def __init__(
        self,
        provider: Provider | None = None,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: int | None = None,
    ) -> None:
        self.provider: Provider = provider or settings.llm_provider  # type: ignore[assignment]
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.model = model or settings.llm_model
        self.api_key = api_key or settings.llm_api_key
        self.timeout = timeout or settings.llm_timeout

    @property
    def enabled(self) -> bool:
        return self.provider != "none" and bool(self.base_url) and bool(self.model)

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        """Call LLM; in none mode or on failure returns mock text without raising."""
        if self.provider == "none" or not self.enabled:
            return self._mock_response(user_prompt)

        try:
            if self.provider == "ollama":
                return self._chat_ollama(system_prompt, user_prompt)
            if self.provider == "openai-compatible":
                return self._chat_openai_compatible(system_prompt, user_prompt)
            return self._mock_response(user_prompt)
        except Exception as exc:
            logger.warning("LLM call failed (%s), falling back to mock: %s", self.provider, exc)
            return self._mock_response(user_prompt)

    def _mock_response(self, user_prompt: str) -> str:
        preview = user_prompt[:200].replace("\n", " ")
        return f"[mock] Rule-based summary from input: {preview}…"

    def _chat_ollama(self, system_prompt: str, user_prompt: str) -> str:
        prompt = f"{system_prompt}\n\n{user_prompt}"
        url = f"{self.base_url}/api/generate"
        payload = {"model": self.model, "prompt": prompt, "stream": False}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data.get("response", "")
        if not text:
            raise ValueError("Ollama returned empty response")
        return str(text).strip()

    def _chat_openai_compatible(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.base_url}/v1/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("OpenAI-compatible API returned empty choices")
        message = choices[0].get("message") or {}
        content = message.get("content", "")
        if not content:
            raise ValueError("OpenAI-compatible API returned empty content")
        return str(content).strip()


llm_client = LLMClient()
