"""
Vision / Sight LLM Configuration

Programs that need image understanding (screenshots, PDF pages,
charts, photos) should import this module.

Usage:
    from vision_config import VISION_ENDPOINT, vision_generate

    result = vision_generate(
        image_path="screenshot.png",
        prompt="Describe the chart in this image.",
    )
"""
from __future__ import annotations

import base64
import json
import urllib.request
from pathlib import Path
from typing import Optional, Dict, Any

import config


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------
VISION_ENDPOINT: Dict[str, str] = (
    config.VISION_ENDPOINT
    if hasattr(config, "VISION_ENDPOINT")
    else {
        "url": "http://192.168.1.210:11434",
        "model": "llava-phi3",
    }
)

VISION_URL = VISION_ENDPOINT["url"].rstrip("/")
VISION_MODEL = VISION_ENDPOINT["model"]

# Default generation params for vision tasks
VISION_MAX_TOKENS = 512
VISION_TEMPERATURE = 0.2


def _encode_image(path: Path) -> str:
    """Base64-encode an image file for Ollama vision API."""
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def vision_generate(
    prompt: str,
    image_path: Optional[Path] = None,
    image_b64: Optional[str] = None,
    max_tokens: int = VISION_MAX_TOKENS,
    temperature: float = VISION_TEMPERATURE,
    timeout: int = 300,
) -> str:
    """
    Send a vision prompt to the dedicated sight endpoint.

    Args:
        prompt: Text prompt describing what you want the model to do.
        image_path: Path to an image file (PNG/JPG).
        image_b64: Pre-encoded base64 image string (alternative to path).
        max_tokens: Max tokens to generate.
        temperature: Sampling temperature.
        timeout: Request timeout in seconds.

    Returns:
        The model's text response.

    Raises:
        RuntimeError if the request fails.
    """
    images = []
    if image_path is not None:
        images.append(_encode_image(Path(image_path)))
    elif image_b64 is not None:
        images.append(image_b64)

    payload: Dict[str, Any] = {
        "model": VISION_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "num_predict": max_tokens,
            "temperature": temperature,
        },
    }
    if images:
        payload["images"] = images

    req = urllib.request.Request(
        f"{VISION_URL}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response", "")
    except Exception as e:
        raise RuntimeError(f"Vision endpoint {VISION_URL} failed: {e}")


def vision_chat(
    messages: list,
    max_tokens: int = VISION_MAX_TOKENS,
    temperature: float = VISION_TEMPERATURE,
    timeout: int = 300,
) -> str:
    """
    Send a chat-style vision prompt to the sight endpoint.

    Args:
        messages: List of dicts like {"role": "user", "content": "...",
               "images": ["base64str"]} for vision turns.
        max_tokens: Max tokens to generate.
        temperature: Sampling temperature.
        timeout: Request timeout in seconds.

    Returns:
        The assistant's text response.
    """
    payload: Dict[str, Any] = {
        "model": VISION_MODEL,
        "messages": messages,
        "stream": False,
        "options": {
            "num_predict": max_tokens,
            "temperature": temperature,
        },
    }

    req = urllib.request.Request(
        f"{VISION_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("message", {}).get("content", "")
    except Exception as e:
        raise RuntimeError(f"Vision chat endpoint {VISION_URL} failed: {e}")
