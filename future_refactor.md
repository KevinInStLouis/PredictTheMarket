# Future Refactor Plan

This file contains two related plans:

1. Refactoring `LMAgent/main.py` so it stops being a 51-function monolith.
2. Integrating the TimeSeries Black-Scholes long-hold analyzer as menu option `[9]`.

---

## Part 1: Refactor `LMAgent/main.py`

### Current problem

- `main.py` is ~83 KB and contains **51 functions** with no classes.
- It mixes CLI menu code, utility helpers, interactive dashboards, article capture, question management, scoring, and ranking.
- There are duplicate `_debug` functions and four similar dashboard loops.
- Business logic is hard to test because it is buried inside `input()` / `print()` loops.

### Goal

Turn `main.py` into a thin launcher and move the heavy logic into focused modules.

### Target structure

```
LMAgent/
├── main.py                          # thin launcher + menu only
├── core/
│   └── cli_utils.py                 # file counters, date helpers, router summary
├── modules/
│   ├── question_workshop.py         # option [5]
│   ├── article_capture.py           # options [3] and full-pipeline capture
│   ├── article_review.py            # review captured articles
│   ├── auto_article_scoring.py      # option [4]
│   ├── scoring_engine.py            # option [6]
│   ├── dual_llm_rankings.py         # option [8]
│   └── news_analyzer_cli.py         # news analyzer launcher
├── dashboard.py                     # shared interactive-menu primitives
└── future_refactor.md               # this file
```

### Phase 1: soft cull (safe, low risk)

1. **Remove duplicate `_debug` function.**
   - There are two `_debug` helpers around lines 1486 and 1722.
   - Keep the more informative one; delete the other.
   - Update any callers.

2. **Move pure utility functions to `core/cli_utils.py`.**
   - `count_files_in`
   - `count_lines_in`
   - `latest_score_date`
   - `router_summary`
   - `question_pool_summary`
   - `print_status` (or split into status helpers)
   - `count_ts_dates`

3. **Keep `run_script` in `main.py` or move to `core/cli_utils.py`.**
   - It is a generic launcher helper used by multiple options.

### Phase 2: extract modules (medium risk)

1. **Extract `modules/question_workshop.py`.**
   - Move `_question_workshop_menu`, `_question_listing`, `_toggle_question_active`, `_dashboard_for_workshop`, `run_question_workshop`, `_load_existing_questions`, `_save_questions_py`, `_append_question_to_txt`, `_make_question_id`.

2. **Extract `modules/article_capture.py`.**
   - Move `_dashboard_for_capture`, `_collect_uncaptured_segments`, `_capture_one_segment`, `_save_captured_segments`, `_collect_captured_articles`, `_import_selected_suggestions`, `run_capture_articles`, and the full-pipeline capture step.

3. **Extract `modules/article_review.py`.**
   - Move `_dashboard_for_review`, `_load_stock_universe`, `_print_llm_prompt_block`, `run_review_captured`.

4. **Extract `modules/auto_article_scoring.py`.**
   - Move `_dashboard_for_auto_scoring`, `run_auto_article_scoring`, `_debug` (the scoring one), `_append_auto_article_results`, `_update_auto_article_aggregate`, `_print_top_auto_article_tickers`.

5. **Extract `modules/scoring_engine.py`.**
   - Move `run_scoring_engine` and its progress/resume logic.

6. **Extract `modules/dual_llm_rankings.py`.**
   - Move `run_dual_llm_rankings` and its CSV writing logic.

7. **Create `dashboard.py`.**
   - Shared primitives for numbered menus, pagination, and "0 = back" handling.
   - Refactor the four `_dashboard_for_*` functions to use shared helpers.

### Phase 3: clean `main.py`

After extraction, `main.py` should contain only:

- `show_menu()`
- `main()`
- thin wrapper functions like `run_full_pipeline()` that import and call module code
- `run_script()` or an import of it

### Testing checklist after refactor

Run each menu option once:

- `[0]` Exit
- `[1]` Run Full Pipeline
- `[2]` Download Emails
- `[3]` Capture Articles from Emails
- `[4]` Dual-LLM Article-by-Article Stock Scoring
- `[5]` Question Workshop
- `[6]` Run Stock Scoring Engine
- `[7]` Check Ollama Connection
- `[8]` Calculate Dual-LLM Rankings
- `[9]` Black-Scholes Long-Hold Analyzer

### Time estimate

- Phase 1: 15–30 minutes.
- Phase 2: 2–4 hours, depending on how tightly coupled the dashboards are.
- Phase 3 + testing: 1–2 hours.

---

## Part 2: TimeSeries Option 9 Integration Plan

### Current state

- `TimeSeries-Forecasting-on-Stock-Market-Data/scripts/black_scholes_long_hold.py` exists and works.
- It reads `LMAgent/results/dual_llm_scores.csv` and `dual_llm_aggregated_scores.csv`.
- `LMAgent/main.py` now has a menu entry `[9] Black-Scholes Long-Hold Analyzer (3% target)`.
- `LMAgent/main.py` calls `run_timeseries_long_hold_analyzer()`, which launches the TimeSeries script in a subprocess.

### Goal

Make option `[9]` robust and convenient:

1. Automatically copy the latest LMAgent result CSVs into the TimeSeries folder before running.
2. Handle missing files gracefully.
3. Return the ranked results in a predictable location.

### Steps

#### Step 1: Create `TimeSeries/scripts/sync_lmagent_results.py`

A small utility that:

- Checks `LMAgent/results/` for the newest `dual_llm_scores*.csv`.
- Copies it to `TimeSeries/data/lmagent_inputs/dual_llm_scores.csv`.
- Does the same for `dual_llm_aggregated_scores.csv` if available.
- Logs what it copied and from where.

#### Step 2: Update `black_scholes_long_hold.py`

- Change its default input path to the synced copy:
  `TimeSeries/data/lmagent_inputs/dual_llm_scores.csv`.
- Add a fallback to `LMAgent/results/dual_llm_scores.csv` if the synced copy is missing.
- Accept an optional `--input` argument so it can still be pointed elsewhere.

#### Step 3: Update `run_timeseries_long_hold_analyzer()` in `LMAgent/main.py`

- Before launching the TimeSeries script, call `sync_lmagent_results.py`.
- If sync fails, print a clear message and do not launch the analyzer.
- After the analyzer finishes, print the path to the output CSV.

#### Step 4: Update `TimeSeries/main.py`

- Keep option `[9]` there as well for users who start from the TimeSeries folder.
- Make option `[9]` run the sync + analyzer.

#### Step 5: Add auto-copy on LMAgent scoring completion (optional)

- After `run_dual_llm_rankings()` or `run_auto_article_scoring()` finishes, optionally call the sync script so TimeSeries always has fresh inputs.
- This makes option `[9]` near-instant when run from LMAgent.

### Files to create or modify

| File | Action |
|------|--------|
| `TimeSeries/scripts/sync_lmagent_results.py` | Create |
| `TimeSeries/scripts/black_scholes_long_hold.py` | Update paths + add `--input` |
| `LMAgent/main.py` | Update `run_timeseries_long_hold_analyzer()` to sync first |
| `TimeSeries/main.py` | Keep option 9, add sync step |

### Output contract

After running option `[9]`, the user should find:

```
TimeSeries/artifacts/long_hold_analysis/long_hold_analysis.csv
```

containing:

- `ticker`, `company`
- `current_price_S`, `target_price_3pct`
- `days_to_target_T`, `sigma`, `sigma_source`
- `prob_above_3pct`, `expected_gain_pct`, `annualized_expected_gain_pct`
- `total_bs`, `composite_score`
- optional capital-allocation columns

### Testing checklist

1. Run LMAgent option `[8]` to generate `dual_llm_scores.csv`.
2. Run LMAgent option `[9]`.
3. Verify the sync script copied the CSVs.
4. Verify the analyzer produced `long_hold_analysis.csv`.
5. Open the CSV and confirm the top-ranked tickers make sense.

---

## Notes

- Do not delete `main.py` until the refactor is complete and tested.
- Keep backups of working `main.py` versions before each phase.
- The Black-Scholes analyzer assumes `dual_llm_scores.csv` exists; if it does not, it should fail gracefully with a helpful message.
