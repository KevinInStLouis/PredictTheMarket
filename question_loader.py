"""
Load questions from various file formats.
Supports: JSON, CSV, TXT (one per line or numbered)
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import List

from models import Question


def load_questions_from_json(path: Path) -> List[Question]:
    """
    Load questions from JSON file.
    
    Expected format:
    [
        {"id": "rates_up", "text": "How does...", "category": "rates"},
        {"id": "rates_down", "text": "How does...", "category": "rates"}
    ]
    """
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    questions = []
    for i, item in enumerate(data):
        qid = item.get("id") or f"q{i+1}"
        text = item.get("text") or item.get("question") or ""
        category = item.get("category", "macro")
        if text:
            questions.append(Question(id=qid, text=text, category=category))
    
    return questions


def load_questions_from_csv(path: Path) -> List[Question]:
    """
    Load questions from CSV file.
    
    Expected columns: id, text, category (category optional)
    """
    import csv
    questions = []
    
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            qid = row.get("id") or row.get("question_id") or f"q{i+1}"
            text = row.get("text") or row.get("question") or row.get("prompt") or ""
            category = row.get("category") or row.get("type") or "macro"
            if text:
                questions.append(Question(id=qid, text=text, category=category))
    
    return questions


def load_questions_from_txt(path: Path) -> List[Question]:
    """
    Load questions from text file.
    
    Supports two formats:
    1. One question per line
    2. Numbered questions (1. Question text... 2. Question text...)
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    
    # Try numbered format first (1. or 1) prefix)
    numbered_pattern = re.compile(r"^\s*(\d+)[:.\)]\s*(.+)$")
    
    questions = []
    current_text = []
    current_num = None
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        match = numbered_pattern.match(line)
        if match:
            # Save previous question if exists
            if current_num is not None and current_text:
                qid = f"q{current_num}"
                qtext = " ".join(current_text).strip()
                questions.append(Question(id=qid, text=qtext, category="macro"))
            
            # Start new question
            current_num = int(match.group(1))
            current_text = [match.group(2)]
        else:
            # Continuation of current question
            if current_text is not None:
                current_text.append(line)
    
    # Save last question
    if current_num is not None and current_text:
        qid = f"q{current_num}"
        qtext = " ".join(current_text).strip()
        questions.append(Question(id=qid, text=qtext, category="macro"))
    
    # If no numbered questions found, treat each non-empty line as a question
    if not questions:
        for i, line in enumerate(lines, 1):
            line = line.strip()
            if line:
                questions.append(Question(id=f"q{i}", text=line, category="macro"))
    
    return questions


def load_questions(path: Path) -> List[Question]:
    """
    Load questions from file based on extension.
    
    Supports:
        .json -> JSON format
        .csv -> CSV format
        .txt -> Text format (one per line or numbered)
    """
    if not path.exists():
        raise FileNotFoundError(f"Questions file not found: {path}")
    
    suffix = path.suffix.lower()
    
    if suffix == ".json":
        return load_questions_from_json(path)
    elif suffix == ".csv":
        return load_questions_from_csv(path)
    elif suffix in (".txt", ".md"):
        return load_questions_from_txt(path)
    else:
        # Try text format as fallback
        return load_questions_from_txt(path)


def detect_question_file(directory: Path) -> Path:
    """
    Auto-detect question file in directory.
    Prefers: questions.json > questions.csv > questions.txt > any .json > any .csv > any .txt
    """
    if not directory.is_dir():
        raise NotADirectoryError(f"Not a directory: {directory}")
    
    # Check preferred names first
    for name in ["questions.json", "questions.csv", "questions.txt"]:
        path = directory / name
        if path.exists():
            return path
    
    # Check any file by extension priority
    for ext in [".json", ".csv", ".txt"]:
        files = sorted(directory.glob(f"*{ext}"))
        if files:
            return files[0]
    
    raise FileNotFoundError(f"No question files (.json, .csv, .txt) found in: {directory}")
