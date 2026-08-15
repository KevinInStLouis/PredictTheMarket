"""
Text / Word LLM Configuration

Programs that need text generation (scoring, article analysis,
question generation, etc.) should import this module.

Usage:
    from text_config import TEXT_ENDPOINTS, get_text_router

    router = get_text_router()
    # or direct endpoint:
    url = TEXT_ENDPOINTS[0]["url"]
    model = TEXT_ENDPOINTS[0]["model"]
"""
from __future__ import annotations

from typing import List, Dict, Any

import config
from llm_router import OllamaEndpoint, OllamaRouter, get_router


# ---------------------------------------------------------------------------
# Endpoint list
# ---------------------------------------------------------------------------
TEXT_ENDPOINTS: List[Dict[str, str]] = (
    config.TEXT_ENDPOINTS
    if hasattr(config, "TEXT_ENDPOINTS")
    else [
        {"url": "http://192.168.1.250:11434", "model": "llama3.2:3b"},
    ]
)

# Convenience alias for the primary text endpoint
PRIMARY_TEXT_URL = TEXT_ENDPOINTS[0]["url"] if TEXT_ENDPOINTS else ""
PRIMARY_TEXT_MODEL = TEXT_ENDPOINTS[0]["model"] if TEXT_ENDPOINTS else ""


def get_text_router() -> OllamaRouter:
    """
    Return an OllamaRouter configured for text-generation endpoints.

    When config.DUAL_LLM_ENABLED is True, this uses all TEXT_ENDPOINTS
    for load-balanced routing.  When False, it uses only the primary
    endpoint (faster, avoids hitting the vision box).
    """
    endpoints = [
        OllamaEndpoint(url=ep["url"], model=ep["model"])
        for ep in TEXT_ENDPOINTS
    ]
    return OllamaRouter(endpoints)
