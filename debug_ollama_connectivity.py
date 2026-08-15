"""
Comprehensive Ollama connectivity debugger.
Tests multiple network paths to diagnose routing/firewall/proxy issues.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
from pathlib import Path

RESULTS_FILE = Path("debugging/ollama_connectivity_report.json")


def test_socket(host: str, port: int, timeout: int = 3) -> dict:
    """Raw TCP socket test (IPv4 only)."""
    t0 = time.perf_counter()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((host, port))
        sock.close()
        return {
            "method": "socket",
            "host": host,
            "port": port,
            "success": result == 0,
            "error": None if result == 0 else f"connect_ex returned {result}",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as e:
        return {
            "method": "socket",
            "host": host,
            "port": port,
            "success": False,
            "error": str(e),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }


def test_urllib(host: str, port: int, timeout: int = 5) -> dict:
    """Test via urllib.request (same as check_ollama.py)."""
    import urllib.request

    url = f"http://{host}:{port}/api/tags"
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        models = body.get("models", [])
        return {
            "method": "urllib",
            "url": url,
            "success": True,
            "models": [m.get("name") for m in models],
            "error": None,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as e:
        return {
            "method": "urllib",
            "url": url,
            "success": False,
            "models": [],
            "error": str(e),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }


def test_requests(host: str, port: int, timeout: int = 5) -> dict:
    """Test via requests library (same as llm_router.py)."""
    import requests

    url = f"http://{host}:{port}/api/tags"
    t0 = time.perf_counter()
    try:
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        body = resp.json()
        models = body.get("models", [])
        return {
            "method": "requests",
            "url": url,
            "success": True,
            "models": [m.get("name") for m in models],
            "error": None,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as e:
        return {
            "method": "requests",
            "url": url,
            "success": False,
            "models": [],
            "error": str(e),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }


def test_generate(host: str, port: int, timeout: int = 10) -> dict:
    """Test actual /api/generate endpoint (same payload as llm_client)."""
    import requests

    url = f"http://{host}:{port}/api/generate"
    payload = {
        "model": "llama3.2:3b",
        "prompt": "Say hello",
        "num_predict": 10,
        "stream": False,
    }
    t0 = time.perf_counter()
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        resp.raise_for_status()
        body = resp.json()
        return {
            "method": "requests_generate",
            "url": url,
            "success": True,
            "response_preview": (body.get("response") or "")[:50],
            "error": None,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as e:
        return {
            "method": "requests_generate",
            "url": url,
            "success": False,
            "response_preview": None,
            "error": str(e),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }


def test_router() -> dict:
    """Test the actual llm_router.get_router() path."""
    t0 = time.perf_counter()
    try:
        from llm_router import get_router
        router = get_router()
        stats = router.stats()
        payload = {
            "model": "llama3.2:3b",
            "prompt": "Say hello",
            "num_predict": 10,
            "stream": False,
        }
        data = router.post_requests(payload, timeout=(5, 30))
        return {
            "method": "llm_router_post_requests",
            "success": True,
            "router_stats": stats,
            "response_preview": (data.get("response") or "")[:50],
            "error": None,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as e:
        return {
            "method": "llm_router_post_requests",
            "success": False,
            "router_stats": [],
            "response_preview": None,
            "error": str(e),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }


def main():
    print("=" * 70)
    print("  OLLAMA CONNECTIVITY DEEP DIAGNOSTIC")
    print("=" * 70)
    print()

    # Environment
    print("Environment variables:")
    for key in ["HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy"]:
        val = os.environ.get(key)
        print(f"  {key}: {val if val else '<not set>'}")
    print()

    hosts = [
        ("192.168.1.250", 11434),
        ("192.168.1.210", 11434),
    ]

    all_results = []

    for host, port in hosts:
        print(f"Testing {host}:{port} ...")
        for test_fn in [test_socket, test_urllib, test_requests, test_generate]:
            result = test_fn(host, port)
            all_results.append(result)
            status = "OK" if result["success"] else "FAIL"
            print(f"  [{status}] {result['method']:20s} {result['duration_ms']:>7.1f}ms  {result['error'] or ''}")
        print()

    print("Testing llm_router.get_router() path ...")
    router_result = test_router()
    all_results.append(router_result)
    status = "OK" if router_result["success"] else "FAIL"
    print(f"  [{status}] {router_result['method']:20s} {router_result['duration_ms']:>7.1f}ms")
    if not router_result["success"]:
        print(f"        Error: {router_result['error']}")
    print()

    # Save report
    RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "results": all_results,
    }
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)
    print(f"Report saved to: {RESULTS_FILE}")


if __name__ == "__main__":
    main()
