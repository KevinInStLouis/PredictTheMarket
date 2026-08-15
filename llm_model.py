# llm_model.py
from __future__ import annotations

import os
import json
from typing import Any, Dict, List, Optional

from llm_router import get_router

# ---- Ollama config (legacy env vars still honoured) ----
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://192.168.1.250:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

REQUEST_TIMEOUT_SECONDS = int(os.getenv("OLLAMA_TIMEOUT", "120"))


def chat_completions(
    messages: List[Dict[str, str]],
    temperature: float = 0.3,
    max_tokens: int = 300,
) -> str:
    """
    Minimal Ollama /api/generate call.
    Accepts an OpenAI-style messages list for convenience,
    but unpacks it into Ollama's native 'system' + 'prompt' format.
    Returns assistant text content.
    """
    # Unpack messages into system / prompt
    system_text = ""
    user_text = ""
    for m in messages:
        role = m.get("role", "")
        content = m.get("content", "")
        if role == "system":
            system_text = content
        elif role == "user":
            user_text = content
        elif role == "assistant":
            # If there's an assistant message in history, append it to user_text
            # so Ollama sees the conversation context in the prompt.
            user_text += f"\n\nAssistant: {content}\n\nUser: "

    payload = {
        "system": system_text,
        "prompt": user_text,
        "temperature": float(temperature),
        "num_predict": int(max_tokens),
        "stream": False,
    }

    router = get_router()
    j = router.post_urllib(payload, timeout=REQUEST_TIMEOUT_SECONDS)

    # Ollama /api/generate response shape:
    # { "response": "...", "done": true, ... }
    try:
        return (j.get("response") or "").strip()
    except Exception:
        return ""


def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    """
    Best-effort: find first {...} block and json.loads it.
    """
    if not text:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    snippet = text[start : end + 1]
    try:
        return json.loads(snippet)
    except Exception:
        return None


def ask_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 350,
) -> Optional[Dict[str, Any]]:
    """
    Ask the model to respond in JSON and return parsed dict.
    Returns None if parsing fails.
    """
    content = chat_completions(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return _extract_json_object(content)
