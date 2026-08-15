"""
Scoring engine: main loop for evaluating stocks against macro questions.

Features:
- Non-interactive (no pauses)
- Graceful shutdown on Ctrl+C (saves progress)
- Resumes from where it left off
- Skips already-scored combinations

Debug logs are written to debugging/scoring_engine.log
"""
from __future__ import annotations
import json
import signal
import sys
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import List

import config
from company_loader import load_companies
from llm_client import ask_llm, verdict_to_delta
from models import Company, Progress, Question, ScoreResult
from storage import (
    export_all,
    init_db,
    is_already_scored,
    load_or_init_run,
    save_response,
    set_progress,
)


# =============================================================================
# DEBUGGING SETUP - Configure logging before anything else
# =============================================================================

def setup_debug_logging() -> logging.Logger:
    """
    Set up debug logging to a file in the debugging folder.
    
    Log file is named after this Python module (scoring_engine.log).
    Logs include timestamps, log level, and the message.
    
    Returns:
        Logger instance configured for this module
    """
    # Get the name of this script (without .py extension) for the log filename
    script_name = Path(__file__).stem  # e.g., "scoring_engine"
    
    # Create debugging folder if it doesn't exist
    debug_dir = Path("debugging")
    debug_dir.mkdir(parents=True, exist_ok=True)
    
    # Full path to the log file
    log_file = debug_dir / f"{script_name}.log"
    
    # Create logger instance for this module
    logger = logging.getLogger(script_name)
    logger.setLevel(logging.DEBUG)  # Capture all levels (DEBUG and up)
    
    # Prevent duplicate handlers if this function is called multiple times
    if not logger.handlers:
        # File handler - writes logs to file
        file_handler = logging.FileHandler(log_file, mode='a', encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        
        # Format: timestamp - logger name - level - message
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        
        # Log the start of a new session
        logger.info("=" * 60)
        logger.info("NEW SESSION STARTED")
        logger.info(f"Log file: {log_file.absolute()}")
    
    return logger


# Initialize the logger immediately when module loads
logger = setup_debug_logging()


# =============================================================================
# GRACEFUL EXIT HANDLER - For clean shutdown on Ctrl+C
# =============================================================================

class GracefulExit:
    """Signal handler for clean shutdown."""
    
    def __init__(self):
        self.should_exit = False
        logger.debug("Setting up signal handlers for SIGINT and SIGTERM")
        signal.signal(signal.SIGINT, self._handler)
        signal.signal(signal.SIGTERM, self._handler)
    
    def _handler(self, signum, frame):
        """Handle interrupt signal."""
        logger.warning(f"Received signal {signum}, initiating graceful exit")
        print("\n\n[Interrupt received, finishing current item and saving...]")
        self.should_exit = True
    
    def check(self) -> bool:
        """Check if exit has been requested."""
        return self.should_exit


# =============================================================================
# MAIN SCORING LOOP
# =============================================================================

def run_scoring_loop(
    companies_path: Path = config.COMPANIES_PATH,
    questions: List[Question] = None,
    db_path: Path = config.DB_PATH,
    scores_csv: Path = config.SCORES_CSV,
    reasoning_csv: Path = config.REASONING_CSV,
    progress_json: Path = config.PROGRESS_JSON,
    flush_every: int = config.FLUSH_EVERY,
    max_workers: int = 4,
) -> None:
    """
    Run the scoring loop over all companies and questions.
    Uses ThreadPoolExecutor to query the LLM concurrently so both
    Ollama endpoints stay busy.

    Args:
        companies_path: Path to companies CSV or directory
        questions: List of questions (defaults to empty list)
        db_path: Path to SQLite database
        scores_csv: Path for scores CSV output
        reasoning_csv: Path for reasoning CSV output
        progress_json: Path for progress JSON
        flush_every: Export CSVs every N companies
        max_workers: Number of parallel LLM requests (default 4)
    """
    logger.info("Starting scoring loop")

    if questions is None:
        questions = []
        logger.debug("No questions provided, using empty list")

    # Filter to active questions only
    questions = [q for q in questions if getattr(q, "active", True)]

    if not questions:
        logger.error("No active questions provided, cannot run scoring")
        print("Error: No active questions provided.")
        return

    # Initialize
    logger.debug("Initializing GracefulExit handler")
    exit_handler = GracefulExit()

    logger.info(f"Loading companies from: {companies_path}")
    companies = load_companies(companies_path)

    logger.info(f"Loading or initializing run, progress file: {progress_json}")
    run_id, is_resuming = load_or_init_run(progress_json)

    logger.info(f"Run ID: {run_id}")
    logger.info(f"Companies: {len(companies)}")
    logger.info(f"Questions: {len(questions)}")
    logger.info(f"Database: {db_path}")
    logger.info(f"Resuming: {is_resuming}")

    print(f"Run ID: {run_id}")
    print(f"Companies: {len(companies)}")
    print(f"Questions: {len(questions)}")
    print(f"Database: {db_path}")
    print(f"Resuming: {is_resuming}")
    print(f"Workers: {max_workers}")
    print(f"Press Ctrl+C at any time to save and exit\n")

    # Setup database
    logger.debug(f"Initializing database: {db_path}")
    con = init_db(db_path)
    logger.debug("Database initialized")

    # Determine starting point
    start_q_idx = 0
    start_c_idx = 0

    if is_resuming and progress_json.exists():
        logger.info("Attempting to resume from saved progress")
        try:
            data = json.loads(progress_json.read_text())
            saved_q = data.get("question_idx", 0)
            saved_c = data.get("company_idx", 0)
            logger.debug(f"Saved progress: question_idx={saved_q}, company_idx={saved_c}")

            if saved_q < len(questions):
                start_q_idx = saved_q
                # Parallel execution completes out of order, so a linear
                # company index is not a safe watermark. Scan from the
                # beginning of the saved question and let is_already_scored()
                # skip the ones that are actually done.
                start_c_idx = 0
        except Exception as e:
            logger.warning(f"Could not parse progress file: {e}")
            print(f"Warning: Could not parse progress file: {e}")

    total = len(questions) * len(companies)
    completed = start_q_idx * len(companies)

    logger.info(f"Total combinations to process: {total}")
    logger.info(f"Already completed (approx): {completed}")
    logger.info(f"Remaining: {total - completed}")

    try:
        # Outer loop: iterate through questions
        for q_idx in range(start_q_idx, len(questions)):
            if exit_handler.check():
                logger.info("Exit requested, breaking question loop")
                break

            question = questions[q_idx]
            logger.info(f"Starting question {q_idx+1}/{len(questions)}: {question.id}")

            c_start = start_c_idx if q_idx == start_q_idx else 0

            print(f"\n{'='*60}")
            print(f"Question {q_idx+1}/{len(questions)}: {question.id}")
            print(f"Category: {question.category}")
            print(f"{question.text[:80]}{'...' if len(question.text) > 80 else ''}")
            print(f"{'='*60}")

            # Build task list: only companies that actually need scoring
            tasks = []
            for c_idx in range(c_start, len(companies)):
                company = companies[c_idx]
                if is_already_scored(con, run_id, q_idx, company.ticker):
                    completed += 1
                    continue
                tasks.append((c_idx, company))

            print(f"Companies to score this question: {len(tasks)}")
            print(f"{'='*60}")

            processed_since_flush = 0

            if tasks:
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = {
                        executor.submit(ask_llm, question, company): (c_idx, company)
                        for c_idx, company in tasks
                    }

                    for future in as_completed(futures):
                        if exit_handler.check():
                            logger.info("Exit requested, stopping result processing")
                            break

                        c_idx, company = futures[future]
                        try:
                            verdict, reasoning = future.result()
                            delta = verdict_to_delta(verdict)
                            logger.debug(
                                f"LLM response for {company.ticker}: verdict={verdict}, delta={delta}"
                            )
                        except Exception as e:
                            logger.error(
                                f"LLM query failed for {company.ticker}: {e}", exc_info=True
                            )
                            print(f"[{company.ticker:<6}] ERROR")
                            continue

                        # Save to database (main thread — SQLite safe)
                        result = ScoreResult(
                            question_idx=q_idx,
                            ticker=company.ticker,
                            company_name=company.name,
                            verdict=verdict,
                            delta=delta,
                            reasoning=reasoning,
                            timestamp=datetime.now().isoformat(),
                        )
                        logger.debug(f"Saving response for {company.ticker}")
                        save_response(con, run_id, result)

                        # Update progress
                        logger.debug(f"Setting progress: q_idx={q_idx}, c_idx={c_idx+1}")
                        set_progress(con, run_id, q_idx, c_idx + 1)
                        completed += 1
                        processed_since_flush += 1

                        print(f"[{completed}/{total}] {company.ticker:<6} {verdict:<8} ({delta:+d})")

                        # Periodic export
                        if processed_since_flush >= flush_every:
                            logger.info(
                                f"Periodic export triggered after {processed_since_flush} companies"
                            )
                            export_all(
                                con,
                                run_id,
                                questions,
                                scores_csv,
                                reasoning_csv,
                                progress_json,
                                q_idx,
                                c_idx + 1,
                                len(questions),
                                len(companies),
                            )
                            processed_since_flush = 0

                if exit_handler.check():
                    break

            # End of question
            start_c_idx = 0

            # Export progress
            logger.info(f"Question {q_idx+1} complete, exporting progress")
            export_all(
                con,
                run_id,
                questions,
                scores_csv,
                reasoning_csv,
                progress_json,
                q_idx + 1,
                0,
                len(questions),
                len(companies),
            )

        # Final status
        if not exit_handler.check():
            logger.info("All questions completed successfully")
            print("\n" + "=" * 60)
            print("✓ All questions completed!")
            print("=" * 60)

            # Auto-archive completed questions
            if getattr(config, "AUTO_ARCHIVE", True):
                print("\nAuto-archiving completed questions...")
                try:
                    from question_archiver import archive_questions
                    archive_questions(questions)
                except Exception as e:
                    logger.error(f"Auto-archive failed: {e}", exc_info=True)
                    print(f"[WARN] Auto-archive failed: {e}")
            else:
                print("\nAuto-archive is disabled (set AUTO_ARCHIVE = True in config.py to enable).")
        else:
            logger.info("Exiting due to interrupt, progress saved")

    except Exception as e:
        logger.error(f"Error in scoring loop: {e}", exc_info=True)
        raise
    finally:
        # Always save on exit
        current_q = q_idx if "q_idx" in locals() else start_q_idx
        current_c = c_idx + 1 if "c_idx" in locals() else start_c_idx

        logger.info(f"Saving final progress: q_idx={current_q}, c_idx={current_c}")
        print("\nSaving final progress...")
        export_all(
            con,
            run_id,
            questions,
            scores_csv,
            reasoning_csv,
            progress_json,
            current_q,
            current_c,
            len(questions),
            len(companies),
        )
        con.close()
        logger.info(f"Database closed. Results in: {scores_csv.parent}")
        print(f"Done. Results in: {scores_csv.parent}")
        print(f"  - Scores: {scores_csv.name}")
        print(f"  - Reasoning: {reasoning_csv.name}")


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    # Test mode - uses hardcoded questions
    logger.info("Running in test mode (__main__)")
    
    try:
        from questions import QUESTIONS
        logger.info(f"Loaded {len(QUESTIONS)} questions from questions module")
        run_scoring_loop(questions=QUESTIONS)
    except ImportError as e:
        logger.error(f"Failed to import QUESTIONS: {e}")
        print("Error: Could not import QUESTIONS. Make sure questions.py exists.")
    except Exception as e:
        logger.error(f"Error in test mode: {e}", exc_info=True)
        raise
    finally:
        logger.info("Test mode finished")
        logger.info("=" * 60)
