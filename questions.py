"""
Macro questions for stock scoring.

Edit this file to add/modify questions. Each question needs:
- id: unique identifier (used in filenames/DB)
- text: the actual question text
- category: optional grouping (rates, inflation, growth, etc.)
- active: whether this question is included in scoring runs
"""
from __future__ import annotations
from models import Question


QUESTIONS: list[Question] = [
    Question(
        id="the_company_likely_to_benefit_0709",
        text='Is the company likely to benefit from a decrease in business investment on Fri, 29 May?',
        category="news_driven",
        active=True,
    ),
    Question(
        id="the_company_s_supply_chain_0709",
        text="Is the company's supply chain operations impacted by lower spending on engineering structures on Fri, 29 May?",
        category="news_driven",
        active=True,
    ),
    Question(
        id="the_company_s_revenue_affected_0709",
        text="Is the company's revenue affected by the coinciding weaker job market on Fri, 29 May?",
        category="news_driven",
        active=True,
    ),
]


def get_question_by_idx(idx: int) -> Question:
    """Get question by index."""
    if idx < 0 or idx >= len(QUESTIONS):
        raise IndexError(f"Question index {idx} out of range (0-{len(QUESTIONS)-1})")
    return QUESTIONS[idx]


def get_question_by_id(qid: str) -> Question:
    """Get question by ID."""
    for q in QUESTIONS:
        if q.id == qid:
            return q
    raise KeyError(f"Question ID '{qid}' not found")
