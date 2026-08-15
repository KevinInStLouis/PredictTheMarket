"""
Write questions to various output formats.
"""
from __future__ import annotations
import csv
import json
from pathlib import Path
from typing import List, Dict, Any

from models import Question


def write_questions_json(questions: List[dict], path: Path) -> None:
    """Write questions to JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    
    # Convert to standard format
    output = []
    for q in questions:
        output.append({
            "id": q.get("id", ""),
            "text": q.get("text", ""),
            "category": q.get("category", "macro"),
        })
    
    with open(path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    print(f"Wrote {len(questions)} questions to: {path}")


def write_questions_txt(questions: List[dict], path: Path, numbered: bool = True) -> None:
    """Write questions to text file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    
    lines = []
    for i, q in enumerate(questions, 1):
        prefix = f"{i}. " if numbered else ""
        text = q.get("text", "")
        lines.append(f"{prefix}{text}")
        lines.append("")  # Blank line between questions
    
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {len(questions)} questions to: {path}")


def write_questions_csv(questions: List[dict], path: Path) -> None:
    """Write questions to CSV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "text", "category"])
        
        for q in questions:
            writer.writerow([
                q.get("id", ""),
                q.get("text", ""),
                q.get("category", "macro"),
            ])
    
    print(f"Wrote {len(questions)} questions to: {path}")


def write_questions(
    questions: List[dict],
    output_path: Path,
    format: str = None,
) -> None:
    """
    Write questions to file in specified format.
    
    Args:
        questions: List of question dicts
        output_path: Where to write
        format: 'json', 'txt', 'csv', or None (auto-detect from extension)
    """
    if format is None:
        format = output_path.suffix.lower().lstrip(".")
    
    if format == "json":
        write_questions_json(questions, output_path)
    elif format == "csv":
        write_questions_csv(questions, output_path)
    elif format in ("txt", "text"):
        write_questions_txt(questions, output_path)
    else:
        # Default to JSON
        write_questions_json(questions, output_path)


def convert_to_model_questions(questions: List[dict]) -> List[Question]:
    """Convert dict questions to Question model instances."""
    result = []
    for q in questions:
        result.append(Question(
            id=q.get("id", ""),
            text=q.get("text", ""),
            category=q.get("category", "macro"),
        ))
    return result
