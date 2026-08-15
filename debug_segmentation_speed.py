"""
Test how long segmentation takes with realistic payload sizes.
"""
import json
import time
import requests

URL = "http://192.168.1.250:11434/api/generate"
MODEL = "llama3.2:3b"

def test_generate(payload_chars: int, label: str):
    # Build a payload of roughly N characters
    big_text = "Word " * (payload_chars // 5)
    
    system_prompt = """You are an expert at parsing and segmenting news articles from concatenated text.
Your task is to identify distinct articles within the provided text and extract them as separate JSON objects.
For each article, extract: title, source, date, content.
Return ONLY a JSON array."""
    
    user_prompt = f"Extract all distinct articles from the following text:\n\n---\n{big_text[:payload_chars]}\n---\n\nReturn as JSON array."
    
    payload = {
        "model": MODEL,
        "system": system_prompt,
        "prompt": user_prompt,
        "num_predict": 4096,
        "temperature": 0.1,
        "stream": False,
    }
    
    print(f"\n[{label}] Sending ~{payload_chars} chars...")
    t0 = time.perf_counter()
    try:
        resp = requests.post(URL, json=payload, timeout=(10, 600))
        resp.raise_for_status()
        data = resp.json()
        dt = time.perf_counter() - t0
        preview = (data.get("response") or "")[:80].replace("\n", " ")
        print(f"  OK in {dt:.1f}s  preview: {preview}...")
        return True, dt
    except Exception as e:
        dt = time.perf_counter() - t0
        print(f"  FAIL after {dt:.1f}s: {e}")
        return False, dt


if __name__ == "__main__":
    print("=" * 60)
    print("Segmentation speed test")
    print("=" * 60)
    
    # Test increasing sizes
    for size in [1000, 5000, 10000, 15000, 20000, 30000]:
        ok, elapsed = test_generate(size, f"{size} chars")
        if not ok:
            print("Aborting due to failure.")
            break
        if elapsed > 120:
            print(f"WARNING: {size} chars took {elapsed:.1f}s — this is too slow for batch processing")
