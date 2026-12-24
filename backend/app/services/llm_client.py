import json
import re
from typing import Any
import httpx
from app.core.config import get_settings

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"

PLACEHOLDER_MARKERS = (
    "your-groq",
    "your_groq",
    "your-openrouter",
    "your_openrouter",
    "your-api-key",
)
CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class LLMClientError(RuntimeError):
    """Raised when configured free LLM providers are missing, fail, or return invalid JSON."""


def _is_usable_key(api_key: str) -> bool:
    cleaned = api_key.strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    return not any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def _strip_markdown_fences(raw_text: str) -> str:
    return CODE_FENCE_RE.sub("", raw_text.strip()).strip()


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, removing markdown fences if present."""
    cleaned = _strip_markdown_fences(raw_text)
    if not cleaned:
        raise ValueError("Model returned an empty response.")

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("Model output did not contain a valid JSON object.")
        parsed = json.loads(cleaned[start : end + 1])

    if not isinstance(parsed, dict):
        raise ValueError("Expected a top-level JSON object from model.")
    return parsed


def _build_provider_list() -> list[dict[str, str]]:
    """Order configured providers based on llm_provider ('groq' or 'openrouter')."""
    settings = get_settings()
    primary = settings.llm_provider.strip().lower() or "groq"
    if primary not in {"groq", "openrouter"}:
        raise LLMClientError(
            f"Unsupported LLM_PROVIDER '{primary}'. Use 'groq' or 'openrouter'."
        )

    candidates: dict[str, dict[str, str]] = {}
    if _is_usable_key(settings.groq_api_key):
        candidates["groq"] = {
            "name": "groq",
            "url": GROQ_CHAT_URL,
            "api_key": settings.groq_api_key.strip(),
            "model": settings.groq_model.strip() or "openai/gpt-oss-20b",
        }
    if _is_usable_key(settings.openrouter_api_key):
        candidates["openrouter"] = {
            "name": "openrouter",
            "url": OPENROUTER_CHAT_URL,
            "api_key": settings.openrouter_api_key.strip(),
            "model": settings.openrouter_model.strip() or "openrouter/free",
        }

    order = ["groq", "openrouter"] if primary == "groq" else ["openrouter", "groq"]
    return [candidates[name] for name in order if name in candidates]


def _call_chat_completions(
    provider: dict[str, str],
    system_prompt: str,
    user_prompt: str,
    client: httpx.Client,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {provider['api_key']}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": provider["model"],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    response = client.post(provider["url"], headers=headers, json=payload)

    # Some free OpenRouter endpoints reject response_format; retry once without it
    if (
        provider["name"] == "openrouter"
        and response.status_code == 400
        and any(
            word in response.text.lower()
            for word in ("response_format", "json_object", "json mode")
        )
    ):
        payload.pop("response_format", None)
        response = client.post(provider["url"], headers=headers, json=payload)

    if response.status_code != 200:
        detail = response.text[:240].replace("\n", " ")
        raise RuntimeError(f"HTTP {response.status_code}: {detail}")

    body = response.json()
    choices = body.get("choices") or []
    if not choices:
        raise ValueError("Response did not include any choices.")

    content = (choices[0].get("message") or {}).get("content") or ""
    return _parse_json_object(str(content))


def generate_structured_json(
    system_prompt: str,
    user_prompt: str,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """
    Generate structured JSON using Groq and/or OpenRouter free tiers with automatic fallback.
    """
    providers = _build_provider_list()
    if not providers:
        raise LLMClientError(
            "No usable LLM API key found. Set GROQ_API_KEY and/or OPENROUTER_API_KEY in .env."
        )

    errors: list[str] = []

    def _run(client: httpx.Client) -> dict[str, Any]:
        for provider in providers:
            try:
                return _call_chat_completions(
                    provider=provider,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    client=client,
                )
            except (httpx.HTTPError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
                errors.append(f"{provider['name']} ({provider['model']}): {exc}")
        raise LLMClientError("All configured LLM providers failed: " + " | ".join(errors))

    if http_client is not None:
        return _run(http_client)

    with httpx.Client(timeout=30.0) as client:
        return _run(client)