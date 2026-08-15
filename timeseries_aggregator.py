"""
timeseries_aggregator.py

Pivot-table builder for rolling time-series of total scores and prices.
Uses pandas for clean merge logic.

Reads a dense matrix CSV, extracts totals/prices, and appends them as a new
date-column to rolling CSVs in results/.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

RESULTS_DIR = Path("results")
TOTAL_SCORE_CSV = RESULTS_DIR / "total_score_timeseries.csv"
PRICE_CSV = RESULTS_DIR / "price_timeseries.csv"


def _read_or_empty(path: Path) -> pd.DataFrame:
    if path.exists():
        return pd.read_csv(path, dtype=str)
    return pd.DataFrame(columns=["ticker", "company_name"])


def _sort_date_cols(df: pd.DataFrame) -> pd.DataFrame:
    """Reorder columns so date columns appear in chronological order."""
    meta = [c for c in df.columns if c in ("ticker", "company_name")]
    dates = [c for c in df.columns if c not in meta]
    dates.sort()
    return df[meta + dates]


def append_to_timeseries(
    date_str: str,
    matrix_path: Path,
    timeseries_path: Path,
    value_col: str,
) -> None:
    """
    Extract `value_col` from matrix and append as a new date column.
    """
    matrix = pd.read_csv(matrix_path, dtype=str)
    if "ticker" not in matrix.columns or value_col not in matrix.columns:
        print(f"[WARN] Missing columns in {matrix_path}; skipping {value_col}")
        return

    # Build new slice: ticker, company_name, date_value
    new_data = matrix[["ticker", "company_name", value_col]].copy()
    new_data = new_data.rename(columns={value_col: date_str})
    new_data[date_str] = pd.to_numeric(new_data[date_str], errors="coerce")

    # Merge with existing
    existing = _read_or_empty(timeseries_path)
    merged = existing.merge(new_data, on=["ticker", "company_name"], how="outer")
    merged = _sort_date_cols(merged)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    merged.to_csv(timeseries_path, index=False)
    print(f"[Timeseries] Appended {len(new_data)} rows to {timeseries_path.name} (date={date_str})")


def append_total_scores(
    date_str: str,
    matrix_path: Path,
    output_dir: Path = RESULTS_DIR,
) -> None:
    append_to_timeseries(date_str, matrix_path, output_dir / "total_score_timeseries.csv", "total_score")


def append_prices(
    date_str: str,
    matrix_path: Path,
    output_dir: Path = RESULTS_DIR,
) -> None:
    append_to_timeseries(date_str, matrix_path, output_dir / "price_timeseries.csv", "price")


def compact_matrix(matrix_path: Path, backup: bool = False) -> None:
    if not matrix_path.exists():
        return
    if backup:
        bak = matrix_path.with_suffix(matrix_path.suffix + ".bak")
        matrix_path.rename(bak)
        print(f"[Compact] Renamed {matrix_path.name} -> {bak.name}")
    else:
        matrix_path.unlink()
        print(f"[Compact] Deleted {matrix_path.name}")


def aggregate_run(
    date_str: str,
    matrix_path: Path,
    output_dir: Path = RESULTS_DIR,
    delete_matrix: bool = False,
    backup_matrix: bool = False,
) -> None:
    append_total_scores(date_str, matrix_path, output_dir)
    append_prices(date_str, matrix_path, output_dir)
    if delete_matrix:
        compact_matrix(matrix_path, backup=backup_matrix)


def backfill_from_scores_dir(
    scores_dir: Path = Path("scores"),
    output_dir: Path = RESULTS_DIR,
) -> None:
    matrices = sorted(scores_dir.glob("*_matrix.csv"))
    print(f"[Backfill] Found {len(matrices)} matrix files in {scores_dir}")
    for m in matrices:
        date_str = m.stem.replace("_matrix", "")
        print(f"[Backfill] Processing {date_str}...")
        aggregate_run(date_str, m, output_dir, delete_matrix=False, backup_matrix=False)
    print("[Backfill] Done.")


def load_timeseries(kind: str = "total_score") -> Optional[pd.DataFrame]:
    path = RESULTS_DIR / f"{kind}_timeseries.csv"
    if not path.exists():
        return None
    return pd.read_csv(path)


def get_date_count(kind: str = "total_score") -> int:
    df = load_timeseries(kind)
    if df is None:
        return 0
    return max(0, len(df.columns) - 2)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Timeseries aggregator for LMAgent scores")
    parser.add_argument("--backfill", action="store_true", help="Backfill from existing scores/")
    parser.add_argument("--date", type=str, help="Date string (YYYY-MM-DD)")
    parser.add_argument("--matrix", type=Path, help="Path to matrix CSV")
    parser.add_argument("--delete", action="store_true", help="Delete matrix after extraction")
    parser.add_argument("--backup", action="store_true", help="Keep .bak instead of deleting")

    args = parser.parse_args()
    if args.backfill:
        backfill_from_scores_dir()
    elif args.date and args.matrix:
        aggregate_run(args.date, args.matrix, delete_matrix=args.delete, backup_matrix=args.backup)
    else:
        parser.print_help()
