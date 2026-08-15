"""
Question archiver: moves completed questions out of active rotation.

Triggered by scoring_engine.py after a successful full run.
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import List

from models import Question


def archive_questions(questions: List[Question]) -> Path | None:
    """
    Archive completed questions and clear the active questions file.

    - Saves a timestamped copy to questions/archive/
    - Clears questions.py back to an empty QUESTIONS list
    - Clears questions/questions.txt
    - Removes progress.json so the next run starts fresh

    Returns the archive directory path, or None if nothing to archive.
    """
    if not questions:
        print("  No questions to archive.")
        return None

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_dir = Path("questions/archive")
    archive_dir.mkdir(parents=True, exist_ok=True)

    # ---- Archive as Python module ----
    archive_py = archive_dir / f"{timestamp}_questions.py"
    lines = [
        '"""',
        f"Archived questions from {datetime.now().isoformat()}",
        f"Total questions archived: {len(questions)}",
        '"""',
        "from __future__ import annotations",
        "from models import Question",
        "",
        "",
        "QUESTIONS: list[Question] = [",
    ]
    for q in questions:
        lines.append("    Question(")
        lines.append(f'        id="{q.id}",')
        lines.append(f"        text={repr(q.text)},")
        lines.append(f'        category="{getattr(q, "category", "macro")}",')
        lines.append("    ),")
    lines.extend([
        "]",
        "",
        "",
        "def get_question_by_idx(idx: int) -> Question:",
        '    """Get question by index."""',
        "    if idx < 0 or idx >= len(QUESTIONS):",
        '        raise IndexError(f"Question index {idx} out of range (0-{len(QUESTIONS)-1})")',
        "    return QUESTIONS[idx]",
        "",
        "",
        "def get_question_by_id(qid: str) -> Question:",
        '    """Get question by ID."""',
        "    for q in QUESTIONS:",
        "        if q.id == qid:",
        "            return q",
        '    raise KeyError(f"Question ID \'{qid}\' not found")',
    ])
    archive_py.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ---- Archive as human-readable text ----
    archive_txt = archive_dir / f"{timestamp}_questions.txt"
    txt_lines = [
        f"# Archived {len(questions)} questions on {datetime.now().isoformat()}",
        "",
    ]
    for i, q in enumerate(questions, 1):
        txt_lines.append(f"{i}. {q.text}")
        txt_lines.append(f"    # id: {q.id}")
        txt_lines.append("")
    archive_txt.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")

    # ---- Clear active questions.py ----
    empty_questions_py = '''"""
Macro questions for stock scoring.

Edit this file to add/modify questions. Each question needs:
- id: unique identifier (used in filenames/DB)
- text: the actual question text
- category: optional grouping (rates, inflation, growth, etc.)
"""
from __future__ import annotations
from models import Question


QUESTIONS: list[Question] = [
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
'''
    Path("questions.py").write_text(empty_questions_py, encoding="utf-8")

    # ---- Clear questions/questions.txt ----
    Path("questions/questions.txt").write_text("", encoding="utf-8")

    # ---- Clear progress.json to force a fresh run next time ----
    progress_json = Path("results/nyse_scores.progress.json")
    if progress_json.exists():
        progress_json.unlink()
        print("  Cleared progress file.")

    print(f"  Archived {len(questions)} questions to:")
    print(f"    {archive_py}")
    print(f"    {archive_txt}")
    print("  questions.py and questions.txt cleared.")

    return archive_dir
