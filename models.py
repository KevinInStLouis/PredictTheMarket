"""
Data models for the stock scoring system.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Company:
    """A company with ticker and name."""
    ticker: str
    name: str


@dataclass(frozen=True)
class Question:
    """A macro question to evaluate against stocks."""
    id: str
    text: str
    category: str = "macro"  # e.g., "rates", "inflation", "recession"
    active: bool = True      # only active questions are fed to the scoring engine


@dataclass
class ScoreResult:
    """Result of scoring a company against a question."""
    question_idx: int
    ticker: str
    company_name: str
    verdict: str  # "Up", "Down", "Unclear"
    delta: int    # +1, -1, 0
    reasoning: str  # LLM's explanation
    timestamp: Optional[str] = None


@dataclass
class Progress:
    """Current progress through the scoring loop."""
    question_idx: int = 0
    company_idx: int = 0
    run_id: str = ""
