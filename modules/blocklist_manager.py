"""
Shared URL blocklist manager.

Used by link_browser.py, manual_text_capture.py, and any other tool
that needs to categorize and skip unwanted URLs.

Storage: debugging/blocklist.json  (JSON with category keys)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Set, Tuple

BLOCKLIST_JSON = Path("debugging/blocklist.json")

BLOCK_CATEGORIES = ["ad", "not_useful", "broken", "paywall", "video", "other"]


def load_blocklist() -> Dict[str, Set[str]]:
    """Load categorized blocklist from JSON. Returns dict of sets."""
    if not BLOCKLIST_JSON.exists():
        return {cat: set() for cat in BLOCK_CATEGORIES}

    try:
        with open(BLOCKLIST_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {cat: set(data.get(cat, [])) for cat in BLOCK_CATEGORIES}
    except Exception:
        return {cat: set() for cat in BLOCK_CATEGORIES}


def save_blocklist(blocklist: Dict[str, Set[str]]) -> None:
    """Save categorized blocklist to JSON."""
    BLOCKLIST_JSON.parent.mkdir(parents=True, exist_ok=True)
    data = {cat: sorted(list(urls)) for cat, urls in blocklist.items()}
    with open(BLOCKLIST_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def is_blocked(url: str, blocklist: Dict[str, Set[str]]) -> Tuple[bool, str]:
    """Check if a URL is blocked. Returns (is_blocked, category)."""
    for category in BLOCK_CATEGORIES:
        if url in blocklist.get(category, set()):
            return True, category
    return False, ""


def add_to_blocklist(url: str, category: str, blocklist: Dict[str, Set[str]]) -> bool:
    """Add a URL to a blocklist category and persist."""
    if category not in BLOCK_CATEGORIES:
        return False
    blocklist[category].add(url)
    save_blocklist(blocklist)
    return True


def get_blocklist_stats(blocklist: Dict[str, Set[str]]) -> Dict[str, int]:
    """Return counts per category."""
    return {cat: len(blocklist.get(cat, set())) for cat in BLOCK_CATEGORIES}
