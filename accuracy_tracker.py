"""
accuracy_tracker.py

Point #7 in the architecture: Track across dates — scores, relative accuracy, etc.

Given a sequence of weekly matrix CSVs (scores/YYYY-MM-DD_matrix.csv),
this module:
    1. Loads any two consecutive weeks
    2. Compares predicted direction (from total_score) vs actual price movement
    3. Computes directional accuracy, top/bottom decile returns, and spread
    4. Logs results to SQLite for longitudinal analysis
"""
from __future__ import annotations

import csv
import sqlite3
import json
from pathlib import Path
from dataclasses import dataclass
from typing import List, Dict, Optional, Any
from datetime import datetime

import config

SCORES_DIR = Path("scores")
FACTS_DB = config.RESULTS_DIR / "facts.db"


# ---------------------------------------------------------------------------
# Data classes for accuracy analysis
# ---------------------------------------------------------------------------
@dataclass
class TickerAccuracy:
    ticker: str
    prediction_week: str
    outcome_week: str
    total_score: int
    predicted_direction: str  # Up / Down / Flat
    price_start: float
    price_end: float
    return_pct: float
    actual_direction: str  # Up / Down / Flat
    prediction_correct: int  # 1 or 0


# ---------------------------------------------------------------------------
# DB Setup — accuracy_log table
# ---------------------------------------------------------------------------
def init_accuracy_db(db_path: Path = FACTS_DB) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path), timeout=30.0)
    con.execute("PRAGMA journal_mode=WAL")

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS accuracy_log (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            prediction_week TEXT,
            outcome_week TEXT,
            ticker TEXT,
            total_score INTEGER,
            predicted_direction TEXT,
            price_start REAL,
            price_end REAL,
            return_pct REAL,
            actual_direction TEXT,
            prediction_correct INTEGER,
            logged_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    con.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_accuracy_prediction_week
        ON accuracy_log(prediction_week)
        """
    )

    con.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_accuracy_ticker
        ON accuracy_log(ticker)
        """
    )

    con.commit()
    return con


# ---------------------------------------------------------------------------
# Matrix loaders
# ---------------------------------------------------------------------------
def load_matrix(date_str: str) -> List[Dict[str, Any]]:
    """Load a dated matrix CSV into a list of row dicts."""
    csv_path = SCORES_DIR / f"{date_str}_matrix.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Matrix not found: {csv_path}")

    rows = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Convert numeric fields
            cleaned: Dict[str, Any] = {}
            for k, v in row.items():
                if k in ("total_score",):
                    cleaned[k] = int(v) if v else 0
                elif k == "price":
                    cleaned[k] = float(v) if v else 0.0
                elif k.startswith("fact_"):
                    cleaned[k] = int(v) if v else 0
                else:
                    cleaned[k] = v
            rows.append(cleaned)
    return rows


def load_facts_meta(date_str: str) -> List[Dict[str, Any]]:
    """Load the companion facts JSON for a given date."""
    json_path = SCORES_DIR / f"{date_str}_facts.json"
    if not json_path.exists():
        return []
    return json.loads(json_path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Direction helpers
# ---------------------------------------------------------------------------
def _direction_from_score(score: int) -> str:
    if score > 0:
        return "Up"
    elif score < 0:
        return "Down"
    return "Flat"


def _direction_from_return(return_pct: float, threshold: float = 0.5) -> str:
    """
    Threshold in percent. 0.5% means anything between -0.5% and +0.5% is Flat.
    """
    if return_pct > threshold:
        return "Up"
    elif return_pct < -threshold:
        return "Down"
    return "Flat"


# ---------------------------------------------------------------------------
# Core accuracy computation
# ---------------------------------------------------------------------------
def compute_accuracy(
    prediction_week: str,
    outcome_week: str,
    price_threshold_pct: float = 0.5,
) -> List[TickerAccuracy]:
    """
    Compare prediction_week matrix against outcome_week matrix.
    Returns one TickerAccuracy per ticker present in both weeks.
    """
    pred_rows = {r["ticker"]: r for r in load_matrix(prediction_week)}
    out_rows = {r["ticker"]: r for r in load_matrix(outcome_week)}

    results: List[TickerAccuracy] = []
    for ticker, pred in pred_rows.items():
        if ticker not in out_rows:
            continue

        out = out_rows[ticker]
        price_start = pred.get("price", 0.0)
        price_end = out.get("price", 0.0)

        if not price_start or not price_end:
            continue

        return_pct = ((price_end - price_start) / price_start) * 100.0
        pred_dir = _direction_from_score(pred.get("total_score", 0))
        actual_dir = _direction_from_return(return_pct, price_threshold_pct)
        correct = 1 if pred_dir == actual_dir and pred_dir != "Flat" else 0

        results.append(
            TickerAccuracy(
                ticker=ticker,
                prediction_week=prediction_week,
                outcome_week=outcome_week,
                total_score=pred.get("total_score", 0),
                predicted_direction=pred_dir,
                price_start=price_start,
                price_end=price_end,
                return_pct=round(return_pct, 2),
                actual_direction=actual_dir,
                prediction_correct=correct,
            )
        )

    return results


# ---------------------------------------------------------------------------
# Aggregation / reporting
# ---------------------------------------------------------------------------
def generate_report(
    prediction_week: str,
    outcome_week: str,
    price_threshold_pct: float = 0.5,
) -> Dict[str, Any]:
    """
    Generate a full accuracy report for two consecutive weeks.
    """
    accuracies = compute_accuracy(prediction_week, outcome_week, price_threshold_pct)

    if not accuracies:
        return {"error": "No overlapping tickers with prices in both weeks"}

    # Overall directional accuracy
    non_flat = [a for a in accuracies if a.predicted_direction != "Flat"]
    correct_count = sum(a.prediction_correct for a in non_flat)
    directional_accuracy = (correct_count / len(non_flat) * 100) if non_flat else 0

    # Top / bottom decile performance
    sorted_by_score = sorted(accuracies, key=lambda x: x.total_score, reverse=True)
    decile_size = max(1, len(sorted_by_score) // 10)

    top_decile = sorted_by_score[:decile_size]
    bottom_decile = sorted_by_score[-decile_size:]

    top_avg_return = sum(a.return_pct for a in top_decile) / len(top_decile) if top_decile else 0
    bottom_avg_return = sum(a.return_pct for a in bottom_decile) / len(bottom_decile) if bottom_decile else 0
    spread = top_avg_return - bottom_avg_return

    # Score-weighted portfolio return
    total_abs_score = sum(abs(a.total_score) for a in accuracies)
    if total_abs_score > 0:
        weighted_return = sum(a.total_score * a.return_pct for a in accuracies) / total_abs_score
    else:
        weighted_return = 0

    report = {
        "prediction_week": prediction_week,
        "outcome_week": outcome_week,
        "tickers_analyzed": len(accuracies),
        "directional_accuracy_pct": round(directional_accuracy, 2),
        "predictions_non_flat": len(non_flat),
        "predictions_correct": correct_count,
        "top_decile_avg_return_pct": round(top_avg_return, 2),
        "bottom_decile_avg_return_pct": round(bottom_avg_return, 2),
        "spread_pct": round(spread, 2),
        "score_weighted_return_pct": round(weighted_return, 2),
        "timestamp": datetime.now().isoformat(),
    }

    return report


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------
def save_accuracy_results(
    con: sqlite3.Connection,
    accuracies: List[TickerAccuracy],
) -> None:
    """Write accuracy rows to SQLite."""
    for a in accuracies:
        con.execute(
            """
            INSERT INTO accuracy_log
            (prediction_week, outcome_week, ticker, total_score, predicted_direction,
             price_start, price_end, return_pct, actual_direction, prediction_correct)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                a.prediction_week,
                a.outcome_week,
                a.ticker,
                a.total_score,
                a.predicted_direction,
                a.price_start,
                a.price_end,
                a.return_pct,
                a.actual_direction,
                a.prediction_correct,
            ),
        )
    con.commit()


def log_report(
    prediction_week: str,
    outcome_week: str,
    report: Dict[str, Any],
) -> None:
    """Print and optionally save a report JSON."""
    report_path = SCORES_DIR / f"{prediction_week}_to_{outcome_week}_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Report saved: {report_path}")
    for k, v in report.items():
        print(f"  {k}: {v}")


# ---------------------------------------------------------------------------
# CLI / Manual runner
# ---------------------------------------------------------------------------
def main():
    import argparse

    ap = argparse.ArgumentParser(description="Track accuracy across weekly matrices")
    ap.add_argument("prediction_week", help="Prediction week (YYYY-MM-DD)")
    ap.add_argument("outcome_week", help="Outcome week (YYYY-MM-DD)")
    ap.add_argument("--threshold", type=float, default=0.5, help="Flat threshold in percent")
    ap.add_argument("--save", action="store_true", help="Save results to facts.db")
    args = ap.parse_args()

    report = generate_report(args.prediction_week, args.outcome_week, args.threshold)
    if "error" in report:
        print(report["error"])
        return

    log_report(args.prediction_week, args.outcome_week, report)

    if args.save:
        con = init_accuracy_db()
        accuracies = compute_accuracy(args.prediction_week, args.outcome_week, args.threshold)
        save_accuracy_results(con, accuracies)
        con.close()
        print("Results saved to facts.db accuracy_log table.")


if __name__ == "__main__":
    main()
