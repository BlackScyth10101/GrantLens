"""
Shared Google GenAI client lifecycle and structured JSON invocation helpers
for GrantLens Week 5 asynchronous AI services.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import os
import re
from typing import Any, Dict, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel

logger = logging.getLogger("grantlens.services.gemini_client")

DEFAULT_GEMINI_MODEL = "gemini-1.5-flash"
_JSON_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def is_live_api_key(api_key: str) -> bool:
    """Return True when the provided key appears to be a genuine Google AI Studio key."""
    cleaned = api_key.strip()
    return bool(
        cleaned
        and not cleaned.startswith("AIzaSy_demo")
        and not cleaned.startswith("AIzaSy_placeholder")
        and len(cleaned) > 20
    )


def mock_fallback_enabled_from_env(default: bool = True) -> bool:
    """Read MOCK_GEMINI_FALLBACK flag from environment variables."""
    raw = os.getenv("MOCK_GEMINI_FALLBACK", str(default)).strip().lower()
    return raw in ("true", "1", "yes")


def resolve_gemini_client(
    client: Optional[Any] = None,
    api_key: Optional[str] = None,
) -> Optional[Any]:
    """Return an explicitly injected client or build one when a live API key is available."""
    if client is not None:
        return client

    resolved_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
    if not is_live_api_key(resolved_key):
        return None

    try:
        return genai.Client(api_key=resolved_key)
    except Exception as exc:
        logger.error("Failed to initialize Google GenAI client: %s", exc)
        return None


def parse_json_response(response: Any) -> Dict[str, Any]:
    """Extract and parse a JSON object from a google-genai response."""
    raw_text = getattr(response, "text", None)
    if isinstance(raw_text, str) and raw_text.strip():
        cleaned = _JSON_FENCE_RE.sub("", raw_text).strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise ValueError(f"Expected JSON object from Gemini, got {type(parsed).__name__}")
        return parsed

    parsed_obj = getattr(response, "parsed", None)
    if isinstance(parsed_obj, BaseModel):
        return parsed_obj.model_dump()
    if isinstance(parsed_obj, dict):
        return parsed_obj

    raise ValueError("Gemini response contained neither valid JSON text nor a parsed model.")


async def generate_structured_json(
    client: Any,
    model_name: str,
    contents: str,
    config: types.GenerateContentConfig,
) -> Dict[str, Any]:
    """Invoke Gemini asynchronously (or offload sync clients) and return parsed JSON."""
    aio_models = getattr(getattr(client, "aio", None), "models", None)
    aio_generate = getattr(aio_models, "generate_content", None) if aio_models is not None else None

    if aio_generate is not None and callable(aio_generate):
        maybe_coro = aio_generate(model=model_name, contents=contents, config=config)
        response = await maybe_coro if inspect.isawaitable(maybe_coro) else maybe_coro
    else:
        sync_generate = client.models.generate_content
        response = await asyncio.to_thread(
            sync_generate,
            model=model_name,
            contents=contents,
            config=config,
        )

    return parse_json_response(response)
