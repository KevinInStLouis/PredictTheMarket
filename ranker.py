"""
Ranking and analysis of scored stocks.

Produces ranked lists and summary statistics from scoring results.
"""
from __future__ import annotations
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class RankedStock:
    """A stock with its ranking information."""
    rank: int
    ticker: str
    company_name: str
    total_score: int
    up_count: int
    down_count: int
    unclear_count: int


def rank_stocks_from_scores(scores_csv: Path) -> List[RankedStock]:
    """
    Read scores CSV and produce ranked list.
    
    Returns stocks sorted by total_score descending (highest first).
    """
    stocks = []
    
    with open(scores_csv, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ticker = row.get("ticker", "")
            name = row.get("company_name", "")
            try:
                score = int(row.get("total_score", 0))
            except ValueError:
                score = 0
            
            stocks.append({
                "ticker": ticker,
                "name": name,
                "score": score,
            })
    
    # Sort by score descending
    stocks.sort(key=lambda x: x["score"], reverse=True)
    
    # Assign ranks
    ranked = []
    for i, s in enumerate(stocks, 1):
        ranked.append(RankedStock(
            rank=i,
            ticker=s["ticker"],
            company_name=s["name"],
            total_score=s["score"],
            up_count=0,  # Would need reasoning CSV for breakdown
            down_count=0,
            unclear_count=0,
        ))
    
    return ranked


def rank_stocks_from_db(db_path: Path, run_id: str) -> List[RankedStock]:
    """
    Read scores from SQLite and produce ranked list with detailed counts.
    """
    import sqlite3
    
    con = sqlite3.connect(str(db_path))
    
    # Get all scores with verdict counts
    rows = con.execute("""
        SELECT 
            s.ticker,
            s.company_name,
            s.total_score,
            COUNT(CASE WHEN r.verdict = 'Up' THEN 1 END) as up_count,
            COUNT(CASE WHEN r.verdict = 'Down' THEN 1 END) as down_count,
            COUNT(CASE WHEN r.verdict = 'Unclear' THEN 1 END) as unclear_count
        FROM scores s
        LEFT JOIN responses r ON s.run_id = r.run_id AND s.ticker = r.ticker
        WHERE s.run_id = ?
        GROUP BY s.ticker, s.company_name, s.total_score
        ORDER BY s.total_score DESC, s.ticker
    """, (run_id,)).fetchall()
    
    con.close()
    
    ranked = []
    for i, (ticker, name, score, up, down, unclear) in enumerate(rows, 1):
        ranked.append(RankedStock(
            rank=i,
            ticker=ticker,
            company_name=name or "",
            total_score=score,
            up_count=up,
            down_count=down,
            unclear_count=unclear,
        ))
    
    return ranked


def export_ranked_csv(
    ranked: List[RankedStock],
    output_path: Path,
    top_n: Optional[int] = None,
    min_score: Optional[int] = None,
) -> None:
    """
    Export ranked stocks to CSV.
    
    Args:
        ranked: List of RankedStock objects
        output_path: Where to write CSV
        top_n: Only export top N (None = all)
        min_score: Only export stocks with score >= this (None = all)
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Filter if needed
    filtered = ranked
    if min_score is not None:
        filtered = [r for r in filtered if r.total_score >= min_score]
    if top_n is not None:
        filtered = filtered[:top_n]
    
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "rank", "ticker", "company_name", "total_score",
            "up_count", "down_count", "unclear_count"
        ])
        
        for r in filtered:
            writer.writerow([
                r.rank, r.ticker, r.company_name, r.total_score,
                r.up_count, r.down_count, r.unclear_count
            ])
    
    print(f"Exported {len(filtered)} ranked stocks to: {output_path}")


def print_rankings(
    ranked: List[RankedStock],
    top_n: int = 20,
    bottom_n: int = 10,
) -> None:
    """Print top and bottom ranked stocks to console."""
    print("\n" + "="*60)
    print(f"TOP {top_n} STOCKS")
    print("="*60)
    print(f"{'Rank':<6} {'Ticker':<10} {'Score':<8} {'Name':<30}")
    print("-"*60)
    
    for r in ranked[:top_n]:
        name = r.company_name[:28] + ".." if len(r.company_name) > 30 else r.company_name
        print(f"{r.rank:<6} {r.ticker:<10} {r.total_score:>+6d}   {name:<30}")
    
    if bottom_n > 0 and len(ranked) > top_n + bottom_n:
        print("\n" + "-"*60)
        print(f"... ({len(ranked) - top_n - bottom_n} stocks omitted) ...")
        print("-"*60)
        
        print(f"\n{'Rank':<6} {'Ticker':<10} {'Score':<8} {'Name':<30}")
        print("-"*60)
        for r in ranked[-bottom_n:]:
            name = r.company_name[:28] + ".." if len(r.company_name) > 30 else r.company_name
            print(f"{r.rank:<6} {r.ticker:<10} {r.total_score:>+6d}   {name:<30}")
    
    print("="*60)
    print(f"Total stocks ranked: {len(ranked)}")


def analyze_by_category(reasoning_csv: Path) -> dict:
    """
    Analyze scores broken down by question category.
    Returns dict of category -> list of (ticker, avg_score).
    """
    from collections import defaultdict
    
    category_scores = defaultdict(lambda: defaultdict(list))
    
    with open(reasoning_csv, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            category = row.get("question_id", "unknown").split("_")[0]  # heuristic
            ticker = row.get("ticker", "")
            verdict = row.get("verdict", "Unclear")
            
            score = 1 if verdict == "Up" else (-1 if verdict == "Down" else 0)
            category_scores[category][ticker].append(score)
    
    # Calculate averages
    results = {}
    for cat, tickers in category_scores.items():
        avg_scores = []
        for ticker, scores in tickers.items():
            avg = sum(scores) / len(scores)
            avg_scores.append((ticker, avg))
        avg_scores.sort(key=lambda x: x[1], reverse=True)
        results[cat] = avg_scores
    
    return results
