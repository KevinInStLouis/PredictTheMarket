"""
Quick pipeline test:
    1. Extract facts from first 3 chunks of 5-7-2026.txt
    2. Score the FIRST fact against 20 representative tickers
    3. Report timing and output quality
"""
from __future__ import annotations

import time
from pathlib import Path

import fact_scorer

FILE = Path("articles/5-7-2026.txt")
TEST_TICKERS = [
    "AAPL", "MSFT", "NVDA", "JPM", "XOM",
    "WMT", "KHC", "PBR", "COIN", "C",
    "TSLA", "GOOGL", "AMZN", "META", "GS",
    "BA", "DIS", "NKE", "V", "MA",
]

print("=" * 60)
print("PIPELINE TEST")
print("=" * 60)

# Phase 1: Extract from first 3 chunks
text = FILE.read_text(encoding="utf-8")
lines = text.splitlines()
chunks = fact_scorer._chunk_text(text)
test_chunks = chunks[:3]

all_facts = []
for chunk_idx, chunk in enumerate(test_chunks):
    line_start = fact_scorer._find_line_start(chunk, lines)
    facts = fact_scorer.extract_facts_from_chunk(
        chunk, chunk_idx, str(FILE), line_start, "2026-05-07", "17:42"
    )
    all_facts.extend(facts)
    print(f"Chunk {chunk_idx}: {len(facts)} fact(s) extracted")

if not all_facts:
    print("NO FACTS EXTRACTED. Test failed.")
    exit(1)

print(f"\nTotal facts extracted from 3 chunks: {len(all_facts)}")
for i, f in enumerate(all_facts):
    print(f"  Fact {i}: {f.fact_id} | {f.description[:80]}...")

# Phase 2: Dense score first fact against 20 tickers
fact = all_facts[0]
print(f"\nScoring fact '{fact.fact_id}' against {len(TEST_TICKERS)} tickers...")
print(f"Fact: {fact.description}")

ticker_to_name = fact_scorer._get_ticker_to_name()
results = []
start = time.time()

for ticker in TEST_TICKERS:
    t0 = time.time()
    score = fact_scorer._score_one_pair(fact, ticker, ticker_to_name.get(ticker, ""))
    elapsed = time.time() - t0
    if score:
        results.append(score)
        print(f"  {ticker}: {score.score:+d} ({elapsed:.1f}s) {score.reasoning[:50]}...")
    else:
        print(f"  {ticker}: FAILED ({elapsed:.1f}s)")

total_time = time.time() - start
avg_time = total_time / len(TEST_TICKERS)

print("\n" + "=" * 60)
print("TEST SUMMARY")
print("=" * 60)
print(f"Facts extracted:     {len(all_facts)}")
print(f"Tickers scored:      {len(results)}/{len(TEST_TICKERS)}")
print(f"Total time:          {total_time:.1f}s")
print(f"Avg per call:        {avg_time:.1f}s")
print(f"Est for 2,803 tkrs:  {avg_time * 2803 / 60:.1f} minutes")
print(f"Est for full matrix: {avg_time * 2803 * len(all_facts) / 3600:.1f} hours")
print("=" * 60)
