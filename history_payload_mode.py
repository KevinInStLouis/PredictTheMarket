# history_payload_mode.py (or integrate into your main loop)
from __future__ import annotations

import pandas as pd
from pathlib import Path

from payload8 import compute_payload8, combined_score_display

def run_history_payload_mode(
    tickers: list[str],
    load_history,                  # function(ticker)->DataFrame with timestamp + close
    out_dir: str,
):
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    rows = []
    for ticker in tickers:
        df = load_history(ticker)   # must include timestamp + close (or Close)
        df = compute_payload8(df)

        # base_score: your existing left-of-decimal score source.
        # Reasonable default: if df has "base_score" column, use it; else 0.
        if "base_score" not in df.columns:
            df["base_score"] = 0

        # output row per event
        for ts, base, p8s, p8i in zip(df["timestamp"], df["base_score"], df["payload8_str"], df["payload8_int"]):
            rows.append({
                "ticker": ticker,
                "timestamp": ts,
                "base_score": base,
                "payload8_str": p8s,
                "payload8_int": int(p8i),
                "combined_score_display": combined_score_display(base, p8s),
            })

    pd.DataFrame(rows).to_csv(out_path / "history_payload8.csv", index=False)
