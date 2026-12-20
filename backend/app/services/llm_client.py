import json
import re
from typing import Any
import httpx
from app.core.config import get_settings

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMClientError(RuntimeError):
    """Raised when the configured LLM provider fails or returns invalid JSON."""


def _strip_markdown_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def generate_structured_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    """
    Call the configured LLM provider in deterministic JSON mode and return a parsed dict.
    Supports 'groq' (OpenAI-compatible REST via httpx) and 'gemini' (google-genai SDK).
    """
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()

    if provider == "groq":
        raw_content = _call_groq_json(
            api_key=settings.groq_api_key,
            model=settings.llm_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    elif provider == "gemini":
        raw_content = _call_gemini_json(
            api_key=settings.gemini_api_key,
            model=settings.llm_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    else:
        raise LLMClientError(f"Unsupported LLM_PROVIDER '{provider}'. Use 'groq' or 'gemini'.")

    cleaned = _strip_markdown_fences(raw_content)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMClientError(f"LLM returned malformed JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise LLMClientError("LLM JSON output must be a top-level JSON object.")
    return parsed


def _call_groq_json(api_key: str, model: str, system_prompt: str, user_prompt: str) -> str:
    if not api_key or "your-groq-api-key" in api_key:
        raise LLMClientError("GROQ_API_KEY is missing or still a placeholder in .env.")

    payload: dict[str, Any] = {
        "model": model,
        "temperature": 0.0,
        "max_completion_tokens": 2048,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(GROQ_CHAT_URL, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        raise LLMClientError(
            f"Groq API error {exc.response.status_code}: {exc.response.text}"
        ) from exc
    except httpx.RequestError as exc:
        raise LLMClientError(f"Network error contacting Groq API: {exc}") from exc

    content = data["choices"][0]["message"].get("content")
    if not content:
        raise LLMClientError("Groq API returned an empty completion.")
    return content


def _call_gemini_json(api_key: str, model: str, system_prompt: str, user_prompt: str) -> str:
    if not api_key or "your-gemini-api-key" in api_key:
        raise LLMClientError("GEMINI_API_KEY is missing or still a placeholder in .env.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.0,
            response_mime_type="application/json",
        ),
    )
    if not response.text:
        raise LLMClientError("Gemini API returned an empty completion.")
    return response.text
