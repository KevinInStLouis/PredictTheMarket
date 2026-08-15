"""
Configuration for the stock scoring system.
"""
from __future__ import annotations
from pathlib import Path

# Paths
COMPANIES_PATH = Path(r"C:\Users\Kevin\Documents\Coding\LMAgent\listOfNYSE")
QUESTIONS_PATH = Path(r"C:\Users\Kevin\Documents\Coding\LMAgent\questions")
RESULTS_DIR = Path(r"C:\Users\Kevin\Documents\Coding\LMAgent\results")
PROGRESS_JSON = RESULTS_DIR / "nyse_scores.progress.json"
SCORES_CSV = RESULTS_DIR / "nyse_scores.csv"
REASONING_CSV = RESULTS_DIR / "nyse_reasoning.csv"
RANKED_CSV = RESULTS_DIR / "nyse_ranked.csv"
DB_PATH = RESULTS_DIR / "nyse_scores.sqlite3"

# ---------------------------------------------------------------------------
# LLM Settings
# ---------------------------------------------------------------------------

# Primary endpoint (legacy single-server compatibility)
OLLAMA_URL = "http://192.168.1.250:11434/api/generate"
OLLAMA_MODEL = "llama3.2:3b"

# Toggle dual-LLM routing.
# When True: llm_router load-balances across all TEXT_ENDPOINTS.
# When False: only the primary text endpoint is used (faster setup,
#             preserves the .210 box for vision tasks).
DUAL_LLM_ENABLED = True

# Text-generation endpoints (scoring, article analysis, question gen).
# Programs that need "word" LLMs should import text_config.
TEXT_ENDPOINTS = [
    {"url": "http://192.168.1.250:11434", "model": "llama3.2:3b"},
    {"url": "http://192.168.1.210:11434", "model": "llama3.2:3b"},
]

# Vision endpoint (image/screenshot analysis).
# Programs that need "sight" should import vision_config.
VISION_ENDPOINT = {
    "url": "http://192.168.1.210:11434",
    "model": "llama3.2:3b",
}

# Backward-compatible alias used by llm_router.get_router().
# When DUAL_LLM_ENABLED is True this expands to include all text endpoints
# plus any secondary word endpoints you add later.
OLLAMA_ENDPOINTS = TEXT_ENDPOINTS.copy()
if DUAL_LLM_ENABLED:
    # Example: add a third text endpoint here when available
    pass

MAX_TOKENS = 512
TEMPERATURE = 0.0

# Batch settings
FLUSH_EVERY = 25  # Export CSV every N companies

# Auto-archive completed questions after a successful full scoring run
AUTO_ARCHIVE = True

# Scoring weights
VERDICT_UP = 1
VERDICT_DOWN = -1
VERDICT_UNCLEAR = 0
