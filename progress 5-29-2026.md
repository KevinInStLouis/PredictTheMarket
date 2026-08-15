# LMAgent Progress — May 29, 2026

**Resume instruction:** Read this file to restore context. The project is in `C:\Users\Kevin\Documents\Coding\LMAgent`.

---

## 1. Big-Picture Goal

Reorganize `main.py` so that **Stock Scoring Engine [8]** is the central engine, not a legacy option. Everything above it feeds data/questions into it. Everything below it consumes its output.

The user's workflow:
1. **Download emails** → extract story segments → present links
2. **Copy/paste** full article text from opened links into the program
3. **Review** pasted articles with auto-generated questions
4. Feed answered questions into **[8] Stock Scoring Engine** for the NYSE list

---

## 2. Menu Structure (Current)

```
INGEST
  [1] Gmail Downloader (interactive)
  [2] Quick Deep Dive Emails (Dive + Bloomberg + Variety)

PREPARE  ← feeds data & questions into Score
  [3]  Capture Articles from Emails
       (open links → paste full articles → save to JSON)
  [4]  Review Captured Articles
       (browse pasted articles with suggested questions)
  [7]  Databaser
       (extract facts → save to SQLite, no scoring)
  [9]  Process Articles
       (LLM themes & sentiment + dual-LLM question gen)
  [10] News Analyzer
       (7-dimension impact scan vs stock universe)
  [11] Question Workshop
       (build & manage the question pool for scoring)

SCORE  ← CENTRAL ENGINE
  [8]  Run Stock Scoring Engine
       (evaluate active questions against all companies)

ANALYZE & REPORT
  [12] Rank Stocks from Scores
  [13] Accuracy Tracker (backtest predictions)
  [14] History Payload8 Analysis
  [21] Backfill Timeseries (from existing matrices)

UTILITIES & DIAGNOSTICS
  [15] Check Ollama Connection
  [16] Manage URL Blocklist
  [17] Heartbeat (Scripture / Tasks)
  [18] Heartbeat Status Check
  [19] Pi NER Deploy
  [20] Vision Navigator
  [22] Vision Test
  [23] Vision Video
```

---

## 3. New / Modified Files

### `news_analyzer.py` — NEW
- Seven-dimension heuristic analysis for `(news, stock)` pairs
- Dimensions: shock_type, channel, exposure, materiality, surprise, direction, horizon
- `analyze_batch()` scans a news item against the full NYSE universe
- `suggest_questions_from_analysis()` generates scoring-engine-ready "Is [ticker]...?" questions
- Optional async `analyze_with_llm()` for deeper enrichment
- Standalone CLI at bottom

### `dashboard.py` — NEW
- Reusable tkinter status windows
- `StatusWindow` class runs in a background thread, updates via queue
- Shows Source, Destination, Status fields, and a scrollable log area
- Integrated into Gmail Downloader, Article Processor, Question Workshop, and Quick Deep Dive

### `email_segmenter.py` — NEW
- Parses newsletter HTML into structured `StorySegment` objects
- Uses BeautifulSoup: finds headings, walks parent containers, extracts snippets + links
- Currently works well for **Bloomberg** newsletters (9 segments extracted)
- **Still misses some stories** — e.g., the main Canada recession story was under "What You'll Need to Know Tomorrow" heading, not its own H2
- Saves output to `results/email_segments.json`

### `models.py` — MODIFIED
- `Question` dataclass now has `active: bool = True`
- Only active questions are fed to the scoring engine

### `scoring_engine.py` — MODIFIED
- Filters to active questions only at start of `run_scoring_loop()`

### `questions.py` — MODIFIED (template)
- `_save_questions_py()` in `main.py` now writes `active=True` for each question

### `gmail_downloader.py` — MAJOR REFACTOR
1. **Placeholder mode** — `PLACEHOLDER_MODE = True` stubs downloads to a text file (can flip to False for real IMAP)
2. **Saves raw HTML + JSON per email** instead of ugly `.txt` conversion
   - `{base}.html` — raw HTML body
   - `{base}.json` — metadata + extracted segments
3. **MIME header decoding** — `decode_header_value()` properly handles `=?utf-8?B?...` subjects
4. **Sender profiles** — `SENDER_PROFILES` dict controls what to save per domain:
   ```python
   SENDER_PROFILES = {
       "bloomberg.com": {"save_html": True, "save_links": True, "save_txt": False, "resolve_links": False},
       "divenewsletter.com": { ... },
       "variety.com": { ... },
       "breakingdefense.com": { ... },
       "default": { ... },
   }
   ```
5. **Segment extraction** — `save_email_package()` calls `email_segmenter.extract_segments_from_html()` and writes segments into the JSON with `has_full_text: false` and `full_text: ""`
6. **Dashboard integration** — live status window during download

### `process_articles.py` — MODIFIED
- Dashboard popup at startup showing source file, output dir, and config
- Logs progress to the dashboard window

### `main.py` — MAJOR REFACTOR
- Restructured menu into INGEST → PREPARE → SCORE → ANALYZE → UTILITIES
- **[8] is now the central engine** (no more "legacy" label)
- **Question Workshop [11]** — sub-menu for managing the question pool:
  - View all questions (active/inactive)
  - Add new question (existing LLM-paste flow)
  - Toggle active/inactive
  - Remove questions
  - Import suggested questions from News Analyzer
- **Capture Articles [3]** — interactive segment browser:
  - Lists downloaded email JSONs with segment counts
  - For each segment: shows headline, snippet, link
  - Actions: **[O]pen link** → **[P]aste full article** → **[K]eep snippet only** → **[S]kip**
  - Saves `full_text` and `has_full_text: true` back into the JSON
- **Review Captured [4]** — shows only segments with `has_full_text == true`:
  - Displays headline + full text
  - Runs `news_analyzer.analyze()` + `suggest_questions_from_analysis()`
  - Prints suggested scoring-engine questions
- Dashboards integrated into Question Workshop and Quick Deep Dive

### Deleted files
- `link_browser.py`
- `manual_text_capture.py`
- `manual_pdf_helper.py`
- `read_captured_articles.py`

---

## 4. Key Discovery from Today's Session

**Variety emails are NOT useless.** The user correctly identified that the email body itself contains full article summaries that mention public companies:

| Story | Company/Ticker Relevance |
|-------|-------------------------|
| Tom Hardy / MobLand | **Paramount+** (PARA) |
| Backrooms box office | **A24** (private, but media sector) |
| Jorge Gutierrez AI series | **Amazon MGM Studios** (AMZN) |
| Half Man Emmy push | **HBO** (WBD) |

**Implication:** We do not need to resolve every tracking link to get value. The **snippet in the email** is already useful content. The segment extractor's job is to preserve headline + snippet + link as a structured unit.

---

## 5. Known Issues / Next Steps

### A. Segment extractor misses some stories
- Bloomberg's main "Canada recession" story appeared under the H1 "What You Need to Know Today" instead of its own H2
- The extractor needs smarter heuristic: if a heading is a section wrapper, look for bold paragraphs or sub-headings inside it
- **Action needed:** Improve `email_segmenter.py` to handle Bloomberg's wrapper structure and Variety's table-based layout

### B. Tracking links vs real links
- Variety/Dive emails are **100% tracking redirects** (`click.email.variety.com`, `link.retaildive.com`)
- Bloomberg has **mixed** links: real `bloomberg.com/news/articles/...` URLs + tracking redirects
- **Question:** Should the downloader `resolve_links: True` for Variety/Dive? (HTTP HEAD request to follow redirect)
- **Question:** Should Variety stay in the Deep Dive preset?

### C. Capture interface could be smoother
- Currently the user must manually open the link in Edge, copy, come back, press P, paste
- **Possible enhancement:** Auto-open link in default browser? (webbrowser module)
- **Possible enhancement:** If user presses K (keep snippet), mark it but also feed the snippet into the scoring engine as a "lightweight" fact

### D. Review interface questions are generic
- `suggest_questions_from_analysis()` uses a placeholder ticker "EXAMPLE"
- **Next step:** Run the analyzer against the actual NYSE universe to find which tickers are most affected, then generate ticker-specific questions

### E. File naming
- The old `.txt` files with base64 subjects still exist in `downloaded_emails/` from earlier test downloads
- **Cleanup:** Safe to delete `*.txt` files; the new format is `.html` + `.json`

---

## 6. How to Resume Tomorrow

1. Read this file.
2. Run `python main.py`.
3. Download emails with **[2] Quick Deep Dive**.
4. Test **[3] Capture Articles** and **[4] Review Captured**.
5. Discuss improvements to the segment extractor (Issue A above).
6. Decide on tracking-link resolution (Issue B).

---

## 7. Quick Reference: Important Paths

| Path | Purpose |
|------|---------|
| `downloaded_emails/` | Downloaded emails (`.html` + `.json`) |
| `gmail_hyperlinks.csv` | Master hyperlink index (legacy, still populated) |
| `results/email_segments.json` | Standalone segmenter output |
| `questions.py` | Active question pool |
| `results/` | Scores, reasoning, SQLite DB |

---

## 8. Test Commands

```bash
# Download one email and inspect segments
python test_new_format.py

# Inspect the most recent JSON
python check_json.py

# Deep inspection of a single email
python inspect_email_one.py

# Review 10 emails in batch
python review_emails.py
```

---

*End of progress log. Last updated: 2026-05-29.*
