"""
Storage layer: SQLite + CSV exports.
Handles 3 outputs:
1. SQLite (primary storage, fast lookups)
2. Scores CSV (summary of +1/-1/0 scores)
3. Reasoning CSV (question + reasoning text)
"""
from __future__ import annotations
import csv
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import config
from models import Company, Progress, Question, ScoreResult


# ---------------------------------------------------------------------------
# SQLite Operations
# ---------------------------------------------------------------------------

def init_db(db_path: Path) -> sqlite3.Connection:
    """Initialize SQLite database with schema."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path), timeout=30.0)
    con.execute("PRAGMA journal_mode=WAL")
    
    # Scores table (cumulative scores per company)
    con.execute("""
        CREATE TABLE IF NOT EXISTS scores (
            run_id TEXT NOT NULL,
            ticker TEXT NOT NULL,
            company_name TEXT,
            total_score INTEGER DEFAULT 0,
            PRIMARY KEY (run_id, ticker)
        )
    """)
    
    # Responses table (individual question responses with reasoning)
    con.execute("""
        CREATE TABLE IF NOT EXISTS responses (
            run_id TEXT NOT NULL,
            question_idx INTEGER NOT NULL,
            ticker TEXT NOT NULL,
            company_name TEXT,
            verdict TEXT,
            delta INTEGER,
            reasoning TEXT,
            timestamp TEXT,
            PRIMARY KEY (run_id, question_idx, ticker)
        )
    """)
    
    # Progress tracking
    con.execute("""
        CREATE TABLE IF NOT EXISTS progress (
            run_id TEXT PRIMARY KEY,
            question_idx INTEGER DEFAULT 0,
            company_idx INTEGER DEFAULT 0,
            updated_at TEXT
        )
    """)
    
    con.commit()
    return con


def save_response(con: sqlite3.Connection, run_id: str, result: ScoreResult) -> None:
    """Save a single response to SQLite."""
    with con:
        # Insert/update response
        con.execute("""
            INSERT OR REPLACE INTO responses 
            (run_id, question_idx, ticker, company_name, verdict, delta, reasoning, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            run_id, result.question_idx, result.ticker, result.company_name,
            result.verdict, result.delta, result.reasoning,
            result.timestamp or datetime.now().isoformat()
        ))
        
        # Update cumulative score
        con.execute("""
            INSERT INTO scores (run_id, ticker, company_name, total_score)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(run_id, ticker) DO UPDATE SET
                total_score = total_score + excluded.total_score,
                company_name = excluded.company_name
        """, (run_id, result.ticker, result.company_name, result.delta))


def get_progress(con: sqlite3.Connection, run_id: str) -> Tuple[int, int]:
    """Get current progress (question_idx, company_idx)."""
    row = con.execute(
        "SELECT question_idx, company_idx FROM progress WHERE run_id=?",
        (run_id,)
    ).fetchone()
    return (row[0], row[1]) if row else (0, 0)


def set_progress(con: sqlite3.Connection, run_id: str, q_idx: int, c_idx: int) -> None:
    """Update progress."""
    with con:
        con.execute("""
            INSERT OR REPLACE INTO progress (run_id, question_idx, company_idx, updated_at)
            VALUES (?, ?, ?, ?)
        """, (run_id, q_idx, c_idx, datetime.now().isoformat()))


def is_already_scored(con: sqlite3.Connection, run_id: str, q_idx: int, ticker: str) -> bool:
    """Check if we already have a response for this company/question."""
    row = con.execute(
        "SELECT 1 FROM responses WHERE run_id=? AND question_idx=? AND ticker=? LIMIT 1",
        (run_id, q_idx, ticker)
    ).fetchone()
    return row is not None


# ---------------------------------------------------------------------------
# Progress JSON (for human-readable status)
# ---------------------------------------------------------------------------

def load_or_init_run(progress_json: Path) -> Tuple[str, bool]:
    """
    Load existing run or create new one.
    Returns (run_id, is_resuming).
    """
    if progress_json.exists():
        try:
            data = json.loads(progress_json.read_text(encoding="utf-8"))
            run_id = data.get("run_id", "")
            if run_id:
                return run_id, True
        except (json.JSONDecodeError, IOError):
            pass
    
    # New run
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    return run_id, False


def save_progress_json(
    progress_json: Path,
    run_id: str,
    q_idx: int,
    c_idx: int,
    total_questions: int,
    total_companies: int,
) -> None:
    """Save human-readable progress file."""
    progress_json.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "run_id": run_id,
        "question_idx": q_idx,
        "company_idx": c_idx,
        "total_questions": total_questions,
        "total_companies": total_companies,
        "updated_at": datetime.now().isoformat(),
        "status": "running" if q_idx < total_questions else "complete",
    }
    progress_json.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# CSV Exports (3 outputs)
# ---------------------------------------------------------------------------

def export_scores_csv(con: sqlite3.Connection, run_id: str, csv_path: Path) -> None:
    """
    Export 1: Scores CSV
    Columns: ticker, company_name, total_score
    """
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    
    rows = con.execute(
        "SELECT ticker, company_name, total_score FROM scores WHERE run_id=? ORDER BY total_score DESC, ticker",
        (run_id,)
    ).fetchall()
    
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["ticker", "company_name", "total_score"])
        writer.writerows(rows)


def export_reasoning_csv(
    con: sqlite3.Connection,
    run_id: str,
    questions: List[Question],
    csv_path: Path,
) -> None:
    """
    Export 2: Reasoning CSV
    Columns: question_idx, question_id, question_text, ticker, company_name, verdict, reasoning
    """
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    
    rows = con.execute("""
        SELECT question_idx, ticker, company_name, verdict, reasoning
        FROM responses
        WHERE run_id=?
        ORDER BY question_idx, ticker
    """, (run_id,)).fetchall()
    
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["question_idx", "question_id", "question_text", "ticker", "company_name", "verdict", "reasoning"])
        
        for q_idx, ticker, name, verdict, reasoning in rows:
            q = questions[q_idx] if 0 <= q_idx < len(questions) else None
            q_id = q.id if q else ""
            q_text = q.text if q else ""
            writer.writerow([q_idx, q_id, q_text, ticker, name, verdict, reasoning])


def export_all(
    con: sqlite3.Connection,
    run_id: str,
    questions: List[Question],
    scores_path: Path = config.SCORES_CSV,
    reasoning_path: Path = config.REASONING_CSV,
    progress_path: Path = config.PROGRESS_JSON,
    q_idx: int = 0,
    c_idx: int = 0,
    total_questions: int = 0,
    total_companies: int = 0,
) -> None:
    """Export all 3 outputs."""
    export_scores_csv(con, run_id, scores_path)
    export_reasoning_csv(con, run_id, questions, reasoning_path)
    save_progress_json(progress_path, run_id, q_idx, c_idx, total_questions, total_companies)
    print(f"  → Exported: {scores_path.name}, {reasoning_path.name}")
