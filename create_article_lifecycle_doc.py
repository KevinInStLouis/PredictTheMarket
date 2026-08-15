"""
Create a Word document showing how articles are handled after pasting.
"""
from pathlib import Path
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH


def add_heading(doc, text, level=1):
    return doc.add_heading(text, level=level)


def add_paragraph(doc, text, style=None):
    return doc.add_paragraph(text, style=style)


def add_code_block(doc, code):
    p = doc.add_paragraph()
    run = p.add_run(code)
    run.font.name = "Courier New"
    run.font.size = Pt(9)
    return p


def main():
    doc = Document()

    title = doc.add_heading("Part Two: How an Article Is Handled After It Is Pasted", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    add_paragraph(
        doc,
        "This document traces every function that touches a captured article after you paste its text. "
        "It covers storage, reading, scoring, aggregation, and any question generation paths.",
    )

    # 1. Where articles live
    add_heading(doc, "1. Where Articles Live After Pasting", level=1)
    add_paragraph(
        doc,
        "When you capture an article, the text is stored inside the email's JSON file in "
        "downloaded_emails/. Each email contains a list of segments, and a segment with an article "
        "looks like this:",
    )
    add_code_block(
        doc,
        '''{
  "subject": "Variety Awards Circuit",
  "date": "29 Jun 2026 17:06:06 -0000",
  "sender": "Variety Awards Circuit",
  "segments": [
    {
      "headline": "Awards Circuit",
      "snippet": "...",
      "link": "https://variety.com/...",
      "links": [{"text": "Read more", "url": "https://variety.com/..."}],
      "has_full_text": true,
      "full_text": "The full article text you pasted..."
    }
  ]
}''',
    )
    add_paragraph(doc, "The key fields are:")
    add_paragraph(doc, "has_full_text — boolean flag set to True once the article has been captured.", style="List Bullet")
    add_paragraph(doc, "full_text — the actual pasted article text.", style="List Bullet")
    add_paragraph(doc, "headline, snippet, link — metadata from the email.", style="List Bullet")

    # 2. Capture stage
    add_heading(doc, "2. Stage 1: Pasting and Saving the Article", level=1)
    add_paragraph(doc, "Function: _capture_one_segment(item)")
    add_paragraph(
        doc,
        "This helper is called both by the full pipeline and by the standalone capture workflow. "
        "It receives a segment, opens its URL in the browser, and prompts you to paste the article.",
    )
    add_code_block(
        doc,
        '''def _capture_one_segment(item: dict) -> Optional[str]:
    seg = item["segment"]
    headline = seg.get("headline", "Untitled")
    snippet = seg.get("snippet", "")
    links = seg.get("links", [])
    if not links and seg.get("link"):
        links = [{"text": seg.get("link_text", ""), "url": seg.get("link", "")}]
    primary = links[0] if links else {}
    url = primary.get("url", "")

    if url:
        webbrowser.open(url)

    full_text, action = text_paste_dialog(
        title=f"Paste Article — {headline[:50]}",
        headline=headline,
        url=url,
    )''',
    )
    add_paragraph(doc, "After the dialog returns:")
    add_paragraph(doc, "If action is 'continue' and text exists: seg['full_text'] = text; seg['has_full_text'] = True.", style="List Bullet")
    add_paragraph(doc, "If action is 'skip': seg['full_text'] = ''; seg['has_full_text'] = True.", style="List Bullet")
    add_paragraph(doc, "If action is 'quit': save the current text (if any), then return 'quit' so the caller can stop.", style="List Bullet")

    add_paragraph(doc, "Function: _save_captured_segments(queue)")
    add_paragraph(doc, "Writes any modified email JSON files back to disk with indent=2 formatting.")
    add_code_block(
        doc,
        '''def _save_captured_segments(queue: list[dict]) -> None:
    for item in queue:
        if item.get("modified"):
            item["file"].write_text(
                json.dumps(item["data"], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )''',
    )

    add_paragraph(doc, "Function: run_capture_articles()")
    add_paragraph(
        doc,
        "The standalone [3] menu option. It automatically finds the next uncaptured link across all emails, "
        "shows the paste dialog, and repeats. It also maintains a skip count in link_skip_counts.json so "
        "spam/registration links skipped 5 times are auto-skipped.",
    )
    add_code_block(
        doc,
        '''def run_capture_articles():
    skip_counts = _load_skip_counts()
    while True:
        target, data, seg = _find_next_uncaptured()
        if skip_counts.get(url, 0) >= AUTO_SKIP_THRESHOLD:
            # auto-skip spam/registration links
            seg["has_full_text"] = True
            seg["full_text"] = ""
            continue
        ...
        full_text, action = text_paste_dialog(...)
        ...
        if action == "skip" and url:
            skip_counts[url] = skip_counts.get(url, 0) + 1
            _save_skip_counts(skip_counts)''',
    )

    # 3. Collecting captured articles
    add_heading(doc, "3. Stage 2: Reading Captured Articles Back", level=1)
    add_paragraph(doc, "Function: _collect_captured_articles(json_dir)")
    add_paragraph(
        doc,
        "This function scans every downloaded email JSON and pulls out segments that have non-empty full_text. "
        "It returns a list of flat article dictionaries used by scoring and question-generation functions.",
    )
    add_code_block(
        doc,
        '''def _collect_captured_articles(json_dir: Path, skip_categories: set[str] | None = None) -> list[dict]:
    captured = []
    for f in json_dir.glob("*.json"):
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
    return captured''',
    )

    # 4. Auto scoring
    add_heading(doc, "4. Stage 3: Automatic Article-by-Article Scoring", level=1)
    add_paragraph(doc, "Function: run_auto_article_scoring()")
    add_paragraph(
        doc,
        "Called by menu option [4]. It loads all captured articles and all NYSE companies, then scores each "
        "company against each article in parallel.",
    )
    add_code_block(
        doc,
        '''def run_auto_article_scoring():
    captured = []   # from downloaded_emails/*.json
    companies = load_companies(config.COMPANIES_PATH)

    for art in captured:
        headline = art["headline"]
        text = art["full_text"] or art["snippet"]

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {
                executor.submit(score_article_direction, headline, text, c.ticker, c.name): c
                for c in companies
            }
            for future in as_completed(futures):
                company = futures[future]
                score = future.result()   # 1, 0, or -1
                # append to article_results

        _append_auto_article_results(detail_path, article_results, ...)
        _update_auto_article_aggregate(detail_path, aggregate_path, ...)''',
    )

    add_paragraph(doc, "Function: score_article_direction() in llm_client.py")
    add_paragraph(
        doc,
        "This is where the article text actually enters the LLM. The prompt asks whether a specific "
        "ticker will go up, down, or neutral based on the article.",
    )
    add_code_block(
        doc,
        '''def score_article_direction(article_headline, article_text, ticker, company_name) -> int:
    user_prompt = f"""Article headline: {article_headline}

Article text:
{article_text[:2000]}

Based on this news, will {ticker} ({company_name}) stock go up, down, or neutral?
Answer with only "1", "0", or "-1"."""

    content = _post(messages=[
        {"role": "system", "content": SYSTEM_PROMPT_ARTICLE_DIRECTION},
        {"role": "user", "content": user_prompt},
    ], max_tokens=16, temperature=0.0)

    # parse 1 / 0 / -1
    if "-1" in content: return -1
    if "1" in content: return 1
    if "0" in content: return 0
    return 0''',
    )

    # 5. Aggregation
    add_heading(doc, "5. Stage 4: Aggregating Article Scores", level=1)
    add_paragraph(doc, "Function: _update_auto_article_aggregate()")
    add_paragraph(
        doc,
        "After each article is scored, this function re-reads the detail CSV, sums scores per ticker, "
        "counts up/neutral/down occurrences, sorts by total score descending, and writes the aggregate CSV.",
    )
    add_code_block(
        doc,
        '''def _update_auto_article_aggregate(detail_path, aggregate_path, fieldnames):
    totals = defaultdict(lambda: {...})
    for row in csv.DictReader(detail_path.open(...)):
        ticker = row["ticker"]
        score = int(row["score"])
        totals[ticker]["total_score"] += score
        totals[ticker]["articles_scored"] += 1
        if score == 1: totals[ticker]["up_count"] += 1
        elif score == -1: totals[ticker]["down_count"] += 1
        else: totals[ticker]["neutral_count"] += 1

    rows.sort(key=lambda r: r["total_score"], reverse=True)
    # write aggregate CSV''',
    )

    # 6. Question generation path
    add_heading(doc, "6. Alternative Path: Generating Questions from Articles", level=1)
    add_paragraph(
        doc,
        "Although menu option [4] now scores articles directly, the question-generation path still exists "
        "inside run_full_pipeline() and run_review_captured().",
    )
    add_paragraph(doc, "Function: run_review_captured()")
    add_paragraph(doc, "The old [4] function. Loads captured articles, shows each one, and calls generate_universal_questions() to suggest LLM questions.")
    add_code_block(
        doc,
        '''def run_review_captured():
    captured = _collect_captured_articles(json_dir)
    for art in captured:
        suggestions = generate_universal_questions(
            headline, text, n=3, date=art.get("date")
        )''',
    )
    add_paragraph(doc, "Function: generate_universal_questions() in llm_client.py")
    add_paragraph(
        doc,
        "Asks the LLM to write 'Is the company...' questions based on the article. The prompt emphasizes "
        "that the company in the article is not the company being scored.",
    )

    # 7. Full pipeline article flow
    add_heading(doc, "7. How Articles Flow Through the Full Pipeline", level=1)
    add_paragraph(doc, "Function: run_full_pipeline()")
    add_paragraph(
        doc,
        "Menu option [1] chains everything together. After downloading emails, it captures articles, "
        "collects captured articles, generates questions from them, and finally runs the stock scoring engine.",
    )
    add_code_block(
        doc,
        '''def run_full_pipeline():
    # 1. download
    download_preset(...)
    # 2. capture
    queue = _collect_uncaptured_segments(json_dir)
    for item in batch: _capture_one_segment(item)
    _save_captured_segments(batch)
    # 3. generate questions from captured articles
    captured = _collect_captured_articles(json_dir)
    for art in captured:
        generate_universal_questions(...)
    # 4. score
    run_scoring_engine()''',
    )

    # 8. Summary diagram
    add_heading(doc, "8. Article Lifecycle Summary", level=1)
    add_paragraph(doc, "Paste in [3] → stored as segment.full_text in downloaded_emails/*.json")
    add_paragraph(doc, "↓")
    add_paragraph(doc, "[4] run_auto_article_scoring() reads full_text via _collect_captured_articles()")
    add_paragraph(doc, "↓")
    add_paragraph(doc, "score_article_direction() sends article + ticker to LLM")
    add_paragraph(doc, "↓")
    add_paragraph(doc, "Scores appended to results/auto_article_scores.csv")
    add_paragraph(doc, "↓")
    add_paragraph(doc, "_update_auto_article_aggregate() ranks tickers by total score")

    # Glossary
    doc.add_page_break()
    add_heading(doc, "Glossary of Python Terms, Programs, and Concepts", level=1)

    glossary = [
        ("API", "Application Programming Interface. Rules that let programs talk to each other; here, the Ollama API sends prompts to the LLM."),
        ("as_completed", "A function from concurrent.futures that yields futures as they finish, used to process LLM responses as soon as they arrive."),
        ("Boolean", "A True/False value. has_full_text is a boolean flag marking whether an article has been pasted."),
        ("CSV", "Comma-Separated Values. A simple table format used for auto_article_scores.csv and the aggregate file."),
        ("Dataclass", "A Python decorator that simplifies classes that mainly store data, such as Company and Question."),
        ("Dictionary", "A key-value data structure written {'key': 'value'}. Email JSON data is loaded as dictionaries."),
        ("Future", "An object representing a result that will be available later. Used with ThreadPoolExecutor to run LLM calls in parallel."),
        ("Function", "A reusable block of code. Examples: _capture_one_segment, score_article_direction."),
        ("has_full_text", "The boolean flag inside a segment that means the article text has been pasted."),
        ("IMAP", "Internet Message Access Protocol. gmail_downloader.py uses IMAP to fetch emails from Gmail."),
        ("JSON", "JavaScript Object Notation. The format used to store downloaded emails under downloaded_emails/."),
        ("LLM", "Large Language Model. The AI that reads articles and returns scores or questions."),
        ("List", "An ordered collection in Python: [item1, item2]. Captured articles are stored in a list."),
        ("Loop", "Code that repeats. The program loops over emails, segments, companies, and questions."),
        ("Module", "A Python file that can be imported. Examples: llm_client.py, company_loader.py."),
        ("Ollama", "The local LLM server LMAgent queries over the network."),
        ("Path", "An object from pathlib representing a file or directory path."),
        ("Prompt", "The text sent to the LLM. The scoring prompt includes the article headline, text, and ticker."),
        ("Return value", "The value a function gives back. score_article_direction returns 1, 0, or -1."),
        ("Segment", "A piece of an email JSON that represents one article link plus its captured text."),
        ("Set", "An unordered collection of unique items. Used to track modified email files."),
        ("SQLite", "A file-based database used by the stock scoring engine to store per-ticker totals."),
        ("String", "Text data in Python. Article full_text is a string."),
        ("Subprocess", "A separate process launched by Python. run_script() uses subprocess to start helper scripts."),
        ("ThreadPoolExecutor", "Runs tasks in parallel threads. Used to score thousands of companies quickly."),
        ("Ticker", "A stock symbol such as AAPL or MSFT."),
        ("Tuple", "An ordered, immutable pair or group: (value1, value2). text_paste_dialog returns (text, action)."),
        ("Variable", "A named value such as captured = [] or score = 1."),
        ("Verdict", "The LLM's answer: Up, Down, or Neutral."),
    ]

    for term, definition in glossary:
        p = doc.add_paragraph()
        run = p.add_run(f"{term}: ")
        run.bold = True
        p.add_run(definition)

    out_path = Path("Part Two - How an Article Is Handled After Pasting.docx")
    doc.save(str(out_path))
    print(f"Saved: {out_path.resolve()}")


if __name__ == "__main__":
    main()
