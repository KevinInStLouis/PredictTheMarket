# json_interpreter.py
from __future__ import annotations

import ast
import json
import re
from typing import Any, Callable, Iterable, List, Optional, Tuple, Union

JsonType = Union[dict, list]
RepairFn = Callable[[str, str], str]  # (bad_text, instruction) -> repaired_text


_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")  # ", }" or ", ]"


def strip_code_fences(text: str) -> str:
    """
    If the model answered with ```json ...```, return just the inside.
    Otherwise return original.
    """
    if not text:
        return ""
    m = _CODE_FENCE_RE.search(text)
    return m.group(1).strip() if m else text.strip()


def _balanced_spans(text: str, open_ch: str, close_ch: str) -> List[Tuple[int, int]]:
    """
    Return list of (start, end_exclusive) spans for balanced open/close pairs.
    This is a simple stack matcher and does not attempt to understand strings/escapes.
    Works well enough for extracting JSON blocks from typical LLM output.
    """
    spans: List[Tuple[int, int]] = []
    stack: List[int] = []
    for i, ch in enumerate(text):
        if ch == open_ch:
            stack.append(i)
        elif ch == close_ch and stack:
            start = stack.pop()
            spans.append((start, i + 1))
    spans.sort(key=lambda x: x[0])
    return spans


def extract_json_snippets(text: str) -> List[str]:
    """
    Extract candidate JSON snippets in appearance order.
    Includes both {...} and [...] spans.
    """
    t = strip_code_fences(text)
    spans = _balanced_spans(t, "{", "}") + _balanced_spans(t, "[", "]")
    spans.sort(key=lambda x: x[0])

    snippets: List[str] = []
    for s, e in spans:
        snippet = t[s:e].strip()
        # Quick sanity filter
        if len(snippet) >= 2 and snippet[0] in "{[" and snippet[-1] in "}]":
            snippets.append(snippet)
    return snippets


def _try_json_loads(s: str) -> Optional[JsonType]:
    try:
        obj = json.loads(s)
        if isinstance(obj, (dict, list)):
            return obj
    except Exception:
        pass
    return None


def _remove_trailing_commas(s: str) -> str:
    # Repeat until stable
    prev = None
    cur = s
    while prev != cur:
        prev = cur
        cur = _TRAILING_COMMA_RE.sub(r"\1", cur)
    return cur


def _try_python_literal(s: str) -> Optional[JsonType]:
    """
    Handle cases like:
      {'a': 1, 'b': [2,3]}
    or True/False/None
    """
    try:
        obj = ast.literal_eval(s)
        if isinstance(obj, (dict, list)):
            return obj
    except Exception:
        pass
    return None


def parse_first_json(
    text: str,
    *,
    require_dict: bool = False,
    repair_fn: Optional[RepairFn] = None,
    repair_instruction: str = "Return ONLY valid JSON.",
) -> Optional[JsonType]:
    """
    Best-effort parse:
    1) strip code fences
    2) attempt json.loads on whole text
    3) extract snippets and try json.loads
    4) repair trailing commas then json.loads
    5) ast.literal_eval fallback
    6) optional external repair_fn (e.g. ask LLM to reformat) and retry parse
    """
    if not text:
        return None

    t = strip_code_fences(text)

    # Try whole thing
    obj = _try_json_loads(t)
    if obj is not None and (not require_dict or isinstance(obj, dict)):
        return obj

    # Try snippets
    for snip in extract_json_snippets(t):
        obj = _try_json_loads(snip)
        if obj is not None and (not require_dict or isinstance(obj, dict)):
            return obj

        snip2 = _remove_trailing_commas(snip)
        obj = _try_json_loads(snip2)
        if obj is not None and (not require_dict or isinstance(obj, dict)):
            return obj

        obj = _try_python_literal(snip)
        if obj is not None and (not require_dict or isinstance(obj, dict)):
            return obj

    # Optional repair hook (heartbeat can pass an LLM-based fixer)
    if repair_fn is not None:
        repaired = repair_fn(t, repair_instruction)
        if repaired and repaired != t:
            return parse_first_json(
                repaired,
                require_dict=require_dict,
                repair_fn=None,  # avoid infinite loop
                repair_instruction=repair_instruction,
            )

    return None


def ensure_keys(obj: JsonType, keys: Iterable[str]) -> bool:
    return isinstance(obj, dict) and all(k in obj for k in keys)
