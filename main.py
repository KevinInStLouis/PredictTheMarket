"""
LMAgent Unified Launcher

Simplified pipeline:
  [1] Run Full Pipeline  ->  download -> capture + concurrent article score -> rank

Manual steps:
  [2] Download Emails
  [3] Capture Articles from Emails
  [4] Dual-LLM Article-by-Article Stock Scoring
  [5] Question Workshop
  [6] Run Stock Scoring Engine

[6] Stock Scoring Engine is the legacy question-based scoring step.
The full pipeline now uses article-driven dual-LLM scoring and ranking.
"""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional

# Force UTF-8 console output on Windows so quotes and special characters print safely.
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

# ---------------------------------------------------------------------------
# Data root: ALL data lives in the D: copy of this project. We chdir() here so
# every relative path in this program (results/, articles/, downloaded_emails/,
# company lists, ...) resolves to D:\Coding\LMAgent no matter where the program
# is launched from -- including the old C: copy.
# ---------------------------------------------------------------------------
DATA_ROOT = Path(r"D:\Coding\LMAgent")
try:
    if DATA_ROOT.exists():
        os.chdir(DATA_ROOT)
    else:
        print(f"WARNING: DATA_ROOT not found: {DATA_ROOT} (using current directory)")
except Exception as _e:
    print(f"WARNING: could not chdir to {DATA_ROOT}: {_e}")

try:
    from dashboard import StatusWindow, file_summary
    _DASHBOARD_OK = True
except Exception:
    _DASHBOARD_OK = False

# ---------------------------------------------------------------------------
# Status helpers
# ---------------------------------------------------------------------------

def count_files_in(dir_path: Path, pattern: str = "*") -> int:
    if not dir_path.exists():
        return 0
    return len(list(dir_path.glob(pattern)))


def count_lines_in(file_path: Path) -> int:
    if not file_path.exists():
        return 0
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return sum(1 for _ in f)
    except Exception:
        return 0


def latest_score_date() -> Optional[str]:
    scores_dir = Path("scores")
    if not scores_dir.exists():
        return None
    matrices = sorted(scores_dir.glob("*_matrix.csv"), reverse=True)
    if not matrices:
        return None
    return matrices[0].stem.replace("_matrix", "")


def router_summary() -> str:
    try:
        from llm_router import get_router
        router = get_router()
        stats = router.stats()
        parts = []
        for s in stats:
            avg = f"{s['avg_response_time']:.1f}s" if s['avg_response_time'] else "cold"
            parts.append(f"{s['model'].split(':')[0]}@{avg}")
        return " | ".join(parts)
    except Exception:
        return "unknown"


def question_pool_summary() -> str:
    """Return a short string summarizing the current question pool."""
    try:
        existing = _load_existing_questions()
        if not existing:
            return "0 questions"
        active = sum(1 for q in existing if getattr(q, "active", True))
        total = len(existing)
        return f"{total} questions ({active} active)"
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Menu display
# ---------------------------------------------------------------------------

def print_status():
    import json
    articles_dir = Path("articles")
    emails_dir = Path("downloaded_emails")
    links_csv = Path("gmail_hyperlinks.csv")
    captured_jsonl = Path("results/captured_articles.jsonl")

    # Count captured articles from downloaded_emails/*.json segments
    captured_count = 0
    if emails_dir.exists():
        for f in emails_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                for seg in data.get("segments", []):
                    if seg.get("has_full_text") and seg.get("full_text"):
                        captured_count += 1
            except Exception:
                continue

    print("-" * 60)
    print(f"  Articles:      {count_files_in(articles_dir, '*.txt'):>3} txt files")
    print(f"  Emails:        {count_files_in(emails_dir, '*.txt'):>3} downloaded")
    print(f"  Links:         {max(0, count_lines_in(links_csv) - 1):>3} extracted")
    print(f"  Captured:      {captured_count:>3} articles")
    def count_ts_dates():
        p = Path("results/total_score_timeseries.csv")
        if not p.exists():
            return 0
        try:
            with open(p, "r", encoding="utf-8") as f:
                header = f.readline().strip().split(",")
            return max(0, len(header) - 2)  # minus ticker, company_name
        except Exception:
            return 0

    latest = latest_score_date()
    print(f"  Latest scores: {latest or 'none'}")
    print(f"  Timeseries:    {count_ts_dates()} date(s)")
    print(f"  Router:        {router_summary()}")
    print(f"  Question pool: {question_pool_summary()}")
    print("-" * 60)


def show_menu():
    print("\n" + "=" * 60)
    print("  LMAgent Unified Launcher")
    print("=" * 60)
    print()
    print("  PIPELINE")
    print("  [1] Run Full Pipeline")
    print("       (download -> capture + concurrent article score -> rank)")
    print()
    print("  MANUAL STEPS")
    print("  [2] Download Emails")
    print("  [3] Capture Articles from Emails")
    print("  [4] Dual-LLM Article-by-Article Stock Scoring")
    print("  [5] Question Workshop")
    print("  [6] Run Stock Scoring Engine")
    print()
    print("  UTILITIES")
    print("  [7] Check Ollama Connection")
    print("  [8] Calculate Dual-LLM Rankings")
    print("  [9] Gainer Probability Analysis (Random-Walk PMF)")
    print("  [10] TimeSeries Long-Hold Analyzer")
    print()
    print("  [0] Exit")
    print("=" * 60)
    print_status()


# ---------------------------------------------------------------------------
# Launch helpers
# ---------------------------------------------------------------------------

def run_script(name: str, *extra_args: str) -> bool:
    script = Path(name)
    if not script.exists():
        print(f"ERROR: {name} not found!")
        return False
    try:
        result = subprocess.run(
            [sys.executable, str(script), *extra_args],
            cwd=Path.cwd(),
            capture_output=False,
        )
        return result.returncode == 0
    except KeyboardInterrupt:
        print("\n[Interrupted]")
        return False
    except Exception as e:
        print(f"ERROR running {name}: {e}")
        return False


def run_scoring_engine():
    """Launch the scoring engine, optionally resuming or starting fresh."""
    import config

    progress_json = config.PROGRESS_JSON
    scores_csv = config.SCORES_CSV
    reasoning_csv = config.REASONING_CSV
    db_path = config.DB_PATH

    has_progress = progress_json.exists()

    print("\n" + "=" * 60)
    print("  Run Stock Scoring Engine")
    print("=" * 60)

    if has_progress:
        print(f"\n  Found previous run progress: {progress_json.name}")
        print("  [r] Resume previous run")
        print("  [f] Start fresh run (delete progress, keep old DB entries)")
        print("  [F] Start fresh run and reset database")
        print("  [q] Quit")
        choice = input("\n  Choice [r]: ").strip().lower()

        if choice == "q":
            print("  Scoring cancelled.")
            return
        elif choice == "f":
            _backup_file(progress_json)
            _backup_file(scores_csv)
            _backup_file(reasoning_csv)
            try:
                progress_json.unlink(missing_ok=True)
                print(f"  ✓ Deleted {progress_json.name}; starting fresh run.")
            except Exception as e:
                print(f"  [WARN] Could not delete progress file: {e}")
        elif choice == "F":
            _backup_file(progress_json)
            _backup_file(scores_csv)
            _backup_file(reasoning_csv)
            _backup_file(db_path)
            try:
                progress_json.unlink(missing_ok=True)
                db_path.unlink(missing_ok=True)
                print(f"  ✓ Deleted progress and database; starting completely fresh run.")
            except Exception as e:
                print(f"  [WARN] Could not reset files: {e}")
        else:
            print("  Resuming previous run.")
    else:
        print("  No previous progress found. Starting new run.")

    run_script("scoring_engine.py")


def _backup_file(path: Path) -> None:
    """Back up a file with a timestamp suffix if it exists."""
    if not path.exists():
        return
    from datetime import datetime
    suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = path.with_suffix(f"{path.suffix}.{suffix}.bak")
    try:
        path.rename(backup)
        print(f"  ✓ Backed up {path.name} → {backup.name}")
    except Exception as e:
        print(f"  [WARN] Could not back up {path.name}: {e}")


# ---------------------------------------------------------------------------
# Interactive accuracy tracker
# ---------------------------------------------------------------------------

def run_accuracy_tracker():
    try:
        from accuracy_tracker import init_accuracy_db, generate_report
    except ImportError as e:
        print(f"Import error: {e}")
        return

    scores_dir = Path("scores")
    if not scores_dir.exists():
        print("No scores/ directory found.")
        return

    matrices = sorted(scores_dir.glob("*_matrix.csv"))
    dates = sorted({m.stem.replace("_matrix", "") for m in matrices})
    if len(dates) < 2:
        print(f"Need at least 2 weekly matrices. Found: {len(dates)}")
        return

    print("\nAvailable score weeks:")
    for i, d in enumerate(dates, 1):
        print(f"  {i}. {d}")

    try:
        p = input("\nPrediction week number: ").strip()
        o = input("Outcome week number: ").strip()
        pred = dates[int(p) - 1]
        out = dates[int(o) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return

    print(f"\nComparing {pred} -> {out}...")
    try:
        init_accuracy_db()
        report = generate_report(pred, out)
        if "error" in report:
            print(f"Error: {report['error']}")
            return
        print(f"\n  Tickers analyzed:     {report['tickers_analyzed']}")
        print(f"  Directional accuracy: {report['directional_accuracy_pct']:.1f}%")
        print(f"  Top decile return:    {report['top_decile_avg_return_pct']:.2f}%")
        print(f"  Bottom decile return: {report['bottom_decile_avg_return_pct']:.2f}%")
        print(f"  Spread:               {report['spread_pct']:.2f}%")
    except Exception as e:
        print(f"Error: {e}")


# ---------------------------------------------------------------------------
# Interactive ranker
# ---------------------------------------------------------------------------

def run_ranker():
    try:
        from ranker import rank_stocks_from_scores
    except ImportError as e:
        print(f"Import error: {e}")
        return

    scores_dir = Path("scores")
    matrices = sorted(scores_dir.glob("*_matrix.csv"), reverse=True)
    if not matrices:
        print("No score matrices found in scores/")
        return

    print("\nAvailable matrices:")
    for i, m in enumerate(matrices[:5], 1):
        print(f"  {i}. {m.name}")

    choice = input("Select (1) or press Enter for latest: ").strip()
    try:
        idx = int(choice) - 1 if choice else 0
        target = matrices[idx]
    except (ValueError, IndexError):
        print("Invalid.")
        return

    ranked = rank_stocks_from_scores(target)
    print(f"\nTop 10 from {target.name}:")
    for r in ranked[:10]:
        print(f"  {r.rank:>3}. {r.ticker:<6} {r.total_score:>4}  {r.company_name}")


# ---------------------------------------------------------------------------
# Question helpers
# ---------------------------------------------------------------------------

def _make_question_id(text: str) -> str:
    """Create a short ID from question text."""
    import re
    from datetime import datetime
    cleaned = text.lower()
    if cleaned.startswith("is "):
        cleaned = cleaned[3:]
    elif cleaned.startswith("are "):
        cleaned = cleaned[4:]
    words = re.findall(r"[a-z]+", cleaned)[:5]
    slug = "_".join(words)
    date_suffix = datetime.now().strftime("%m%d")
    candidate = f"{slug}_{date_suffix}"[:50]
    if not candidate.replace("_", ""):
        candidate = f"q_{date_suffix}_{datetime.now().strftime('%H%M%S')}"

    # Ensure uniqueness — append counter if this ID already exists
    existing = _load_existing_questions()
    existing_ids = {q.id for q in existing}
    if candidate not in existing_ids:
        return candidate

    counter = 2
    while f"{candidate}_{counter}" in existing_ids:
        counter += 1
    return f"{candidate}_{counter}"


def _load_existing_questions() -> list:
    """Load current QUESTIONS list from questions.py if it exists."""
    import sys
    path = Path("questions.py")
    if not path.exists():
        return []
    try:
        if "questions" in sys.modules:
            del sys.modules["questions"]
        import questions
        return list(questions.QUESTIONS)
    except Exception as e:
        print(f"[WARN] Could not read existing questions.py: {e}")
        return []


def _save_questions_py(questions: list) -> None:
    """Rewrite questions.py with the given list of Question objects."""
    lines = [
        '"""',
        "Macro questions for stock scoring.",
        "",
        "Edit this file to add/modify questions. Each question needs:",
        "- id: unique identifier (used in filenames/DB)",
        "- text: the actual question text",
        "- category: optional grouping (rates, inflation, growth, etc.)",
        "- active: whether this question is included in scoring runs",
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
        lines.append(f'        active={getattr(q, "active", True)},')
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
        "    raise KeyError(f\"Question ID '{qid}' not found\")",
    ])
    Path("questions.py").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _append_question_to_txt(text: str, qid: str, txt_path: Path = Path("questions/questions.txt")) -> None:
    """Append question to numbered text file for question_loader compatibility."""
    import re
    txt_path.parent.mkdir(parents=True, exist_ok=True)
    highest = 0
    if txt_path.exists():
        content = txt_path.read_text(encoding="utf-8")
        for line in content.splitlines():
            m = re.match(r"^\s*(\d+)[:.\)]\s*", line)
            if m:
                highest = max(highest, int(m.group(1)))
    next_num = highest + 1
    with open(txt_path, "a", encoding="utf-8") as f:
        if highest > 0:
            f.write("\n")
        f.write(f"{next_num}. {text}\n")
        f.write(f"    # id: {qid}\n")


# ---------------------------------------------------------------------------
# Question Workshop
# ---------------------------------------------------------------------------

def _question_workshop_menu(questions: list):
    """Display the question workshop status."""
    active = sum(1 for q in questions if getattr(q, "active", True))
    inactive = len(questions) - active
    print()
    print("-" * 60)
    print(f"  Pool: {len(questions)} total  |  {active} active  |  {inactive} inactive")
    print("-" * 60)


def _question_listing(questions: list):
    """Print numbered list of all questions with status."""
    if not questions:
        print("\n  (empty pool)")
        return
    print()
    for i, q in enumerate(questions, 1):
        status = "✓" if getattr(q, "active", True) else "✗"
        text = q.text[:70] + "..." if len(q.text) > 70 else q.text
        print(f"  {i:>2}. [{status}] {q.id:<30} {text}")


def _toggle_question_active(questions: list, idx: int) -> list:
    """Toggle the active flag on a question by index (1-based)."""
    if idx < 1 or idx > len(questions):
        print("Invalid selection.")
        return questions
    from models import Question
    old = questions[idx - 1]
    new_active = not getattr(old, "active", True)
    new_q = Question(
        id=old.id,
        text=old.text,
        category=getattr(old, "category", "macro"),
        active=new_active,
    )
    questions[idx - 1] = new_q
    _save_questions_py(questions)
    state = "activated" if new_active else "deactivated"
    print(f"\n  Question '{old.id}' {state}.")
    return questions


def run_generate_questions():
    """Interactive prompt -> external LLM -> save question."""
    from datetime import datetime
    from models import Question

    print("\n" + "=" * 60)
    print("  Generate Questions")
    print("=" * 60)
    print()

    date_str = datetime.now().strftime("%Y-%m-%d")

    prompt = (
        'Include the date. Please create a question, which begins with "Is" '
        "(assuming that the particular NYSE company is already named), "
        "to ask based on the following facts and to determine for each "
        "company on the NYSE whether it is bullish, bearish, or neutral.\n\n"
        "CRITICAL CONTEXT:\n"
        "- The question will be asked about EVERY stock on the NYSE.\n"
        "- The company named in the article is ALMOST CERTAINLY NOT the company the question is about.\n"
        "- Most NYSE companies have no direct connection to the article.\n"
        "- Your job is to write a question that tests whether a generic NYSE company is bullish, bearish, or neutral BECAUSE OF the news.\n\n"
        "Rules for the question:\n"
        '1. Begin with the word "Is".\n'
        '2. The NYSE company has already been named; refer to it as "the company".\n'
        "3. Ask whether the NEWS EVENT affects the GENERIC NYSE COMPANY through sales, revenue, costs, demand, operations, or supply chain.\n"
        "4. Do NOT assume the company is in a specific industry or sells a specific product mentioned in the article.\n"
        "5. Include the date in the question.\n"
        "6. The answer indicates whether the company is bullish, bearish, or neutral.\n"
        "7. Do NOT ask about regulators, countries, deals, or markets in general.\n\n"
        "Good examples:\n"
        '- "Is the company likely to benefit from the EU approving the Paramount-Warner Bros. merger on June 29, 2026?"\n'
        '- "Is the company likely to see increased sales or demand because of the heatwave on June 29, 2026?"\n'
        '- "Is the company\'s supply chain or operations likely to be harmed by the heatwave on June 29, 2026?"\n\n'
        "Bad examples:\n"
        '- "Is the company likely to benefit from being nominated for multiple awards on June 29, 2026?" (wrong: assumes the company is the nominee)\n'
        '- "Is the company an outdoor movie theater operator that could benefit from a heatwave on June 29, 2026?" (wrong: assumes a specific business model)\n'
        '- "Is the company likely to benefit from increased demand for air conditioning during the heatwave on June 29, 2026?" (wrong: assumes the company sells AC units)\n'
        '- "Is the EU likely to approve the Paramount-Warner Bros. merger?" (wrong subject: the EU)\n'
        '- "Is the deal expected to close in 2026?" (wrong subject: the deal)\n\n'
        "Facts/context:"
    )

    print("Copy the prompt below and paste it into your LLM (ChatGPT, Claude, etc.):")
    print("Add your facts/context after 'Facts/context:', then paste ONLY the LLM's output back here.")
    print("-" * 60)
    print(prompt)
    print("-" * 60)
    print()

    print("Paste the generated question below.")
    print("Press Enter on an empty line when you are done:")
    print()

    lines = []
    while True:
        try:
            line = input()
            if line.strip() == "":
                break
            lines.append(line)
        except (EOFError, KeyboardInterrupt):
            break

    question_text = " ".join(lines).strip()
    if not question_text:
        print("\nNo question provided. Nothing saved.")
        return

    qid = _make_question_id(question_text)

    existing = _load_existing_questions()
    existing.append(Question(id=qid, text=question_text, category="macro", active=True))
    _save_questions_py(existing)

    _append_question_to_txt(question_text, qid)

    print(f"\n✓ Saved question (id: {qid})")
    print(f"  Text: {question_text[:80]}{'...' if len(question_text) > 80 else ''}")
    print(f"  Total questions now: {len(existing)}")


def _dashboard_for_workshop() -> "StatusWindow | None":
    """Open a status window for the Question Workshop."""
    if not _DASHBOARD_OK:
        return None
    try:
        questions = _load_existing_questions()
        active = sum(1 for q in questions if getattr(q, "active", True))
        inactive = len(questions) - active
        win = StatusWindow("Question Workshop")
        win.set_field("Source", "questions.py")
        win.set_field("Destination", "Stock Scoring Engine → results/")
        win.set_status("Total questions", str(len(questions)))
        win.set_status("Active", str(active))
        win.set_status("Inactive", str(inactive))
        win.log("Question Workshop ready.")
        return win
    except Exception:
        return None


def run_question_workshop():
    """Interactive sub-menu for managing the question pool."""
    from models import Question

    dash = _dashboard_for_workshop()

    while True:
        questions = _load_existing_questions()

        print("\n" + "=" * 60)
        print("  Question Workshop")
        print("  Build & manage the question pool that feeds the Scoring Engine")
        print("=" * 60)
        _question_workshop_menu(questions)

        print("  [1] View all questions")
        print("  [2] Add new question (paste from LLM)")
        print("  [3] Toggle active / inactive")
        print("  [4] Remove a question")
        print("  [5] Import suggested questions from News Analyzer")
        print("  [0] Back to main menu")
        print("-" * 60)

        choice = input("Select option: ").strip()

        if choice == "0":
            break
        elif choice == "1":
            _question_listing(questions)
        elif choice == "2":
            if dash:
                dash.log("Adding new question...")
            run_generate_questions()
            questions = _load_existing_questions()
            if dash:
                active = sum(1 for q in questions if getattr(q, "active", True))
                dash.set_status("Total questions", str(len(questions)))
                dash.set_status("Active", str(active))
        elif choice == "3":
            _question_listing(questions)
            if not questions:
                continue
            sel = input("Toggle which question number? ").strip()
            try:
                questions = _toggle_question_active(questions, int(sel))
                if dash:
                    active = sum(1 for q in questions if getattr(q, "active", True))
                    dash.set_status("Active", str(active))
                    dash.set_status("Inactive", str(len(questions) - active))
            except ValueError:
                print("Invalid number.")
        elif choice == "4":
            _question_listing(questions)
            if not questions:
                continue
            sel = input("Remove which question number? ").strip()
            try:
                idx = int(sel) - 1
                if 0 <= idx < len(questions):
                    removed = questions.pop(idx)
                    _save_questions_py(questions)
                    print(f"\n  Removed '{removed.id}'.")
                    if dash:
                        dash.log(f"Removed question: {removed.id}")
                        active = sum(1 for q in questions if getattr(q, "active", True))
                        dash.set_status("Total questions", str(len(questions)))
                        dash.set_status("Active", str(active))
                        dash.set_status("Inactive", str(len(questions) - active))
                else:
                    print("Invalid number.")
            except ValueError:
                print("Invalid number.")
        elif choice == "5":
            _import_suggested_from_news_analyzer()
        else:
            print("\nInvalid choice.")

    if dash and not dash.is_closed():
        dash.log("Closing workshop dashboard.")
        dash.close()


def _import_suggested_from_news_analyzer():
    """Run a quick news-analyzer scan and let user import suggested questions."""
    from models import Question
    try:
        from news_analyzer import NewsItem, analyze_batch, suggest_questions_from_analysis
        from company_loader import load_companies
        import config
    except ImportError as e:
        print(f"Import error: {e}")
        return

    print("\n--- News Analyzer → Question Import ---")
    print("Enter a headline to scan against the stock universe.")
    headline = input("Headline: ").strip()
    if not headline:
        print("No headline provided.")
        return
    summary = input("Summary (optional): ").strip()

    news = NewsItem(headline=headline, summary=summary)
    try:
        companies = load_companies(config.COMPANIES_PATH)
        stocks = [
            __import__("news_analyzer").Stock(
                ticker=c.ticker,
                sector="unknown",
                market_cap_tier="mid",
                beta=1.0,
                business_description=c.name,
            )
            for c in companies
        ]
    except Exception as e:
        print(f"Could not load stock universe: {e}")
        return

    print(f"\nScanning {len(stocks)} stocks...")
    results = analyze_batch([news], stocks)
    # Take top 10 with exposure
    top = [r for r in results if r.exposure.value != "none"][:10]
    if not top:
        print("No exposed stocks found. No questions to import.")
        return

    # Collect unique suggested questions
    suggestions: list[tuple[str, str]] = []  # (question_text, source_ticker)
    for r in top:
        for q in suggest_questions_from_analysis(r):
            if q not in [s[0] for s in suggestions]:
                suggestions.append((q, r.ticker))

    if not suggestions:
        print("No concrete suggestions generated.")
        return

    print(f"\nTop exposed tickers: {', '.join(r.ticker for r in top[:5])}")
    print(f"Generated {len(suggestions)} suggested question(s):")
    for i, (q, t) in enumerate(suggestions, 1):
        print(f"  {i}. [{t}] {q}")

    sel = input("\nEnter numbers to import (comma-separated, or 'all'): ").strip().lower()
    if not sel:
        return

    existing = _load_existing_questions()
    existing_texts = {q.text.lower() for q in existing}
    imported = 0

    indices: list[int] = []
    if sel == "all":
        indices = list(range(len(suggestions)))
    else:
        for part in sel.split(","):
            try:
                indices.append(int(part.strip()) - 1)
            except ValueError:
                pass

    for idx in indices:
        if 0 <= idx < len(suggestions):
            q_text, t = suggestions[idx]
            if q_text.lower() in existing_texts:
                print(f"  Skipping duplicate: {q_text[:60]}...")
                continue
            qid = _make_question_id(q_text)
            existing.append(Question(id=qid, text=q_text, category="news_driven", active=True))
            existing_texts.add(q_text.lower())
            imported += 1

    if imported:
        _save_questions_py(existing)
        print(f"\n✓ Imported {imported} question(s). Pool now has {len(existing)} total.")
    else:
        print("\nNo new questions imported.")


# ---------------------------------------------------------------------------
# Article Capture — open links, paste full articles
# ---------------------------------------------------------------------------

def _dashboard_for_capture(email_subject: str = "", link_count: int = 0) -> "StatusWindow | None":
    """Open a status window for the article capture workflow."""
    if not _DASHBOARD_OK:
        return None
    try:
        win = StatusWindow("Article Capture HUD")
        win.set_field("Source", f"Email: {email_subject[:50]}")
        win.set_field("Destination", "Paste full text back into console")
        win.set_status("Links to capture", str(link_count))
        win.set_status("Current", "—")
        win.set_status("Captured", "0")
        win.set_status("Skipped", "0")
        win.log("HUD ready.")
        return win
    except Exception as e:
        print(f"[Dashboard warning] {e}")
        return None


# ---------------------------------------------------------------------------
# Full pipeline helpers
# ---------------------------------------------------------------------------

def _collect_uncaptured_segments(json_dir: Path) -> list[dict]:
    """Build a queue of all segments with links that have not been captured yet."""
    import json

    queue: list[dict] = []
    for f in sorted(json_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            email_subject = data.get("subject", "Unknown")
            for seg in data.get("segments", []):
                links = seg.get("links", [])
                if not links and seg.get("link"):
                    links = [{"text": seg.get("link_text", ""), "url": seg.get("link", "")}]
                if links and not seg.get("has_full_text"):
                    queue.append({
                        "file": f,
                        "data": data,
                        "segment": seg,
                        "email_subject": email_subject,
                        "modified": False,
                    })
        except Exception:
            continue
    return queue


def _capture_one_segment(item: dict) -> Optional[str]:
    """
    Open browser and capture full text for one segment.
    Returns None normally, or "quit" if the user chose Save & Quit.
    """
    import json
    import webbrowser

    seg = item["segment"]
    headline = seg.get("headline", "Untitled")
    snippet = seg.get("snippet", "")
    links = seg.get("links", [])
    if not links and seg.get("link"):
        links = [{"text": seg.get("link_text", ""), "url": seg.get("link", "")}]
    primary = links[0] if links else {}
    url = primary.get("url", "")
    email_subject = item["email_subject"]

    print(f"\n{'─'*60}")
    print(f"  Email:    {email_subject[:50]}")
    print(f"  Headline: {headline}")
    if snippet:
        print(f"  Snippet:  {snippet[:180]}...")
    if url:
        print(f"  URL:      {url}")
    print(f"{'─'*60}")

    if url:
        try:
            webbrowser.open(url)
            print("  [Browser opened]")
        except Exception as e:
            print(f"  [Could not open browser: {e}]")
            print(f"  Please manually open: {url}")

    # Prompt for paste (popup when possible, console fallback)
    dialog_used = False
    full_text = None
    action = "skip"
    if _DASHBOARD_OK:
        try:
            from dashboard import text_paste_dialog
            full_text, action = text_paste_dialog(
                title=f"Paste Article — {headline[:50]}",
                headline=headline,
                url=url,
            )
            dialog_used = True
        except Exception as e:
            print(f"  [Paste dialog error: {e}]")

    if not dialog_used:
        print("\n  Paste the article text below.")
        print("  - Press Enter TWICE on blank lines to SAVE & CONTINUE.")
        print("  - Type 'S' and press Enter to SKIP this article.")
        print("  - Type 'Q' and press Enter to SAVE & QUIT.")
        lines = []
        blank_count = 0
        while True:
            try:
                line = input()
                if line.strip().lower() == "q":
                    action = "quit"
                    break
                if line.strip().lower() == "s":
                    action = "skip"
                    break
                if line.strip() == "":
                    blank_count += 1
                    if blank_count >= 2:
                        action = "continue"
                        break
                    lines.append(line)
                else:
                    blank_count = 0
                    lines.append(line)
            except EOFError:
                action = "continue"
                break
        full_text = "\n".join(lines).strip() or None

    if action == "quit":
        if full_text:
            seg["full_text"] = full_text
            seg["has_full_text"] = True
            item["modified"] = True
            print("  ✓ Saved. Quitting capture...")
        else:
            seg["has_full_text"] = True
            seg["full_text"] = ""
            item["modified"] = True
            print("  Nothing to save. Quitting capture...")
        return "quit"

    if action == "continue" and full_text:
        seg["full_text"] = full_text
        seg["has_full_text"] = True
        item["modified"] = True
        print("  ✓ Saved. Moving to next article...")
    else:
        seg["has_full_text"] = True
        seg["full_text"] = ""
        item["modified"] = True
        print("  Skipped. Moving to next article...")

    return None


def _save_captured_segments(queue: list[dict]) -> None:
    """Write any modified JSON files back to disk."""
    import json

    saved = 0
    for item in queue:
        if item.get("modified"):
            try:
                item["file"].write_text(
                    json.dumps(item["data"], indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                saved += 1
            except Exception as e:
                print(f"  [Could not save {item['file'].name}: {e}]")
    if saved:
        print(f"\n  ✓ Saved {saved} file(s).")


def _collect_captured_articles(json_dir: Path, skip_categories: set[str] | None = None) -> list[dict]:
    """Collect all segments that have non-empty full_text, optionally skipping categories."""
    import json

    if skip_categories is None:
        skip_categories = {"ner"}

    captured = []
    for f in json_dir.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            for seg in data.get("segments", []):
                if seg.get("category", "").lower() in skip_categories:
                    continue
                if seg.get("has_full_text") and seg.get("full_text"):
                    captured.append({
                        "headline": seg.get("headline", "Untitled"),
                        "snippet": seg.get("snippet", ""),
                        "full_text": seg.get("full_text", ""),
                        "link": seg.get("link", ""),
                        "source": data.get("sender", "Unknown"),
                        "date": data.get("date", ""),
                        "email_subject": data.get("subject", ""),
                    })
        except Exception:
            continue
    return captured


def _import_selected_suggestions(suggestions: list[str], selection: str) -> int:
    """Import user-selected universal questions into questions.py."""
    from models import Question

    existing = _load_existing_questions()
    existing_texts = {q.text.lower() for q in existing}
    imported = 0

    indices: list[int] = []
    if selection == "all":
        indices = list(range(len(suggestions)))
    else:
        for part in selection.split(","):
            try:
                idx = int(part.strip()) - 1
                if 0 <= idx < len(suggestions):
                    indices.append(idx)
            except ValueError:
                pass

    for idx in indices:
        q_text = suggestions[idx]
        if q_text.lower() in existing_texts:
            print(f"    Skipping duplicate: {q_text[:60]}...")
            continue
        qid = _make_question_id(q_text)
        existing.append(Question(id=qid, text=q_text, category="news_driven", active=True))
        existing_texts.add(q_text.lower())
        imported += 1

    if imported:
        _save_questions_py(existing)
    return imported


def _score_one_article_to_matrix(
    article: dict,
    companies: list,
    matrix_path: Path,
    max_workers: int = 6,
    debug_fn: Optional[Callable[[str], None]] = None,
) -> None:
    """
    Score one article against all companies and append its column to the matrix CSV.
    """
    import json
    import csv
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from llm_client import dual_article_score

    if debug_fn is None:
        def debug_fn(msg: str) -> None:  # type: ignore[assignment]
            pass

    headline = article["headline"]
    text = article["full_text"] or article["snippet"]
    col_name = article.get("col_name") or f"Article {article.get('idx', 1)}: {headline[:60]}"

    # Load existing matrix
    matrix: dict[str, dict] = {}
    article_columns: list[str] = []
    if matrix_path.exists():
        with matrix_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames:
                article_columns = [c for c in reader.fieldnames if c not in ("ticker", "company_name")]
                for row in reader:
                    ticker = row["ticker"]
                    matrix[ticker] = {"company_name": row.get("company_name", ""), "scores": {}}
                    for col in article_columns:
                        matrix[ticker]["scores"][col] = row.get(col, "")

    if col_name in article_columns:
        debug_fn(f"Skipping already-scored column: {col_name}")
        return

    article_columns.append(col_name)

    debug_fn(f"Scoring article: {headline[:60]!r}, companies={len(companies)}")
    completed = 0
    failed = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(dual_article_score, headline, text, c.ticker, c.name): c
            for c in companies
        }

        for future in as_completed(futures):
            company = futures[future]
            try:
                result = future.result()
                completed += 1
            except Exception as e:
                debug_fn(f"Company {company.ticker}: {type(e).__name__}: {e}")
                failed += 1
                result = {"direction": 0, "likelihood": 50, "revision": 0, "bs": 0.0, "x": 0.0}

            if company.ticker not in matrix:
                matrix[company.ticker] = {"company_name": company.name, "scores": {}}
            matrix[company.ticker]["scores"][col_name] = json.dumps(result)

    # Rewrite entire matrix with the new column
    matrix_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["ticker", "company_name"] + article_columns
    with matrix_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for ticker in sorted(matrix.keys()):
            row = {
                "ticker": ticker,
                "company_name": matrix[ticker]["company_name"],
            }
            for col in article_columns:
                row[col] = matrix[ticker]["scores"].get(col, "")
            writer.writerow(row)

    debug_fn(f"Article complete: {completed} scored, {failed} failed")


def _article_scoring_worker(
    article_queue: "queue.Queue",
    companies: list,
    matrix_path: Path,
    stop_event: "threading.Event",
    debug_fn: Optional[Callable[[str], None]] = None,
) -> None:
    """
    Background worker: consume articles from queue, score each one,
    update the matrix CSV, and recompute rankings.
    """
    while not stop_event.is_set():
        try:
            article = article_queue.get(timeout=1)
        except Exception:
            continue

        if article is None:  # sentinel
            article_queue.task_done()
            break

        try:
            _score_one_article_to_matrix(article, companies, matrix_path, debug_fn=debug_fn)
            print(f"\n  [Scoring complete] {article['headline'][:60]}...")
            if matrix_path.exists():
                run_dual_llm_rankings()
        except Exception as e:
            if debug_fn:
                debug_fn(f"Error scoring article {article.get('headline', '')[:40]}: {e}")

        article_queue.task_done()


def run_full_pipeline():
    """
    Guided end-to-end pipeline:
      1) Download emails
      2) Capture articles and concurrently score them with dual-LLM
      3) Continuously update stock rankings from article scores
    """
    import json
    import threading
    import queue as queue_module

    print("\n" + "=" * 60)
    print("  Run Full Pipeline")
    print("=" * 60)
    print("\n  This will: download → capture articles → (concurrent) article score → rank.")

    # ------------------------------------------------------------------
    # 1. Download
    # ------------------------------------------------------------------
    print("\n[1/3] Downloading emails...")
    try:
        from gmail_downloader import download_preset
        rc = download_preset(preset_name="deep-dive", limit=100)
        if rc != 0:
            print("\n  Download step failed. Stopping pipeline.")
            return
    except Exception as e:
        print(f"\n  Download error: {e}")
        return

    # ------------------------------------------------------------------
    # 2. Capture articles + concurrent dual-LLM scoring
    # ------------------------------------------------------------------
    print("\n[2/3] Capturing articles (scoring starts after the first article)...")
    json_dir = Path("downloaded_emails")
    if not json_dir.exists():
        print("  No downloaded_emails/ folder found.")
        return

    segment_queue = _collect_uncaptured_segments(json_dir)
    if not segment_queue:
        print("  No uncaptured links found.")
        return

    print(f"  Found {len(segment_queue)} uncaptured link(s) across all emails.")

    # Load company universe
    try:
        from company_loader import load_companies
        import config

        companies = load_companies(config.COMPANIES_PATH)
    except Exception as e:
        print(f"Could not load company list: {e}")
        return

    if not companies:
        print("No companies loaded.")
        return

    results_dir = Path("results")
    results_dir.mkdir(parents=True, exist_ok=True)
    matrix_path = results_dir / "dual_llm_scores.csv"
    debug_path = results_dir / "pipeline_scoring_debug.log"

    def _debug(msg: str) -> None:
        line = f"[{datetime.now().isoformat()}] {msg}"
        print(f"  [DEBUG] {msg}")
        try:
            with debug_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception:
            pass

    article_queue: queue_module.Queue = queue_module.Queue()
    stop_event = threading.Event()

    worker = threading.Thread(
        target=_article_scoring_worker,
        args=(article_queue, companies, matrix_path, stop_event, _debug),
        daemon=False,
    )
    worker.start()

    try:
        for i, item in enumerate(segment_queue, 1):
            print(f"\n  --- Article {i}/{len(segment_queue)} ---")
            action = _capture_one_segment(item)

            # Save immediately so the captured text is persisted
            if item.get("modified"):
                try:
                    item["file"].write_text(
                        json.dumps(item["data"], indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
                except Exception as e:
                    print(f"  [Could not save {item['file'].name}: {e}]")

            seg = item.get("segment", {})
            full_text = (seg.get("full_text") or "").strip()
            if full_text and item.get("modified"):
                article = {
                    "headline": seg.get("headline", "Untitled"),
                    "snippet": seg.get("snippet", ""),
                    "full_text": full_text,
                    "link": seg.get("link", ""),
                    "source": item["data"].get("sender", "Unknown"),
                    "date": item["data"].get("date", ""),
                    "idx": i,
                }
                article_queue.put(article)
                print("  [Queued for scoring]")

            if action == "quit":
                print("\n  Quitting capture. Finishing any queued scoring...")
                break

    except KeyboardInterrupt:
        print("\n  [Interrupt received] Finishing any queued scoring...")

    # Signal worker to finish and wait
    article_queue.put(None)
    article_queue.join()
    stop_event.set()
    worker.join(timeout=5)

    # ------------------------------------------------------------------
    # 3. Final ranking update
    # ------------------------------------------------------------------
    print("\n[3/3] Final ranking update...")
    if matrix_path.exists():
        run_dual_llm_rankings()
    else:
        print("  No article score matrix found.")


def run_capture_articles():
    """
    Automatic link-by-link capture workflow.
    Finds the next uncaptured article link across all downloaded emails,
    opens it in the browser, and prompts for the pasted text. Repeats
    until there are no more uncaptured links or the user quits.
    Segments with no links are silently skipped.
    Links skipped 5 times are automatically skipped in the future.
    """
    import json
    import webbrowser

    json_dir = Path("downloaded_emails")
    if not json_dir.exists():
        print("No downloaded_emails/ folder found. Run [1] or [2] first.")
        return

    SKIP_COUNTS_PATH = Path("link_skip_counts.json")
    AUTO_SKIP_THRESHOLD = 5

    def _load_skip_counts() -> dict[str, int]:
        if not SKIP_COUNTS_PATH.exists():
            return {}
        try:
            return json.loads(SKIP_COUNTS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_skip_counts(counts: dict[str, int]) -> None:
        try:
            SKIP_COUNTS_PATH.write_text(json.dumps(counts, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            print(f"  [WARN] Could not save skip counts: {e}")

    skip_counts = _load_skip_counts()

    # Cache loaded email data and track modified files
    email_cache: dict[Path, dict] = {}
    modified_files: set[Path] = set()

    def _load_email(path: Path) -> Optional[dict]:
        if path in email_cache:
            return email_cache[path]
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            email_cache[path] = data
            return data
        except Exception as e:
            print(f"Could not read {path.name}: {e}")
            return None

    def _get_links(seg: dict) -> list:
        links = seg.get("links", [])
        if not links and seg.get("link"):
            links = [{"text": seg.get("link_text", ""), "url": seg.get("link", "")}]
        return links

    def _find_next_uncaptured() -> Optional[tuple[Path, dict, dict]]:
        """Return (file_path, email_data, segment) for the next uncaptured link."""
        json_files = sorted(json_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in json_files:
            data = _load_email(path)
            if data is None:
                continue
            for seg in data.get("segments", []):
                links = _get_links(seg)
                if links and not seg.get("has_full_text"):
                    return path, data, seg
        return None

    total_captured = 0
    total_skipped = 0

    print("\n" + "=" * 60)
    print("  Capture Articles from Downloaded Emails")
    print("=" * 60)
    print("  Automatically finding the next uncaptured article link...")

    while True:
        found = _find_next_uncaptured()
        if found is None:
            print("\n  No more uncaptured links.")
            print(f"  Session total: {total_captured} captured, {total_skipped} skipped.")
            break

        target, data, seg = found
        email_subject = data.get("subject", "Unknown")
        headline = seg.get("headline", "Untitled")
        snippet = seg.get("snippet", "")
        links = _get_links(seg)
        primary = links[0] if links else {}
        url = primary.get("url", "")

        # Auto-skip links that have been skipped too many times
        if url and skip_counts.get(url, 0) >= AUTO_SKIP_THRESHOLD:
            print(f"\n  [AUTO-SKIP] This link has been skipped {AUTO_SKIP_THRESHOLD}+ times: {url[:60]}...")
            seg["has_full_text"] = True
            seg["full_text"] = ""
            total_skipped += 1
            modified_files.add(target)
            continue

        print(f"\n{'─'*60}")
        print(f"  Email:    {email_subject[:60]}")
        print(f"  Headline: {headline}")
        if snippet:
            print(f"  Snippet:  {snippet[:180]}...")
        if url:
            print(f"  URL:      {url}")
        print(f"{'─'*60}")

        # Auto-open in browser
        if url:
            try:
                webbrowser.open(url)
                print("  [Browser opened]")
            except Exception as e:
                print(f"  [Could not open browser: {e}]")
                print(f"  Please manually open: {url}")

        # Prompt for paste (popup when possible, console fallback)
        dialog_used = False
        full_text = None
        action = "skip"
        if _DASHBOARD_OK:
            try:
                from dashboard import text_paste_dialog
                full_text, action = text_paste_dialog(
                    title=f"Paste Article — {headline[:50]}",
                    headline=headline,
                    url=url,
                )
                dialog_used = True
            except Exception as e:
                print(f"  [Paste dialog error: {e}]")

        if not dialog_used:
            print("\n  Paste the article text below.")
            print("  - Press Enter TWICE on blank lines to SAVE & CONTINUE.")
            print("  - Type 'S' and press Enter to SKIP this article.")
            print("  - Type 'Q' and press Enter to SAVE & QUIT capture.")
            lines = []
            blank_count = 0
            while True:
                try:
                    line = input()
                    if line.strip().lower() == "q":
                        action = "quit"
                        break
                    if line.strip().lower() == "s":
                        action = "skip"
                        break
                    if line.strip() == "":
                        blank_count += 1
                        if blank_count >= 2:
                            action = "continue"
                            break
                        lines.append(line)
                    else:
                        blank_count = 0
                        lines.append(line)
                except EOFError:
                    action = "continue"
                    break
            full_text = "\n".join(lines).strip() or None

        if action == "quit":
            if full_text:
                seg["full_text"] = full_text
                seg["has_full_text"] = True
                total_captured += 1
                modified_files.add(target)
                print("  ✓ Saved. Quitting capture...")
            else:
                seg["has_full_text"] = True
                seg["full_text"] = ""
                total_skipped += 1
                modified_files.add(target)
                print("  Nothing to save. Quitting capture...")
            break

        if action == "continue" and full_text:
            seg["full_text"] = full_text
            seg["has_full_text"] = True
            total_captured += 1
            modified_files.add(target)
            print("  ✓ Saved. Moving to next article...")
        else:
            seg["has_full_text"] = True
            seg["full_text"] = ""
            total_skipped += 1
            modified_files.add(target)
            if url:
                skip_counts[url] = skip_counts.get(url, 0) + 1
                _save_skip_counts(skip_counts)
                if skip_counts[url] >= AUTO_SKIP_THRESHOLD:
                    print(f"  [NOTE] This link has been skipped {skip_counts[url]} times and will be auto-skipped in the future.")
                else:
                    print(f"  Skipped ({skip_counts[url]}/{AUTO_SKIP_THRESHOLD}). Moving to next article...")
            else:
                print("  Skipped. Moving to next article...")

    # Persist all modified files
    saved = 0
    for path in modified_files:
        try:
            data = email_cache[path]
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            saved += 1
        except Exception as e:
            print(f"  [ERROR] Could not save {path.name}: {e}")

    if saved:
        print(f"\n✓ Saved changes to {saved} email file(s).")
    else:
        print("\n(no changes made)")

    print(f"\nSession total: {total_captured} captured, {total_skipped} skipped.")
    print("Returning to main menu.")


# ---------------------------------------------------------------------------
# Review Captured Articles — show pasted articles with questions
# ---------------------------------------------------------------------------

def _dashboard_for_review(article_headline: str = "", current: int = 0, total: int = 0) -> "StatusWindow | None":
    """Open a status window for the article review workflow."""
    if not _DASHBOARD_OK:
        return None
    try:
        win = StatusWindow("Review Captured Articles")
        win.set_field("Source", "downloaded_emails/ JSON files")
        win.set_field("Destination", "Question Workshop → Scoring Engine")
        win.set_status("Total articles", str(total))
        win.set_status("Current", f"{current}/{total}")
        win.set_status("Article", article_headline[:40] if article_headline else "—")
        win.log("Review HUD ready. Use the console to browse articles.")
        return win
    except Exception as e:
        print(f"[Dashboard warning] {e}")
        return None


def _load_stock_universe() -> list:
    """Load NYSE stock universe as news_analyzer Stock objects."""
    try:
        from news_analyzer import Stock
        from company_loader import load_companies
        import config

        companies = load_companies(config.COMPANIES_PATH)
        return [
            Stock(
                ticker=c.ticker,
                sector="unknown",
                market_cap_tier="mid",
                beta=1.0,
                business_description=c.name,
            )
            for c in companies
        ]
    except Exception as e:
        print(f"[WARN] Could not load stock universe: {e}")
        return []


def _print_llm_prompt_block(headline: str, text: str) -> None:
    """Print the legacy copy-paste LLM prompt block."""
    print(f"\n{'─'*60}")
    print("  📋 COPY & PASTE THE BLOCK BELOW INTO YOUR LLM")
    print(f"{'─'*60}")
    print()
    print("-" * 50)
    print("PROMPT FOR LLM:")
    print("-" * 50)
    print()
    print(f"Article headline: {headline}")
    print(f"Article text:")
    print(text[:1200] + ("..." if len(text) > 1200 else ""))
    print()
    print(
        'Instructions: Based on the article above, identify any public companies '
        'traded on the NYSE that are mentioned or materially affected. '
        'For each company, create one or more yes/no scoring questions '
        'that begin with the word "Is" (e.g., "Is [TICKER] positioned to ...?"). '
        'Each question should help determine whether the stock is bullish, bearish, or neutral '
        'in light of this news. Return ONLY the list of questions, one per line.'
    )
    print("-" * 50)
    print()


def run_review_captured():
    """
    Browse all segments that have full_text pasted.
    For each article, show the full text, generate universal yes/no scoring
    questions via LLM, then let the user approve, edit, or skip suggestions.
    """
    import json
    import traceback
    from datetime import datetime
    from models import Question
    from llm_client import generate_universal_questions

    debug_path = Path("review_debug.log")

    def _debug(msg: str):
        line = f"[{datetime.now().isoformat()}] {msg}"
        print(f"  [DEBUG] {msg}")
        try:
            with debug_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception as e:
            print(f"  [DEBUG-WRITE-FAIL] {e}")

    _debug("run_review_captured() started")

    try:
        json_dir = Path("downloaded_emails")
        if not json_dir.exists():
            print("No downloaded_emails/ folder found.")
            _debug("downloaded_emails/ folder not found; returning")
            return

        # Collect all captured segments
        captured = []
        for f in json_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                for seg in data.get("segments", []):
                    if seg.get("has_full_text"):
                        captured.append({
                            "headline": seg.get("headline", "Untitled"),
                            "snippet": seg.get("snippet", ""),
                            "full_text": seg.get("full_text", ""),
                            "link": seg.get("link", ""),
                            "source": data.get("sender", "Unknown"),
                            "date": data.get("date", ""),
                            "email_subject": data.get("subject", ""),
                        })
            except Exception:
                continue

        if not captured:
            print("No captured articles found.")
            print("Use [3] Capture Articles from Emails first.")
            _debug("No captured articles found; returning")
            return

        total = len(captured)
        _debug(f"Collected {total} captured article(s)")
        dash = _dashboard_for_review("", 0, total)

        print(f"\n{'='*60}")
        print(f"  Generate Questions from Captured Articles ({total} total)")
        print(f"{'='*60}")
        if dash:
            dash.log(f"Loaded {total} captured articles.")

        for i, art in enumerate(captured, 1):
            headline = art["headline"]
            text = art["full_text"] or art["snippet"]
            _debug(f"Article {i}/{total}: headline={headline[:60]!r}")

            if dash:
                dash.set_status("Current", f"{i}/{total}")
                dash.set_status("Article", headline[:40])
                dash.log(f"[{i}/{total}] {headline}")

            print(f"\n{'='*60}")
            print(f"  ARTICLE {i}/{total}")
            print(f"{'='*60}")
            print(f"  Headline: {headline}")
            print(f"  Source:   {art['source']}")
            print(f"  Date:     {art['date']}")
            if art["link"]:
                print(f"  Link:     {art['link'][:80]}...")
            print()

            # Show FULL text, not a 25-line preview
            for line in text.splitlines():
                print(f"  {line}")

            # Generate universal questions via LLM
            print("\n  Generating universal questions...")
            _debug(f"Article {i}/{total}: calling generate_universal_questions")
            try:
                suggestions = generate_universal_questions(headline, text, n=3, date=art.get("date"))
            except Exception as gen_exc:
                _debug(f"Article {i}/{total}: generate_universal_questions raised {type(gen_exc).__name__}: {gen_exc}")
                traceback.print_exc()
                suggestions = []
            _debug(f"Article {i}/{total}: received {len(suggestions)} suggestion(s)")

            if suggestions:
                print("\n  Suggested universal questions:")
                for j, q in enumerate(suggestions, 1):
                    print(f"  {j:>2}. {q}")
            else:
                print("\n  (no suggestions generated)")

            # Interactive approval / improvement loop
            while True:
                print(
                    "\n  [a] approve/add suggested  |  "
                    "[e] edit / write custom  |  "
                    "[l] LLM copy-paste prompt  |  "
                    "[s] skip article  |  "
                    "[q] quit review"
                )
                choice = input("  Choice: ").strip().lower()
                _debug(f"Article {i}/{total}: user choice={choice!r}")

                if choice == "q":
                    print("\nExiting review.")
                    if dash:
                        dash.log("Review quit by user.")
                        dash.wait_for_close()
                    return
                elif choice == "s":
                    break
                elif choice == "l":
                    _print_llm_prompt_block(headline, text)
                elif choice == "a":
                    if not suggestions:
                        print("  No suggestions to approve.")
                        continue
                    sel = input("  Enter numbers to add (comma-separated, or 'all'): ").strip().lower()
                    _debug(f"Article {i}/{total}: approve selection={sel!r}")
                    if not sel:
                        continue
                    imported = _import_selected_suggestions(suggestions, sel)
                    _debug(f"Article {i}/{total}: imported={imported}")
                    if imported:
                        print(f"  ✓ Added {imported} question(s).")
                        if dash:
                            dash.log(f"Added {imported} question(s) from article {i}.")
                        _debug(f"Article {i}/{total}: breaking to next article")
                        break  # move to the next article
                    else:
                        print("  No new questions added.")
                elif choice == "e":
                    print("  Type your custom question. Press Enter twice to finish.")
                    lines = []
                    while True:
                        try:
                            line = input()
                            if line.strip() == "":
                                break
                            lines.append(line)
                        except (EOFError, KeyboardInterrupt):
                            _debug(f"Article {i}/{total}: custom input interrupted")
                            break
                    custom = " ".join(lines).strip()
                    _debug(f"Article {i}/{total}: custom question length={len(custom)}")
                    if not custom:
                        print("  Empty question — not saved.")
                        continue
                    if not custom.lower().startswith("is "):
                        print("  [Tip: scoring questions usually start with 'Is']")
                    existing = _load_existing_questions()
                    if custom.lower() in {q.text.lower() for q in existing}:
                        print("  Duplicate — not saved.")
                        continue
                    qid = _make_question_id(custom)
                    existing.append(Question(id=qid, text=custom, category="news_driven", active=True))
                    _save_questions_py(existing)
                    _append_question_to_txt(custom, qid)
                    print(f"  ✓ Saved custom question (id: {qid}).")
                    if dash:
                        dash.log(f"Added custom question from article {i}.")
                    _debug(f"Article {i}/{total}: custom saved, breaking to next article")
                    break  # move to the next article
                else:
                    print("  Invalid choice.")

        print(f"\n{'='*60}")
        print("  Review complete.")
        print(f"{'='*60}")
        _debug("Review complete")
        if dash:
            dash.log("Review complete. Close this window when done.")
            dash.wait_for_close()

    except Exception as top_exc:
        _debug(f"FATAL ERROR in run_review_captured: {type(top_exc).__name__}: {top_exc}")
        traceback.print_exc()
        print(f"\n[FATAL ERROR] {top_exc}")
        print(traceback.format_exc())
        input("\nPress Enter to exit...")
        raise


# ---------------------------------------------------------------------------
# Automatic Article-by-Article Stock Scoring
# ---------------------------------------------------------------------------

def _dashboard_for_auto_scoring(total_articles: int, total_companies: int) -> "StatusWindow | None":
    """Open a status window for the automatic article scoring workflow."""
    if not _DASHBOARD_OK:
        return None
    try:
        win = StatusWindow("Automatic Article Scoring")
        win.set_field("Source", "downloaded_emails/*.json + articles/*.txt")
        win.set_field("Destination", "results/auto_article_scores.csv")
        win.set_status("Total articles", str(total_articles))
        win.set_status("Total companies", str(total_companies))
        win.set_status("Current article", "—")
        win.set_status("Article progress", "—")
        win.set_status("Total scores", "0")
        win.log("Scoring HUD ready.")
        return win
    except Exception as e:
        print(f"[Dashboard warning] {e}")
        return None


def run_auto_article_scoring(no_wait: bool = False):
    """
    Dual-LLM article-by-article stock scoring.

    For each captured article and every NYSE company:
      - LLM endpoint 0 (e.g., .250) scores direction: 1 / 0 / -1
      - LLM endpoint 1 (e.g., .210) scores likelihood: 1 to 99
      - A naive Black-Scholes value is computed: direction * (likelihood / 50)

    Results are written as a CSV matrix:
      rows    = stocks
      columns = articles
      cells   = JSON {"direction": int, "likelihood": int, "revision": int, "bs": float, "x": float}
    """
    import json
    import csv
    import traceback
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from company_loader import load_companies
    from llm_client import dual_article_score
    import config

    debug_path = Path("results/dual_scoring_debug.log")
    debug_path.parent.mkdir(exist_ok=True)

    def _debug(msg: str):
        line = f"[{datetime.now().isoformat()}] {msg}"
        print(f"  [DEBUG] {msg}")
        try:
            with debug_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception as e:
            print(f"  [DEBUG-WRITE-FAIL] {e}")

    _debug("run_auto_article_scoring() started (dual-LLM mode)")

    try:
        json_dir = Path("downloaded_emails")
        articles_dir = Path("articles")

        captured = []
        if json_dir.exists():
            for f in json_dir.glob("*.json"):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    for seg in data.get("segments", []):
                        if seg.get("has_full_text") and seg.get("full_text"):
                            captured.append({
                                "headline": seg.get("headline", "Untitled"),
                                "snippet": seg.get("snippet", ""),
                                "full_text": seg.get("full_text", ""),
                                "link": seg.get("link", ""),
                                "source": data.get("sender", "Unknown"),
                                "date": data.get("date", ""),
                            })
                except Exception as e:
                    _debug(f"Skipping {f.name}: {type(e).__name__}: {e}")
                    continue

        txt_count = 0
        if articles_dir.exists():
            for f in sorted(articles_dir.glob("*.txt")):
                try:
                    text = f.read_text(encoding="utf-8").strip()
                    if not text:
                        continue
                    captured.append({
                        "headline": f.stem.replace("_", " ").replace("-", " "),
                        "snippet": "",
                        "full_text": text,
                        "link": "",
                        "source": "articles/txt",
                        "date": "",
                    })
                    txt_count += 1
                except Exception as e:
                    _debug(f"Skipping {f.name}: {type(e).__name__}: {e}")
                    continue

        _debug(f"Loaded {len(captured)} article(s): {len(captured) - txt_count} JSON + {txt_count} TXT")

        print(f"\n  Found {len(captured)} captured article(s):")
        print(f"    - {len(captured) - txt_count} from downloaded_emails/*.json")
        print(f"    - {txt_count} from articles/*.txt")

        if not captured:
            print("  No captured articles found.")
            _debug("No captured articles; returning early")
            return

        try:
            companies = load_companies(config.COMPANIES_PATH)
            _debug(f"Loaded {len(companies)} companies")
        except Exception as e:
            print(f"Could not load company list: {e}")
            _debug(f"Company load error: {e}")
            return

        if not companies:
            print("No companies loaded.")
            return

        dash = _dashboard_for_auto_scoring(len(captured), len(companies))
        _debug(f"Dashboard opened: {dash is not None}")

        results_dir = Path("results")
        results_dir.mkdir(exist_ok=True)
        matrix_path = results_dir / "dual_llm_scores.csv"

        print(f"\n{'='*60}")
        print(f"  Dual-LLM Article-by-Article Stock Scoring")
        print(f"  Articles: {len(captured)} | Companies: {len(companies)}")
        print(f"  Output: {matrix_path.name}")
        print('  Cell format: {"direction": 1, "likelihood": 75, "revision": 3, "bs": 1.5, "x": 0.5625}')
        print(f"{'='*60}")

        # Load existing matrix if present
        matrix: dict[str, dict] = {}
        article_columns: list[str] = []
        if matrix_path.exists():
            _debug(f"Loading existing matrix: {matrix_path.name}")
            with matrix_path.open("r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                article_columns = [c for c in reader.fieldnames if c not in ("ticker", "company_name")]
                for row in reader:
                    ticker = row["ticker"]
                    matrix[ticker] = {"company_name": row.get("company_name", ""), "scores": {}}
                    for col in article_columns:
                        matrix[ticker]["scores"][col] = row.get(col, "")

        for i, art in enumerate(captured, 1):
            headline = art["headline"]
            col_name = f"Article {i}: {headline[:60]}"
            if col_name in article_columns:
                _debug(f"Skipping already-scored article {i}: {headline[:60]!r}")
                print(f"\n  Article {i}/{len(captured)} already scored; skipping.")
                continue

            article_columns.append(col_name)
            text = art["full_text"] or art["snippet"]
            _debug(f"Article {i}/{len(captured)}: {headline[:60]!r}, text_len={len(text)}")

            if dash:
                dash.set_status("Current article", f"{i}/{len(captured)}: {headline[:50]}")
                dash.set_status("Article progress", f"0/{len(companies)}")
                dash.set_status("Total dual-scores", str(len(matrix) * len(article_columns)))
                dash.log(f"[{i}/{len(captured)}] {headline}")

            print(f"\n{'='*60}")
            print(f"  ARTICLE {i}/{len(captured)}")
            print(f"{'='*60}")
            print(f"  Headline: {headline}")
            print(f"  Source:   {art['source']}")
            print(f"  Date:     {art['date']}")
            print(f"  Column:   {col_name}")
            print()

            completed = 0
            failed = 0
            print(f"  Scoring {len(companies)} companies with dual LLM calls...")

            with ThreadPoolExecutor(max_workers=6) as executor:
                futures = {
                    executor.submit(dual_article_score, headline, text, c.ticker, c.name): c
                    for c in companies
                }

                for future in as_completed(futures):
                    company = futures[future]
                    try:
                        result = future.result()
                        completed += 1
                    except Exception as e:
                        error_msg = f"Article {i} company {company.ticker}: {type(e).__name__}: {e}"
                        _debug(error_msg)
                        print(f"    [{company.ticker:<6}] ERROR: {e}")
                        if dash:
                            dash.log(f"  [ERROR] {company.ticker}: {e}")
                        failed += 1
                        result = {"direction": 0, "likelihood": 50, "revision": 0, "bs": 0.0, "x": 0.0}

                    if company.ticker not in matrix:
                        matrix[company.ticker] = {"company_name": company.name, "scores": {}}
                    matrix[company.ticker]["scores"][col_name] = json.dumps(result)

                    if completed % 25 == 0:
                        print(f"    ...{completed}/{len(companies)} scored")
                        if dash:
                            dash.set_status("Article progress", f"{completed}/{len(companies)}")
                            dash.set_status("Current stock", company.ticker)

            _debug(f"Article {i}/{len(captured)}: {completed} scored, {failed} failed")

            # Rewrite entire matrix CSV with the new column
            fieldnames = ["ticker", "company_name"] + article_columns
            with matrix_path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                for ticker in sorted(matrix.keys()):
                    row = {
                        "ticker": ticker,
                        "company_name": matrix[ticker]["company_name"],
                    }
                    for col in article_columns:
                        row[col] = matrix[ticker]["scores"].get(col, "")
                    writer.writerow(row)

            if dash:
                dash.set_status("Article progress", f"{completed}/{len(companies)}")
                dash.set_status("Total dual-scores", str(len(matrix) * len(article_columns)))
                dash.log(f"  ✓ Article {i} complete: {completed} scored, {failed} failed")

            print(f"\n  ✓ Article {i}/{len(captured)} complete: {completed} scored, {failed} failed.")
            print(f"  ✓ Matrix saved: {matrix_path.name}")

        _debug("All articles complete")
        print(f"\n{'='*60}")
        print("  Dual-LLM scoring complete.")
        print(f"  Matrix CSV: {matrix_path.name}")
        print(f"  Stocks: {len(matrix)} | Articles: {len(article_columns)}")
        print(f"{'='*60}")

        if dash:
            dash.log("Scoring complete. Close this window when done.")
            if not no_wait:
                print("\n(Dashboard window is still open — close it when ready)")
                dash.wait_for_close()

    except Exception as top_exc:
        _debug(f"FATAL ERROR in run_auto_article_scoring: {type(top_exc).__name__}: {top_exc}")
        traceback.print_exc()
        print(f"\n[FATAL ERROR] {top_exc}")
        print(traceback.format_exc())
        input("\nPress Enter to exit...")
        raise
def _append_auto_article_results(path: Path, rows: list, fieldnames: list) -> None:
    """Append new article scores to the detail CSV."""
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writerows(rows)


def _update_auto_article_aggregate(detail_path: Path, aggregate_path: Path, fieldnames: list) -> None:
    """Recompute per-ticker totals from the detail CSV and write the aggregate CSV."""
    from collections import defaultdict

    totals: dict[str, dict] = defaultdict(lambda: {
        "company_name": "",
        "total_score": 0,
        "articles_scored": 0,
        "up_count": 0,
        "neutral_count": 0,
        "down_count": 0,
    })

    if detail_path.exists():
        with detail_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                ticker = row["ticker"]
                try:
                    score = int(row["score"])
                except ValueError:
                    continue
                totals[ticker]["company_name"] = row.get("company_name", "")
                totals[ticker]["total_score"] += score
                totals[ticker]["articles_scored"] += 1
                if score == 1:
                    totals[ticker]["up_count"] += 1
                elif score == -1:
                    totals[ticker]["down_count"] += 1
                else:
                    totals[ticker]["neutral_count"] += 1

    rows = []
    for ticker, data in totals.items():
        rows.append({
            "ticker": ticker,
            "company_name": data["company_name"],
            "total_score": data["total_score"],
            "articles_scored": data["articles_scored"],
            "up_count": data["up_count"],
            "neutral_count": data["neutral_count"],
            "down_count": data["down_count"],
        })

    rows.sort(key=lambda r: r["total_score"], reverse=True)

    with aggregate_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _print_top_auto_article_tickers(aggregate_path: Path, n: int = 10) -> None:
    """Print the top N tickers from the aggregate CSV."""
    if not aggregate_path.exists():
        return
    with aggregate_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for i, row in enumerate(reader, 1):
            if i > n:
                break
            print(f"  {i:2d}. {row['ticker']:<6}  score={row['total_score']:>4s}  "
                  f"up={row['up_count']:<4s} neutral={row['neutral_count']:<4s} down={row['down_count']:<4s}  "
                  f"{row['company_name'][:40]}")


# ---------------------------------------------------------------------------
# Dual-LLM ranking calculation
# ---------------------------------------------------------------------------

def run_dual_llm_rankings():
    """
    Read the dual-LLM JSON matrix CSV and produce ranked totals.
    For each stock, sums the 'bs' values across all articles and writes
    results/dual_llm_rankings.csv sorted by total_bs descending.
    """
    import json
    import csv
    from collections import defaultdict

    matrix_path = Path("results/dual_llm_scores.csv")
    rankings_path = Path("results/dual_llm_rankings.csv")

    if not matrix_path.exists():
        print("\nNo dual-LLM score matrix found.")
        print("Run [4] Dual-LLM Article Scoring first.")
        return

    totals: dict[str, dict] = defaultdict(lambda: {
        "company_name": "",
        "total_bs": 0.0,
        "total_x": 0.0,
        "articles_scored": 0,
        "avg_direction": 0.0,
        "avg_likelihood": 0.0,
        "avg_revision": 0.0,
    })

    print("\nCalculating dual-LLM rankings from JSON matrix...")

    with matrix_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        article_cols = [c for c in reader.fieldnames if c not in ("ticker", "company_name")]

        for row in reader:
            ticker = row["ticker"]
            totals[ticker]["company_name"] = row.get("company_name", "")

            direction_sum = 0
            likelihood_sum = 0
            revision_sum = 0
            valid_cells = 0

            for col in article_cols:
                cell = row.get(col, "").strip()
                if not cell:
                    continue
                try:
                    data = json.loads(cell)
                    totals[ticker]["total_bs"] += float(data.get("bs", 0))
                    totals[ticker]["total_x"] += float(data.get("x", 0))
                    direction_sum += int(data.get("direction", 0))
                    likelihood_sum += int(data.get("likelihood", 50))
                    revision_sum += int(data.get("revision", 0))
                    valid_cells += 1
                except (json.JSONDecodeError, ValueError):
                    continue

            totals[ticker]["articles_scored"] = valid_cells
            if valid_cells > 0:
                totals[ticker]["avg_direction"] = round(direction_sum / valid_cells, 4)
                totals[ticker]["avg_likelihood"] = round(likelihood_sum / valid_cells, 4)
                totals[ticker]["avg_revision"] = round(revision_sum / valid_cells, 4)

    rows = []
    for ticker, data in totals.items():
        rows.append({
            "ticker": ticker,
            "company_name": data["company_name"],
            "total_bs": round(data["total_bs"], 4),
            "total_x": round(data["total_x"], 4),
            "articles_scored": data["articles_scored"],
            "avg_direction": data["avg_direction"],
            "avg_likelihood": data["avg_likelihood"],
            "avg_revision": data["avg_revision"],
        })

    rows.sort(key=lambda r: r["total_bs"], reverse=True)

    fieldnames = ["ticker", "company_name", "total_bs", "total_x", "articles_scored", "avg_direction", "avg_likelihood", "avg_revision"]
    with rankings_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n✓ Rankings saved: {rankings_path.name}")
    print(f"  Stocks ranked: {len(rows)}")
    print(f"\n  Top 10 by total Black-Scholes score:")
    for i, row in enumerate(rows[:10], 1):
        print(f"  {i:2d}. {row['ticker']:<6}  total_bs={row['total_bs']:>8.4f}  "
              f"avg_dir={row['avg_direction']:>6.2f}  avg_lik={row['avg_likelihood']:>6.2f}  "
              f"{row['company_name'][:40]}")


def _norm_cdf(x: float) -> float:
    """Cumulative distribution function for the standard normal distribution."""
    import math
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _fetch_realized_vols(tickers, cache_path: Path, period: str = "6mo",
                         max_age_hours: float = 20.0) -> dict:
    """
    Per-stock realized daily volatility (stdev of daily log returns) via yfinance.

    Results are cached in cache_path (JSON) and reused while fresh
    (default: < 20 hours old). Returns dict: original ticker -> daily sigma.
    Tickers that could not be fetched are simply absent (caller falls back).
    """
    import time

    # 1) Reuse a fresh cache if we have one
    try:
        if cache_path.exists():
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
            age_h = (time.time() - payload.get("fetched_at", 0)) / 3600.0
            if age_h < max_age_hours:
                vols = payload.get("vols", {})
                print(f"  [debug] realized-vol cache is fresh ({age_h:.1f}h old, {len(vols)} tickers)")
                return vols
            print(f"  [debug] realized-vol cache is stale ({age_h:.1f}h old); refetching")
    except Exception as e:
        print(f"  [debug] could not read realized-vol cache: {e}")

    # 2) Fetch from Yahoo
    try:
        import yfinance as yf
        import numpy as np
    except ImportError:
        print("  [debug] yfinance/numpy not installed in this Python;")
        print("          cannot fetch realized volatility (formula fallback will be used).")
        return {}

    print(f"  Downloading {period} of daily prices for {len(tickers)} tickers (realized vol)...")
    vols: dict[str, float] = {}
    # Yahoo conventions: class shares BRK.B -> BRK-B, preferreds C$N -> C-PN
    def _to_yahoo(t: str) -> str:
        t = t.replace(".", "-").replace("/", "-")
        if "$" in t:
            base, _, pref = t.partition("$")
            t = f"{base}-P{pref}"
        return t

    orig_of = {_to_yahoo(t): t for t in tickers}
    yahoo_tickers = list(orig_of.keys())
    chunk_size = 100

    for start in range(0, len(yahoo_tickers), chunk_size):
        chunk = yahoo_tickers[start:start + chunk_size]
        if start > 0:
            time.sleep(2)  # be polite; Yahoo rate-limits aggressive batches
        try:
            data = yf.download(chunk, period=period, interval="1d",
                               auto_adjust=True, progress=False, threads=True)
        except Exception as e:
            print(f"  [debug] vol download failed for chunk at {start}: {e}")
            continue
        if data is None or len(data) == 0:
            continue
        try:
            closes = data["Close"] if "Close" in data.columns.get_level_values(0) else data
        except Exception:
            closes = data
        try:
            log_rets = np.log(closes / closes.shift(1))
            sigmas = log_rets.std(skipna=True)
            counts = log_rets.count()
            if hasattr(sigmas, "items"):   # DataFrame -> one sigma per ticker column
                pairs = ((col, sigmas[col], counts[col]) for col in sigmas.index)
            else:                           # single ticker -> Series
                pairs = ((chunk[0], float(sigmas), int(counts)),)
            for yahoo_t, sigma, n in pairs:
                if n >= 20 and sigma and sigma > 0 and not np.isnan(sigma):
                    orig = orig_of.get(yahoo_t, yahoo_t)
                    vols[orig] = float(sigma)
        except Exception as e:
            print(f"  [debug] vol computation failed for chunk at {start}: {e}")
        print(f"    ...realized vol: {min(start + chunk_size, len(yahoo_tickers))}/{len(yahoo_tickers)} tickers processed, {len(vols)} vols so far")

    # 3) Save cache
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps({
            "fetched_at": time.time(), "period": period, "vols": vols,
        }), encoding="utf-8")
        print(f"  [debug] realized-vol cache saved: {cache_path.name} ({len(vols)} tickers)")
    except Exception as e:
        print(f"  [debug] could not save realized-vol cache: {e}")

    return vols


def _exact_final_pmf(directions: list, probabilities: list) -> dict:
    """
    Exact probability mass function of the final position of the
    article-influence random walk.

    Model:
        ΔX_t = d_t * A_t,  X_t = X_{t-1} + ΔX_t
        d_t in {-1, 0, +1}  (article direction)
        A_t ~ Bernoulli(p_t) with p_t = likelihood / 100

    Interpretation: p_t is the probability that article t actually exerts its
    predicted directional influence. E.g. direction=-1, likelihood=34 means a
    34% chance of one bearish influence unit and a 66% chance of NOTHING —
    not a 66% chance of being bullish.

    With ~28 articles the state space is small, so the PMF is computed exactly
    by convolution (no Monte Carlo needed).
    """
    # state -> probability
    pmf = {0: 1.0}

    for direction, p in zip(directions, probabilities):
        if direction == 0:
            continue

        next_pmf = {}
        for state, mass in pmf.items():
            # Article has no influence
            next_pmf[state] = next_pmf.get(state, 0.0) + mass * (1 - p)
            # Article has predicted influence
            moved = state + direction
            next_pmf[moved] = next_pmf.get(moved, 0.0) + mass * p

        pmf = next_pmf

    return pmf


def run_gainer_probability_analysis(top_n: int = 10) -> None:
    """
    Read the dual-LLM score matrix and compute, for each stock, the exact
    probability distribution of its article-influence random walk.

    Per article the cell provides a (direction, likelihood) pair; per stock the
    analysis produces an (x, y, z) vector:
        x = P(net bullish influence)   = P(X_T > 0)
        y = P(flat)                    = P(X_T = 0)
        z = P(net bearish influence)   = P(X_T < 0)

    Primary ranking variable: directional_edge = x - z.
    Also reports expected_net = sum(direction * likelihood / 100).

    NOTE: this is the probability that the net realized directional influence
    from the articles is bullish under this model — NOT the probability that
    the stock price rises. Magnitude of price effects is not modeled (yet).
    """
    import traceback

    # --- DEBUG: anchor paths to the D: data root so the tool works no
    # --- matter which directory (or which copy, C: or D:) it is launched from.
    base_dir = DATA_ROOT
    matrix_path = base_dir / "results" / "dual_llm_scores.csv"
    output_path = base_dir / "results" / "gainer_probability_rankings.csv"
    paths_path = base_dir / "results" / "gainer_random_walk_paths.csv"
    debug_log = base_dir / "results" / "gainer_probability_debug.log"

    print(f"  [debug] cwd:        {Path.cwd()}")
    print(f"  [debug] script dir: {base_dir}")
    print(f"  [debug] score CSV:  {matrix_path}")

    try:
        _run_gainer_probability_impl(
            matrix_path, output_path, paths_path, top_n=top_n,
        )
    except Exception:
        tb = traceback.format_exc()
        print("\nERROR in Gainer Probability Analysis:")
        print(tb)
        try:
            debug_log.parent.mkdir(parents=True, exist_ok=True)
            with debug_log.open("a", encoding="utf-8") as fh:
                fh.write(tb + "\n")
            print(f"  [debug] traceback appended to {debug_log}")
        except Exception as log_err:
            print(f"  [debug] could not write debug log: {log_err}")


def _run_gainer_probability_impl(
    matrix_path: Path,
    output_path: Path,
    paths_path: Path,
    top_n: int = 10,
) -> None:
    """Implementation of the gainer probability analysis (see wrapper above)."""
    import csv
    import json

    if not matrix_path.exists():
        print("\nNo dual-LLM score matrix found.")
        print(f"  [debug] looked for: {matrix_path}")
        print("Run the full pipeline or [4] Dual-LLM Article Scoring first.")
        return

    print("\n" + "=" * 60)
    print(f"  Gainer Probability Analysis (exact random-walk PMF)")
    print("=" * 60)

    # Collect (direction, likelihood) pairs for every stock × article cell.
    stock_data = []
    with matrix_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        article_cols = [c for c in reader.fieldnames if c not in ("ticker", "company_name")]

        for row in reader:
            ticker = row["ticker"]
            company_name = row.get("company_name", "")

            directions = []
            probabilities = []
            for col in article_cols:
                cell = row.get(col, "").strip()
                if not cell:
                    continue
                try:
                    data = json.loads(cell)
                    d = int(data.get("direction", 0))
                    p = float(data.get("likelihood", 50)) / 100.0
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue
                d = 1 if d > 0 else (-1 if d < 0 else 0)
                p = max(0.0, min(1.0, p))
                directions.append(d)
                probabilities.append(p)

            if not directions:
                continue

            stock_data.append({
                "ticker": ticker,
                "company_name": company_name,
                "directions": directions,
                "probabilities": probabilities,
            })

    if not stock_data:
        print("  No scored stocks found.")
        return

    print(f"  Stocks analyzed: {len(stock_data)}")
    print(f"  Article columns: {len(article_cols)}")
    print("  Computing exact PMF per stock (no Monte Carlo)...")

    results = []
    path_rows = []

    for s in stock_data:
        directions = s["directions"]
        probabilities = s["probabilities"]

        pmf = _exact_final_pmf(directions, probabilities)

        p_up = sum(p for state, p in pmf.items() if state > 0)
        p_flat = pmf.get(0, 0.0)
        p_down = sum(p for state, p in pmf.items() if state < 0)
        directional_edge = p_up - p_down
        expected_net = sum(d * p for d, p in zip(directions, probabilities))

        results.append({
            "ticker": s["ticker"],
            "company_name": s["company_name"],
            "p_up": round(p_up, 6),
            "p_flat": round(p_flat, 6),
            "p_down": round(p_down, 6),
            "directional_edge": round(directional_edge, 6),
            "expected_net": round(expected_net, 6),
            "articles_scored": len(directions),
        })

        # Expected path: cumulative sum of per-article d*p vectors
        cum = 0.0
        for step, (d, p) in enumerate(zip(directions, probabilities), 1):
            cum += d * p
            path_rows.append({
                "ticker": s["ticker"],
                "step": step,
                "article": article_cols[step - 1],
                "expected_position": round(cum, 6),
            })

    # Rank by directional edge (primary ranking variable)
    results.sort(key=lambda r: r["directional_edge"], reverse=True)

    # Save rankings CSV
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "rank", "ticker", "company_name",
        "p_up", "p_flat", "p_down",
        "directional_edge", "expected_net", "articles_scored",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for i, r in enumerate(results, 1):
            row = dict(r)
            row["rank"] = i
            writer.writerow(row)

    print(f"\n✓ Full rankings saved: {output_path.name}")

    # Save expected-path observations CSV
    with paths_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["ticker", "step", "article", "expected_position"]
        )
        writer.writeheader()
        writer.writerows(path_rows)

    print(f"✓ Expected paths saved: {paths_path.name} ({len(path_rows)} rows)")

    # Show top N
    print(f"\n  Top {top_n} stocks by directional edge:")
    print("-" * 95)
    print(f"  {'#':>2}  {'Ticker':<6}  {'P(up)':>8}  {'P(flat)':>8}  {'P(down)':>8}  {'Edge':>8}  {'E[net]':>7}  {'Name'}")
    print("-" * 95)
    for i, r in enumerate(results[:top_n], 1):
        print(
            f"  {i:>2}  {r['ticker']:<6}  {r['p_up']:>8.2%}  {r['p_flat']:>8.2%}  "
            f"{r['p_down']:>8.2%}  {r['directional_edge']:>+8.2%}  "
            f"{r['expected_net']:>+7.2f}  {r['company_name'][:38]}"
        )


# ---------------------------------------------------------------------------
# News Analyzer runner
# ---------------------------------------------------------------------------

def run_news_analyzer():
    """Launch the news analyzer CLI."""
    try:
        from news_analyzer import run_cli
        run_cli()
    except ImportError as e:
        print(f"Import error: {e}")
    except Exception as e:
        print(f"Error running news analyzer: {e}")


def run_timeseries_long_hold_analyzer():
    """Launch the TimeSeries Black-Scholes long-hold analyzer."""
    import traceback

    ts_project = Path("C:/Users/Kevin/Documents/Coding/TimeSeries-Forecasting-on-Stock-Market-Data")
    sync_script = ts_project / "scripts" / "sync_lmagent_results.py"
    analyzer_script = ts_project / "scripts" / "black_scholes_long_hold.py"

    # --- DEBUG: report exactly what exists and what doesn't
    print(f"  [debug] project folder:  {ts_project}  exists={ts_project.exists()}")
    print(f"  [debug] sync script:     {sync_script}  exists={sync_script.exists()}")
    print(f"  [debug] analyzer script: {analyzer_script}  exists={analyzer_script.exists()}")

    if not analyzer_script.exists():
        print(f"ERROR: TimeSeries analyzer not found at {analyzer_script}")
        coding_dir = ts_project.parent
        if coding_dir.exists():
            print(f"  [debug] folders in {coding_dir}:")
            for p in sorted(coding_dir.iterdir()):
                if p.is_dir():
                    print(f"    - {p.name}")
        else:
            print(f"  [debug] parent folder {coding_dir} does not exist either.")
        return

    print("\n" + "=" * 60)
    print("  TimeSeries Long-Hold Analyzer")
    print("  Target: sell when stock rises 3%")
    print("=" * 60)

    # Sync latest LMAgent results into TimeSeries first
    print("\n  Syncing latest LMAgent results ...")
    try:
        sync_result = subprocess.run(
            [sys.executable, str(sync_script)],
            cwd=ts_project,
            capture_output=False,
        )
        if sync_result.returncode != 0:
            print("  Sync returned an error. Continuing with previously synced files if any.")
    except Exception as e:
        print(f"  ERROR running sync: {e}")
        print(traceback.format_exc())
        return

    # Launch analyzer
    print("\n  Launching analyzer ...")
    try:
        subprocess.run(
            [sys.executable, str(analyzer_script)],
            cwd=ts_project,
            capture_output=False,
        )
    except KeyboardInterrupt:
        print("\n[Interrupted]")
    except Exception as e:
        print(f"ERROR running TimeSeries analyzer: {e}")
        print(traceback.format_exc())


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main():
    while True:
        show_menu()
        try:
            choice = input("\nSelect option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if choice == "0":
            print("\nGoodbye!")
            break
        elif choice == "1":
            run_full_pipeline()
        elif choice == "2":
            run_script("gmail_downloader.py")
        elif choice == "3":
            run_capture_articles()
        elif choice == "4":
            run_auto_article_scoring()
        elif choice == "5":
            run_question_workshop()
        elif choice == "6":
            run_scoring_engine()
        elif choice == "7":
            run_script("check_ollama.py")
        elif choice == "8":
            run_dual_llm_rankings()
        elif choice == "9":
            run_gainer_probability_analysis()
        elif choice == "10":
            run_timeseries_long_hold_analyzer()
        else:
            print("\nInvalid choice.")


if __name__ == "__main__":
    main()
