"""
llm_router.py

Dynamic least-loaded + failover router for multiple Ollama endpoints.
Thread-safe for use with ThreadPoolExecutor.

Instead of naive round-robin, this tracks in-flight requests per endpoint
and always sends new work to the least-busy server. If that server fails,
it falls back to the next-least-busy. Fast servers naturally receive more
assignments because they clear their queue faster.

Usage:
    from llm_router import get_router
    router = get_router()
    data = router.post_requests(payload)
    # or
    data = router.post_urllib(payload)
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

import requests


class OllamaEndpoint:
    """Single Ollama server endpoint."""

    def __init__(self, url: str, model: str):
        self.url = url.rstrip("/")
        self.model = model

    def __repr__(self) -> str:
        return f"OllamaEndpoint({self.url}, {self.model})"


class OllamaRouter:
    """
    Routes Ollama requests across multiple endpoints using least-loaded
    selection with automatic failover.
    """

    def __init__(self, endpoints: List[OllamaEndpoint]):
        if not endpoints:
            raise ValueError("At least one Ollama endpoint is required")
        self._endpoints = endpoints.copy()
        self._num_eps = len(endpoints)
        # In-flight request counters
        self._in_flight: List[int] = [0] * self._num_eps
        # Rolling average response times (seconds); None = unknown
        self._avg_times: List[Optional[float]] = [None] * self._num_eps
        self._lock = threading.Lock()

    # -----------------------------------------------------------------------
    # Internal bookkeeping
    # -----------------------------------------------------------------------
    def _pick_best(self) -> int:
        """
        Pick the endpoint index that should receive the next request.
        Uses a composite score:
            score = in_flight + (avg_time / 10)
        Lower is better. Unknown avg_time is treated as 0 (optimistic).
        """
        with self._lock:
            best_idx = 0
            best_score = float("inf")
            for i in range(self._num_eps):
                avg = self._avg_times[i] or 0.0
                score = self._in_flight[i] + (avg / 10.0)
                if score < best_score:
                    best_score = score
                    best_idx = i
            self._in_flight[best_idx] += 1
            return best_idx

    def _record_result(self, idx: int, duration: float, success: bool) -> None:
        """Update in-flight count and rolling average response time."""
        with self._lock:
            self._in_flight[idx] = max(0, self._in_flight[idx] - 1)
            if success:
                prev = self._avg_times[idx]
                if prev is None:
                    self._avg_times[idx] = duration
                else:
                    # Exponential moving average (alpha = 0.3)
                    self._avg_times[idx] = prev * 0.7 + duration * 0.3

    def _ordered_indices(self, start_idx: int) -> List[int]:
        """Return indices ordered by least-loaded, starting with start_idx."""
        with self._lock:
            scored = [
                (i, self._in_flight[i] + ((self._avg_times[i] or 0.0) / 10.0))
                for i in range(self._num_eps)
            ]
        scored.sort(key=lambda x: x[1])
        # Move start_idx to the front if it isn't already
        ordered = [i for i, _ in scored]
        if start_idx in ordered:
            ordered.remove(start_idx)
        return [start_idx] + ordered

    # -----------------------------------------------------------------------
    # Public POST interfaces
    # -----------------------------------------------------------------------
    def post_requests(
        self,
        payload: Dict[str, Any],
        timeout: tuple = (10, 600),
    ) -> Dict[str, Any]:
        """
        POST via `requests` library (used by llm_client).
        Tries least-loaded endpoint first, then falls back in order.
        """
        errors: List[str] = []
        first_idx = self._pick_best()
        indices = self._ordered_indices(first_idx)

        for idx in indices:
            ep = self._endpoints[idx]
            t0 = time.perf_counter()
            success = False
            try:
                merged = {**payload, "model": ep.model}
                resp = requests.post(
                    f"{ep.url}/api/generate",
                    json=merged,
                    timeout=timeout,
                )
                resp.raise_for_status()
                success = True
                return resp.json()
            except Exception as e:
                errors.append(f"{ep.url}: {e}")
                continue
            finally:
                self._record_result(idx, time.perf_counter() - t0, success)

        raise RuntimeError(
            f"All Ollama endpoints failed. Errors: {'; '.join(errors)}"
        )

    def post_urllib(
        self,
        payload: Dict[str, Any],
        timeout: int = 120,
    ) -> Dict[str, Any]:
        """
        POST via `urllib.request` (used by llm_model).
        Tries least-loaded endpoint first, then falls back in order.
        """
        errors: List[str] = []
        first_idx = self._pick_best()
        indices = self._ordered_indices(first_idx)

        for idx in indices:
            ep = self._endpoints[idx]
            t0 = time.perf_counter()
            success = False
            try:
                merged = {**payload, "model": ep.model}
                data = json.dumps(merged).encode("utf-8")
                req = urllib.request.Request(
                    f"{ep.url}/api/generate",
                    data=data,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    body = resp.read().decode("utf-8")
                success = True
                return json.loads(body)
            except Exception as e:
                errors.append(f"{ep.url}: {e}")
                continue
            finally:
                self._record_result(idx, time.perf_counter() - t0, success)

        raise RuntimeError(
            f"All Ollama endpoints failed. Errors: {'; '.join(errors)}"
        )

    def stats(self) -> List[Dict[str, Any]]:
        """Return human-readable stats for each endpoint."""
        with self._lock:
            return [
                {
                    "url": ep.url,
                    "model": ep.model,
                    "in_flight": self._in_flight[i],
                    "avg_response_time": self._avg_times[i],
                }
                for i, ep in enumerate(self._endpoints)
            ]

    # -----------------------------------------------------------------------
    # Parallel query — all endpoints simultaneously
    # -----------------------------------------------------------------------
    def query_all_endpoints(
        self,
        payload: Dict[str, Any],
        timeout: tuple = (10, 600),
    ) -> List[Tuple[int, Optional[Dict[str, Any]], Optional[str]]]:
        """
        Query EVERY endpoint in parallel and return all results.

        Does NOT affect in-flight counters or avg response times,
        so it can be used alongside normal routed traffic.

        Returns:
            List of (endpoint_index, response_dict_or_None, error_or_None)
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        results: List[Tuple[int, Optional[Dict[str, Any]], Optional[str]]] = [
            (i, None, "not_started") for i in range(self._num_eps)
        ]

        def _call_one(idx: int) -> Tuple[int, Optional[Dict[str, Any]], Optional[str]]:
            ep = self._endpoints[idx]
            try:
                merged = {**payload, "model": ep.model}
                resp = requests.post(
                    f"{ep.url}/api/generate",
                    json=merged,
                    timeout=timeout,
                )
                resp.raise_for_status()
                return idx, resp.json(), None
            except Exception as e:
                return idx, None, str(e)

        with ThreadPoolExecutor(max_workers=self._num_eps) as executor:
            futures = {executor.submit(_call_one, i): i for i in range(self._num_eps)}
            for future in as_completed(futures):
                idx, data, err = future.result()
                results[idx] = (idx, data, err)

        return results


# ---------------------------------------------------------------------------
# Module-level singleton (lazy init so config can be imported safely)
# ---------------------------------------------------------------------------
_router: Optional[OllamaRouter] = None
_router_lock = threading.Lock()


def get_router() -> OllamaRouter:
    """Return the singleton router, building it from config on first call."""
    global _router
    if _router is not None:
        return _router

    with _router_lock:
        if _router is not None:
            return _router

        import config

        # -------------------------------------------------------------------
        # Endpoint configuration
        # -------------------------------------------------------------------
        # Prefer config.TEXT_ENDPOINTS (new split config).
        # Falls back to config.OLLAMA_ENDPOINTS for backward compatibility.
        # Falls back further to legacy single-server config.
        # -------------------------------------------------------------------
        raw_eps = getattr(config, "TEXT_ENDPOINTS", None)
        if not raw_eps:
            raw_eps = getattr(config, "OLLAMA_ENDPOINTS", None)

        if raw_eps:
            endpoints = [
                OllamaEndpoint(url=ep["url"], model=ep["model"])
                for ep in raw_eps
            ]
        else:
            # Legacy fallback
            endpoints = [
                OllamaEndpoint(
                    url=getattr(config, "OLLAMA_URL", "http://192.168.1.250:11434").replace("/api/generate", ""),
                    model=getattr(config, "OLLAMA_MODEL", "llama3.2:3b"),
                ),
            ]

        _router = OllamaRouter(endpoints)
        return _router


def reset_router(endpoints: List[OllamaEndpoint]) -> OllamaRouter:
    """Replace the singleton router (useful for tests or runtime reconfig)."""
    global _router
    with _router_lock:
        _router = OllamaRouter(endpoints)
    return _router
