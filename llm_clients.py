from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

from tenacity import retry, stop_after_attempt, wait_exponential

from config import settings


class LLMClient(ABC):
    @abstractmethod
    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        raise NotImplementedError


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"LLM response did not contain JSON: {text[:500]}")
    return json.loads(cleaned[start : end + 1])


class OpenAIClient(LLMClient):
    def __init__(self) -> None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")
        from openai import OpenAI

        self.client = OpenAI(api_key=settings.openai_api_key)

    @retry(wait=wait_exponential(min=1, max=20), stop=stop_after_attempt(3))
    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        response = self.client.chat.completions.create(
            model=settings.openai_model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.65,
        )
        content = response.choices[0].message.content or "{}"
        return _extract_json(content)


class GeminiClient(LLMClient):
    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini")
        from google import genai

        self.client = genai.Client(api_key=settings.gemini_api_key)

    @retry(wait=wait_exponential(min=1, max=20), stop=stop_after_attempt(3))
    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        response = self.client.models.generate_content(
            model=settings.gemini_model,
            contents=f"{system_prompt}\n\n{user_prompt}\n\nReturn only valid JSON. Do not wrap it in markdown.",
            config={"temperature": 0.65, "response_mime_type": "application/json"},
        )
        return _extract_json(response.text)


def get_llm_client() -> LLMClient:
    if settings.llm_provider == "gemini":
        return GeminiClient()
    return OpenAIClient()
