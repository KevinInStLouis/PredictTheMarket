# LMAgent Project Notes

> Auto-generated comprehensive notes covering architecture, decisions, known issues, and future plans.

---

## 1. Project Overview

**LMAgent** is an automated stock-scoring pipeline that reads financial news text, extracts facts into a structured knowledge graph, scores every NYSE ticker against every extracted fact using an LLM, and produces a dense scoring matrix for downstream analysis and backtesting.

**Weekly workflow:**
1. Dump raw news text into `articles/`
2. Run `fact_scorer.py` → extracts facts → SQLite `facts.db`
3. Dense score all 2,803 NYSE tickers against every fact via Ollama
4. Build dated matrix CSV + companion JSON fact map
5. Pull closing prices (rarely, at summation time)
6. Next week, use `accuracy_tracker.py` to compare predictions vs. realized price movements

---

## 2. Architecture

### 2.1 Core Files

| File | Purpose |
|------|---------|
| `fact_scorer.py` | **Main pipeline.** Two-phase extraction + dense scoring + matrix builder + interactive CLI. |
| `llm_model.py` | Low-level Ollama client (`/api/generate`). `chat_completions()`, `ask_json()`. |
| `llm_client.py` | Financial Q&A wrapper around `_post()`. Builds analyst prompts, extracts verdict/reasoning. |
| `config.py` | Central config: paths, Ollama URL/model (`qwen2.5-coder:3b`), batch sizes. |
| `company_loader.py` | Loads NYSE tickers from `listOfNYSE/nyse-listed.csv`. |
| `accuracy_tracker.py` | Backtesting: directional accuracy, top/bottom decile returns, spread. Compares week A vs. week B matrix CSVs. |
| `modules/article_processor.py` | Article segmentation, health check (probes Ollama `/api/tags`). |
| `check_lmstudio.py` | Renamed to Ollama diagnostic script. |

### 2.2 Ollama Server

- **URL:** `http://192.168.1.250:11434`
- **Available models:** `qwen2.5-coder:3b`, `llama3.2:3b`, `qwen-coder-16k:latest`
- **Configured model:** `qwen2.5-coder:3b`
- **Timeout:** 120s default

### 2.3 Data Flow

```
articles/5-7-2026.txt
    │
    ▼
[Phase 1] extract_facts_from_chunk()
    │    └── Ollama call per chunk → flat JSON facts
    ▼
facts.db  (SQLite)
    ├── facts table
    ├── entities table
    ├── fact_entities join
    ├── relationships table
    ├── implications table
    └── fact_scores table
    │
    ▼
[Phase 2] score_dense_matrix()
    │    └── One Ollama call per (fact, ticker) pair
    │    └── ThreadPoolExecutor (4 workers default)
    ▼
scores/2026-05-07_matrix.csv      (dense 2803×N pivot)
scores/2026-05-07_facts.json      (fact metadata map)
```

---

## 3. Phase 1: Fact Extraction

### 3.1 Schema Evolution (Critical Decision)

**Original design (v4/dense):** Asked the LLM to produce rich nested JSON:
- `entities` as objects with IDs, types, statuses
- `relationships` arrays with `from`/`to`/`type`
- `implications` arrays with `type`/`description`/`confidence`

**Problem:** 3B models (`qwen2.5-coder:3b`, `llama3.2:3b`) cannot reliably produce nested JSON.
- `qwen2.5-coder:3b`: Valid JSON array but `relationships: []`, entity types wrong
- `llama3.2:3b`: Entities as strings, backwards relationships, conversational fluff after JSON
- `kimi-k2.5:cloud`: **403 Forbidden** — unavailable

**Resolution:** Flat extraction schema.

### 3.2 Current Flat Schema (Working)

The LLM is asked to return:

```json
[
  {
    "description": "one-sentence summary",
    "entities": ["Person", "Company", "Organization"],
    "themes": ["macro force 1", "macro force 2"],
    "affected_tickers": ["TICKER"],
    "sentiment": "bullish|bearish|neutral",
    "macro": true|false
  }
]
```

Python then **derives** the rich structures:
- `entities` + `themes` → `Entity` objects with `_guess_entity_type()` heuristic
- Co-mentioned entities → inferred `Relationship` rows (`related_to`)
- Sentiment + affected tickers → `Implication` rows (`revenue_forecast`)

### 3.3 Entity Type Heuristics

```python
def _guess_entity_type(name: str) -> str:
    # Direct ticker match → "company"
    # Company name substring match → "company"
    # Title-based (CEO, CFO, President, etc.) → "person"
    # Location words (US, China, Brazil, etc.) → "location"
    # Default → "theme"
```

### 3.4 Known 3B Model Limitations

- **Entities:** Sometimes generic ("N/A", "war", "oil") instead of proper names
- **Sentiment:** Present but occasionally counterintuitive
- **Macro flag:** Tends toward `true` even for company-specific items
- **Affected tickers:** Often empty

These are model-capacity issues, not code issues. A stronger model will improve quality automatically.

---

## 4. Phase 2: Dense Scoring

### 4.1 Design

- **One LLM call per (fact, ticker) pair.**
- For 13 chunks × ~3 facts/chunk × 2,803 tickers = ~110,000 calls.
- At ~1–2s per call with 4 workers ≈ **3–5 hours** for a full run.
- ThreadPoolExecutor for concurrency.
- **Resume support:** Skips pairs already in `fact_scores` table.

### 4.2 Scoring Prompt

```
You are a financial analyst. Given a news fact and a specific NYSE company,
determine if the fact is bullish, bearish, or neutral for that company's stock.
Output ONLY valid JSON: {"score": -1|0|1, "reason": "one sentence"}
```

### 4.3 Score Values

| Value | Meaning |
|-------|---------|
| `+1` | Bullish |
| `0`  | Neutral / no clear impact |
| `-1` | Bearish |

---

## 5. Phase 3: Matrix Builder

Produces two files per run date:

### 5.1 `scores/YYYY-MM-DD_matrix.csv`

Dense pivot table:
- Rows: 2,803 tickers
- Columns: `ticker`, `company_name`, `fact_001` … `fact_NNN`, `total_score`, `price`
- Explicit `0` for unscored cells

### 5.2 `scores/YYYY-MM-DD_facts.json`

Companion metadata:
```json
[
  {
    "fact_num": 1,
    "fact_id": "5-7-2026_c000_f000",
    "description": "...",
    "sentiment": "bearish",
    "is_macro": true,
    "source_file": "articles/5-7-2026.txt",
    "source_lines": [0, 45],
    "source_date": "2026-05-07"
  }
]
```

---

## 6. Interactive CLI

Running `python fact_scorer.py` (no args) launches an interactive wizard:

1. **Lists `.txt` files** in `articles/`
2. **Asks which file** (by number or full path)
3. **Guesses date from filename** (`5-7-2026` → `2026-05-07`, `2026-05-07` → `2026-05-07`, etc.)
   - Asks for confirmation
   - Falls back to manual entry if no date detected
4. **Explains workers** and asks for count
   - "Each worker sends one LLM request at a time. More workers = faster scoring, but harder on the Ollama server. Typical range: 2-8. Default: 4."
5. **Asks whether to skip yfinance price pull**

---

## 7. Database Schema

```sql
-- facts: the core extracted fact
create table facts (
    fact_id text primary key,
    description text,
    source_file text,
    source_line_start integer,
    source_line_end integer,
    source_date text,
    source_time text,
    sentiment text,
    is_macro integer,
    recorded_at text default current_timestamp
);

-- entities: people, companies, themes, locations
-- Populated from flat extraction + heuristics
create table entities (
    entity_id text primary key,
    name text,
    type text,        -- company | person | theme | location
    status text,
    first_seen text
);

-- fact_entities: many-to-many join
create table fact_entities (
    fact_id text,
    entity_id text,
    role text,
    primary key (fact_id, entity_id)
);

-- relationships: co-mention links (currently inferred)
create table relationships (
    rel_id integer primary key autoincrement,
    fact_id text,
    from_entity text,
    to_entity text,
    rel_type text,
    status text
);

-- implications: derived from sentiment + affected tickers
create table implications (
    implication_id integer primary key autoincrement,
    fact_id text,
    implication_type text,   -- e.g., revenue_forecast
    description text,
    basis_entity text,
    confidence real
);

-- fact_scores: the dense scoring matrix (fact × ticker)
create table fact_scores (
    score_id integer primary key autoincrement,
    fact_id text,
    ticker text,
    score integer check(score in (-1, 0, 1)),
    reasoning text,
    source_date text
);

-- weekly_rankings: aggregated per-week scores + prices
create table weekly_rankings (
    week_id text,
    ticker text,
    total_score integer,
    price_at_summary real,
    price_date text,
    rank_up integer,
    rank_down integer,
    primary key (week_id, ticker)
);
```

---

## 8. Accuracy Tracker

`accuracy_tracker.py` compares two weekly matrices:

- **Directional accuracy:** % of tickers where predicted sign matched realized return
- **Top decile return:** Average realized return of highest-scored 10%
- **Bottom decile return:** Average realized return of lowest-scored 10%
- **Spread:** Top decile return − Bottom decile return

Results logged to SQLite `accuracy_log` table + JSON report.

---

## 9. Manual Entry Gold Set

Entries #1–#10 were drafted manually from `articles/5-7-2026.txt` to validate automated extraction against. These represent the desired depth of extraction:
- Kraft Heinz / Steve Cahillane / consumer spending pressure
- Sweetgreen / fast-casual demand softness
- Iran war / oil price shock / macro links
- etc.

The flat schema was specifically revised (Entry #10) to ensure Phase 1 richness was not sacrificed.

---

## 10. Future Enhancement: Four Detailed Ollama Sub-Questions

**Planned:** Replace the single flat-extraction call with **four separate, focused Ollama calls** per chunk. Each call answers one sub-question designed to populate a specific part of the database with higher-quality structured data.

This is a major upgrade path once a stronger model is available (or if the current 3B models can be prompted more carefully). The four calls are:

### 10.1 Call 1 — Entity & Relationship Extraction
**Goal:** Populate `entities` and `relationships` tables with high-fidelity data.

**Sub-question:** *"Identify every person, company, organization, and macro force mentioned in this text. For each pair of entities, describe their relationship (e.g., 'leads', 'competes_with', 'caused', 'opposes')."*

**Output target:**
- `entities` table: proper names, correct types (not heuristics)
- `relationships` table: directional, typed relationships with evidence

### 10.2 Call 2 — Thematic & Macroeconomic Classification
**Goal:** Populate `themes`, classify `macro` flag accurately, and link facts to macro forces.

**Sub-question:** *"What macroeconomic themes (inflation, war, tariffs, AI, energy prices, interest rates, consumer spending, etc.) are present? Is this fact broad-market or company-specific?"*

**Output target:**
- `facts.is_macro` (reliable true/false)
- Theme entities in `entities` table
- `fact_entities` join with role = "theme"

### 10.3 Call 3 — Sentiment & Ticker Impact Assessment
**Goal:** Populate `affected_tickers` and `sentiment` with actual financial reasoning.

**Sub-question:** *"Which NYSE companies or sectors are most likely affected by this fact? For each, is the impact bullish, bearish, or neutral? Explain the causal chain."*

**Output target:**
- `facts.sentiment`
- `affected_tickers` (non-empty, reasoned guesses)
- Pre-populated `fact_scores` for obvious tickers (skip Phase 2 for those)

### 10.4 Call 4 — Forward-Looking Implications & Confidence
**Goal:** Populate `implications` table with nuanced, forward-looking forecasts.

**Sub-question:** *"What are the likely consequences of this fact over the next 1–4 weeks? Which entities are most exposed? How confident are you in each implication?"*

**Output target:**
- `implications` table: multiple implication types (revenue_forecast, margin_pressure, supply_chain_risk, regulatory_risk, etc.)
- Confidence scores per implication
- Time horizon tagging (short_term / medium_term)

### 10.5 Why Four Calls?

- **Specialization:** Each prompt can be tightly scoped, reducing the cognitive load on the model.
- **Quality:** A 3B model might fail at one giant nested JSON task but succeed at four smaller, focused tasks.
- **Observability:** Each call's output can be inspected, cached, and retried independently.
- **Database integrity:** If Call 3 fails, Calls 1, 2, and 4 still succeed — partial data is better than total failure.

### 10.6 Implementation Notes

- Each call would be wrapped in its own function (e.g., `extract_entities_relationships()`, `classify_themes()`, etc.)
- Results would be merged in Python before calling `save_fact_structure()`
- Resume support extends to each sub-call individually
- Consider caching raw LLM responses to `results/extraction_cache/` for debugging

---

## 11. Environment

- **OS:** Windows
- **Python:** 3.13
- **Virtual env:** `.venv` with `requests`, `httpx`, etc.
- **Ollama server:** Remote Linux box at `192.168.1.250:11434`
- **NYSE tickers:** 2,803 loaded from `listOfNYSE/nyse-listed.csv`
- **Test article:** `articles/5-7-2026.txt` (825 lines, 37.5 KB Bloomberg/tech/entertainment dump)

---

## 12. Historical Context

This project evolved from an earlier LM Studio/OpenAI-based pipeline. Key migrations:

| Era | Change |
|-----|--------|
| Original | OpenAI `/v1/chat/completions` via `llm_model.py` |
| Migration | Switched to Ollama `/api/generate` (unpacks `messages` into `system`+`prompt`, uses `num_predict`, parses `response` field) |
| Config | `LMSTUDIO_URL` → `OLLAMA_URL`; `DEFAULT_MODEL` → `OLLAMA_MODEL` |
| Health checks | `article_processor.py` now probes `/api/tags` |
| Dense scoring | Proven architecture; previously run successfully for weeks with stronger models |

---

*Last updated: 2026-05-06*
