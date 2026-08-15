"""
databaser.py

Extract facts from text articles and persist them to SQLite.
No scoring, no matrix building, no price pulling — just raw
fact/entity/relationship storage into the knowledge graph.

Output:
    results/facts.db   (enduring SQLite knowledge graph)
"""
from __future__ import annotations

import json
import sqlite3
import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from datetime import datetime

import config
from company_loader import load_companies
from llm_client import _post

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
FACTS_DB = config.RESULTS_DIR / "facts.db"

_ALL_COMPANIES: Optional[List[Any]] = None
_ALL_TICKERS: Optional[List[str]] = None


def _get_companies() -> List[Any]:
    global _ALL_COMPANIES
    if _ALL_COMPANIES is None:
        try:
            _ALL_COMPANIES = load_companies(config.COMPANIES_PATH)
        except Exception:
            _ALL_COMPANIES = []
    return _ALL_COMPANIES


def _get_tickers() -> List[str]:
    global _ALL_TICKERS
    if _ALL_TICKERS is None:
        _ALL_TICKERS = [c.ticker for c in _get_companies()]
    return _ALL_TICKERS


def _get_ticker_to_name() -> Dict[str, str]:
    return {c.ticker: c.name for c in _get_companies()}


def _guess_entity_type(name: str) -> str:
    """Best-effort entity type from flat text name."""
    name_upper = name.upper().strip()
    ticker_to_name = _get_ticker_to_name()

    # Direct ticker match
    if name_upper in ticker_to_name:
        return "company"

    # Company name substring match
    for ticker, company_name in ticker_to_name.items():
        if name.lower() in company_name.lower() or company_name.lower() in name.lower():
            return "company"

    # Title-based person heuristic
    person_titles = ["CEO", "CFO", "CTO", "COO", "PRESIDENT", "CHAIRMAN", "CHIEF"]
    if any(title in name_upper for title in person_titles):
        return "person"

    # Location heuristic
    location_words = ["US", "USA", "CHINA", "BRAZIL", "RUSSIA", "UKRAINE", "IRAN", "NEW YORK"]
    if name_upper in location_words:
        return "location"

    return "theme"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------
@dataclass
class Entity:
    entity_id: str
    name: str
    type: str
    status: str
    notes: str = ""


@dataclass
class Relationship:
    from_entity: str
    to_entity: str
    rel_type: str
    status: str
    evidence: str = ""


@dataclass
class Implication:
    implication_type: str
    description: str
    basis_entity: str
    confidence: float


@dataclass
class Fact:
    fact_id: str
    description: str
    source_file: str
    source_line_start: int
    source_line_end: int
    source_date: str
    source_time: str
    entities: List[Entity] = field(default_factory=list)
    relationships: List[Relationship] = field(default_factory=list)
    implications: List[Implication] = field(default_factory=list)
    sentiment: str = "neutral"
    is_macro: bool = False


# ---------------------------------------------------------------------------
# DB Setup
# ---------------------------------------------------------------------------
def init_facts_db(db_path: Path = FACTS_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path), timeout=30.0)
    con.execute("PRAGMA journal_mode=WAL")

    tables = [
        """
        CREATE TABLE IF NOT EXISTS facts (
            fact_id TEXT PRIMARY KEY,
            description TEXT,
            source_file TEXT,
            source_line_start INTEGER,
            source_line_end INTEGER,
            source_date TEXT,
            source_time TEXT,
            sentiment TEXT,
            is_macro INTEGER,
            recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS entities (
            entity_id TEXT PRIMARY KEY,
            name TEXT,
            type TEXT,
            status TEXT,
            first_seen TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS fact_entities (
            fact_id TEXT,
            entity_id TEXT,
            role TEXT,
            PRIMARY KEY (fact_id, entity_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS relationships (
            rel_id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact_id TEXT,
            from_entity TEXT,
            to_entity TEXT,
            rel_type TEXT,
            status TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS implications (
            implication_id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact_id TEXT,
            implication_type TEXT,
            description TEXT,
            basis_entity TEXT,
            confidence REAL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS fact_scores (
            score_id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact_id TEXT,
            ticker TEXT,
            score INTEGER CHECK(score IN (-1, 0, 1)),
            reasoning TEXT,
            source_date TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS weekly_rankings (
            week_id TEXT,
            ticker TEXT,
            total_score INTEGER,
            price_at_summary REAL,
            price_date TEXT,
            rank_up INTEGER,
            rank_down INTEGER,
            PRIMARY KEY (week_id, ticker)
        )
        """,
    ]
    for ddl in tables:
        con.execute(ddl)

    con.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_fact_scores_lookup
        ON fact_scores(fact_id, ticker)
        """
    )

    con.commit()
    return con


# ---------------------------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------------------------
def _extract_json(text: str) -> Optional[Any]:
    if not text:
        return None
    for start_char, end_char in [("{", "}"), ("[", "]")]:
        start = text.find(start_char)
        end = text.rfind(end_char)
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                pass
    return None


def _slugify(name: str) -> str:
    s = re.sub(r"[^\w\s]", "", name.lower())
    s = re.sub(r"\s+", "_", s)
    return s[:40]


# ---------------------------------------------------------------------------
# Phase 1 — Extract flat facts from a chunk
# ---------------------------------------------------------------------------
def extract_facts_from_chunk(
    text: str,
    chunk_idx: int,
    source_file: str,
    line_start: int,
    source_date: str,
    source_time: str,
) -> List[Fact]:
    system_prompt = (
        "You are a financial intelligence extractor. "
        "Extract exactly ONE distinct news fact from the text that has not been extracted yet.\n"
        "Output ONLY a single JSON object with this exact format:\n"
        '{"description":"one-sentence summary",'
        '"entities":["Person","Company","Organization"],'
        '"themes":["macro force 1","macro force 2"],'
        '"affected_tickers":["TICKER"],'
        '"sentiment":"bullish|bearish|neutral",'
        '"macro":true|false}\n\n'
        "If there are no more distinct facts left to extract, output exactly: {\"done\":true}\n"
        "RULES:\n"
        "- Only output ONE fact. Do not output multiple facts.\n"
        "- entities: every person, company, org mentioned in this fact\n"
        "- themes: macro forces (inflation, war, tariffs, AI, oil, etc.)\n"
        "- affected_tickers: NYSE tickers likely affected (guess if unsure)\n"
        "- sentiment: bullish if good for stocks, bearish if bad, neutral if unclear\n"
        "- macro: true for broad market/economic facts, false for company-specific"
    )

    facts: List[Fact] = []
    seen_descriptions: List[str] = []
    max_iterations = 10  # Safety cap per chunk

    for iteration in range(max_iterations):
        already_extracted = ""
        if seen_descriptions:
            already_extracted = "\n\nFacts already extracted from this text (do NOT repeat):\n" + "\n".join(
                f"{i+1}. {d}" for i, d in enumerate(seen_descriptions[-5:])
            )

        user_prompt = f"Text:\n\n{text[:1500]}{already_extracted}\n\nExtract the next new fact as JSON, or output {{\"done\":true}} if none remain."

        try:
            response = _post(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=512,
                temperature=0.1,
            )
        except Exception as e:
            print(f"[WARN] LLM call failed on chunk {chunk_idx} iteration {iteration}: {e}")
            break

        data = _extract_json(response)
        if not data or not isinstance(data, dict):
            break

        # Signal that there are no more facts
        if data.get("done") is True:
            break

        description = str(data.get("description", "")).strip()
        if not description or description.lower() in ("n/a", "none", "no more facts"):
            break

        # Avoid duplicates
        if any(description.lower() == s.lower() for s in seen_descriptions):
            break

        fact_id = f"{Path(source_file).stem}_c{chunk_idx:03d}_f{iteration:03d}"
        line_end = line_start + text.count("\n")
        sentiment = data.get("sentiment", "neutral")
        is_macro = bool(data.get("macro", False))

        # Build entities from flat lists
        entities: List[Entity] = []
        seen_slugs: set[str] = set()

        for name in (data.get("entities") or []):
            if not isinstance(name, str):
                continue
            slug = _slugify(name)
            if slug not in seen_slugs:
                seen_slugs.add(slug)
                entities.append(
                    Entity(
                        entity_id=slug,
                        name=name.strip(),
                        type=_guess_entity_type(name),
                        status="active",
                    )
                )

        for theme in (data.get("themes") or []):
            if not isinstance(theme, str):
                continue
            slug = _slugify(theme)
            if slug not in seen_slugs:
                seen_slugs.add(slug)
                entities.append(
                    Entity(
                        entity_id=slug,
                        name=theme.strip(),
                        type="theme",
                        status="active",
                    )
                )

        # Build simple inferred relationships
        relationships: List[Relationship] = []
        entity_slugs = [e.entity_id for e in entities]
        for i, e1 in enumerate(entity_slugs):
            for e2 in entity_slugs[i + 1 :]:
                relationships.append(
                    Relationship(
                        from_entity=e1,
                        to_entity=e2,
                        rel_type="related_to",
                        status="active",
                        evidence="co-mentioned in fact",
                    )
                )

        # Build implications from sentiment
        implications: List[Implication] = []
        affected = [t for t in (data.get("affected_tickers") or []) if isinstance(t, str)]
        if sentiment == "bearish" and affected:
            implications.append(
                Implication(
                    implication_type="revenue_forecast",
                    description=f"Bearish sentiment for {', '.join(affected)}",
                    basis_entity=_slugify(affected[0]),
                    confidence=0.6,
                )
            )
        elif sentiment == "bullish" and affected:
            implications.append(
                Implication(
                    implication_type="revenue_forecast",
                    description=f"Bullish sentiment for {', '.join(affected)}",
                    basis_entity=_slugify(affected[0]),
                    confidence=0.6,
                )
            )

        facts.append(
            Fact(
                fact_id=fact_id,
                description=description,
                source_file=source_file,
                source_line_start=line_start,
                source_line_end=line_end,
                source_date=source_date,
                source_time=source_time,
                entities=entities,
                relationships=relationships,
                implications=implications,
                sentiment=sentiment,
                is_macro=is_macro,
            )
        )

        seen_descriptions.append(description)

    return facts


# ---------------------------------------------------------------------------
# Storage — Persist structures only
# ---------------------------------------------------------------------------
def save_fact_structure(con: sqlite3.Connection, fact: Fact) -> None:
    con.execute(
        """
        INSERT OR REPLACE INTO facts
        (fact_id, description, source_file, source_line_start, source_line_end, source_date, source_time, sentiment, is_macro)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            fact.fact_id,
            fact.description,
            fact.source_file,
            fact.source_line_start,
            fact.source_line_end,
            fact.source_date,
            fact.source_time,
            fact.sentiment,
            1 if fact.is_macro else 0,
        ),
    )

    for e in fact.entities:
        con.execute(
            """
            INSERT OR REPLACE INTO entities (entity_id, name, type, status, first_seen)
            VALUES (?, ?, ?, ?, ?)
            """,
            (e.entity_id, e.name, e.type, e.status, fact.source_date),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO fact_entities (fact_id, entity_id, role)
            VALUES (?, ?, ?)
            """,
            (fact.fact_id, e.entity_id, "subject"),
        )

    for r in fact.relationships:
        con.execute(
            """
            INSERT INTO relationships (fact_id, from_entity, to_entity, rel_type, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (fact.fact_id, r.from_entity, r.to_entity, r.rel_type, r.status),
        )

    for i in fact.implications:
        con.execute(
            """
            INSERT INTO implications (fact_id, implication_type, description, basis_entity, confidence)
            VALUES (?, ?, ?, ?, ?)
            """,
            (fact.fact_id, i.implication_type, i.description, i.basis_entity, i.confidence),
        )

    con.commit()


# ---------------------------------------------------------------------------
# Chunking helpers
# ---------------------------------------------------------------------------
def _chunk_text(text: str, max_size: int = 1500) -> List[str]:
    paragraphs = text.split("\n\n")
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if current_len + len(para) > max_size and current:
            chunks.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += len(para)

    if current:
        chunks.append("\n\n".join(current))

    return chunks


def _find_line_start(chunk: str, all_lines: List[str]) -> int:
    first_line = chunk.strip().split("\n")[0] if chunk.strip() else ""
    for i, line in enumerate(all_lines):
        if line.strip() == first_line.strip():
            return i
    return 0


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
def process_text(
    text: str,
    source_file: str,
    source_date: str,
    source_time: str = "",
) -> int:
    """
    Process raw text directly: chunk, extract facts, save to DB.
    Returns number of facts extracted.
    """
    con = init_facts_db()
    lines = text.splitlines()
    chunks = _chunk_text(text)

    time = source_time or "00:00"

    all_facts: List[Fact] = []
    for chunk_idx, chunk in enumerate(chunks):
        line_start = _find_line_start(chunk, lines)
        facts = extract_facts_from_chunk(
            chunk, chunk_idx, source_file, line_start, source_date, time
        )
        all_facts.extend(facts)
        print(f"Chunk {chunk_idx}: extracted {len(facts)} fact(s)")

    for fact in all_facts:
        save_fact_structure(con, fact)

    con.close()
    return len(all_facts)


def process_text_file(
    file_path: Path,
    source_date: str = "",
    source_time: str = "",
) -> None:
    text = file_path.read_text(encoding="utf-8")
    count = process_text(text, str(file_path), source_date or file_path.stem, source_time)
    print(f"\nDone. {count} fact(s) saved to {FACTS_DB}")


# ---------------------------------------------------------------------------
# Interactive CLI
# ---------------------------------------------------------------------------
def _guess_date_from_filename(stem: str) -> Optional[str]:
    """Try to parse common date formats from a filename stem."""
    m = re.search(r"(\d{4})[-_](\d{1,2})[-_](\d{1,2})", stem)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"(\d{1,2})[-_](\d{1,2})[-_](\d{4})", stem)
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    m = re.search(r"(\d{2})(\d{2})(\d{4})", stem)
    if m:
        return f"{m.group(3)}-{m.group(1)}-{m.group(2)}"
    return None


def _list_article_files() -> List[Path]:
    articles_dir = Path("articles")
    if not articles_dir.exists():
        return []
    files = sorted([f for f in articles_dir.iterdir() if f.is_file() and f.suffix.lower() == ".txt"])
    return files


def _interactive_choose_file() -> Path:
    files = _list_article_files()
    if not files:
        print("No .txt files found in the 'articles/' folder.")
        while True:
            p = input("Enter the full path to the text file: ").strip().strip('"')
            path = Path(p)
            if path.exists():
                return path
            print(f"File not found: {path}")

    print("\nFound these article files:")
    for i, f in enumerate(files, 1):
        size_kb = f.stat().st_size / 1024
        print(f"  {i}. {f.name}  ({size_kb:.1f} KB)")

    while True:
        choice = input("\nPick a file number (or type a full path): ").strip()
        try:
            idx = int(choice)
            if 1 <= idx <= len(files):
                return files[idx - 1]
        except ValueError:
            path = Path(choice.strip('"'))
            if path.exists():
                return path
        print("Invalid choice. Try again.")


def _interactive_choose_date(file_path: Path | None = None) -> str:
    if file_path:
        guessed = _guess_date_from_filename(file_path.stem)
        if guessed:
            confirm = input(f"\nUse date '{guessed}' from filename? [Y/n]: ").strip().lower()
            if confirm in ("", "y", "yes"):
                return guessed

    while True:
        date_str = input("Enter the article date (YYYY-MM-DD): ").strip()
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
            return date_str
        except ValueError:
            print("Invalid format. Use YYYY-MM-DD (e.g., 2026-05-07).")


def _get_multiline_paste() -> str:
    """Read multi-line pasted text until Ctrl+Z (Windows EOF)."""
    print("  Paste your text below. Press Ctrl+Z then Enter when done:")
    print("  " + "-" * 50)
    lines = []
    try:
        while True:
            try:
                line = input()
                lines.append(line)
            except EOFError:
                break
    except KeyboardInterrupt:
        pass
    print("  " + "-" * 50)
    return "\n".join(lines)


def _run_paste_mode() -> None:
    print("\n--- Paste Mode ---")
    date = _interactive_choose_date()
    print(f"Date: {date}")

    source_name = input("\nSource name / headline (optional, press Enter to skip): ").strip()
    if not source_name:
        source_name = f"pasted_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    # Sanitize source name for filename
    safe_name = re.sub(r"[^\w\-]", "_", source_name)[:60]
    file_path = Path("articles") / f"{safe_name}.txt"
    file_path.parent.mkdir(parents=True, exist_ok=True)

    print()
    text = _get_multiline_paste()
    if not text.strip():
        print("\nNo text provided. Nothing saved.")
        return

    # Save raw text to articles/ for reference
    file_path.write_text(text, encoding="utf-8")
    print(f"\n  Saved raw text to: {file_path}")

    print("\n" + "=" * 50)
    print("Extracting facts...")
    print("=" * 50 + "\n")

    count = process_text(text, str(file_path), date)
    print(f"\nDone. {count} fact(s) saved to {FACTS_DB}")


def _run_file_mode() -> None:
    file_path = _interactive_choose_file()
    print(f"\nSelected: {file_path}")
    date = _interactive_choose_date(file_path)
    print(f"Date: {date}")
    print("\n" + "=" * 50)
    print("Extracting facts...")
    print("=" * 50 + "\n")
    process_text_file(file_path, date, "")


if __name__ == "__main__":
    print("=" * 50)
    print("  Databaser — Fact Extraction to SQLite")
    print("=" * 50)
    print()
    print("  [1] Paste text directly (copy-paste from browser)")
    print("  [2] Load from existing file in articles/")
    print()

    while True:
        mode = input("Select mode: ").strip()
        if mode == "1":
            _run_paste_mode()
            break
        elif mode == "2":
            _run_file_mode()
            break
        else:
            print("Invalid choice. Enter 1 or 2.")
