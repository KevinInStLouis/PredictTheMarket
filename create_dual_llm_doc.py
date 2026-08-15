"""
Create a Word document tracing the dual-LLM article scoring flow.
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

    title = doc.add_heading("Part Three: How an Article Flows Through the Dual-LLM Scorer", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    add_paragraph(
        doc,
        "This document traces a single captured article through the new dual-LLM scoring system. "
        "It shows every loop, every function call, every LLM prompt, and how the results land in the CSV.",
    )

    # 1. Entry
    add_heading(doc, "1. Entry: The User Presses [4]", level=1)
    add_paragraph(doc, "main() reads the choice and calls:")
    add_code_block(doc, "elif choice == \"4\":\n    run_auto_article_scoring()")
    add_paragraph(
        doc,
        "This function now runs the dual-LLM workflow. It replaces the old single-LLM direction-only scorer.",
    )

    # 2. Load articles
    add_heading(doc, "2. Loading Articles (Loop 1)", level=1)
    add_paragraph(doc, "run_auto_article_scoring() first builds a list of captured articles from two sources:")
    add_code_block(
        doc,
        '''for f in json_dir.glob("*.json"):                 # LOOP 1a
    data = json.loads(f.read_text())
    for seg in data.get("segments", []):          # LOOP 1b (nested)
        if seg.get("has_full_text") and seg.get("full_text"):
            captured.append({...})

for f in sorted(articles_dir.glob("*.txt")):      # LOOP 1c
    text = f.read_text().strip()
    captured.append({...})''',
    )
    add_paragraph(doc, "Result: a Python list called captured, where each item is one article with headline, full_text, source, and date.")

    # 3. Load companies
    add_heading(doc, "3. Loading Companies (One Call)", level=1)
    add_paragraph(doc, "The NYSE company list is loaded once:")
    add_code_block(doc, "companies = load_companies(config.COMPANIES_PATH)")
    add_paragraph(doc, "This returns about 2,803 Company objects, each with .ticker and .name.")

    # 4. Outer article loop
    add_heading(doc, "4. Outer Loop: For Each Article", level=1)
    add_paragraph(doc, "The outer loop walks through every captured article:")
    add_code_block(
        doc,
        '''for i, art in enumerate(captured, 1):           # LOOP 2 (outer)
    headline = art["headline"]
    text = art["full_text"] or art["snippet"]
    col_name = f"Article {i}: {headline[:60]}"
    ...''',
    )
    add_paragraph(doc, "Inside this loop, one entire column of the CSV matrix is produced — one JSON cell per stock.")

    # 5. Inner company loop / thread pool
    add_heading(doc, "5. Inner Loop: For Each Stock in the Article", level=1)
    add_paragraph(doc, "Inside the article loop, a ThreadPoolExecutor submits one dual-score task per company:")
    add_code_block(
        doc,
        '''with ThreadPoolExecutor(max_workers=6) as executor:   # 6 workers
    futures = {
        executor.submit(dual_article_score, headline, text, c.ticker, c.name): c
        for c in companies                              # LOOP 3 (inner)
    }

    for future in as_completed(futures):                # LOOP 4 (process results)
        company = futures[future]
        result = future.result()                        # {"direction": 1, "likelihood": 75, "bs": 1.5}
        matrix[company.ticker]["scores"][col_name] = json.dumps(result)''',
    )
    add_paragraph(doc, "There are four loops here:")
    add_paragraph(doc, "LOOP 2: over articles", style="List Bullet")
    add_paragraph(doc, "LOOP 3: over companies (creates futures)", style="List Bullet")
    add_paragraph(doc, "LOOP 4: over completed futures (collects results)", style="List Bullet")
    add_paragraph(doc, "LOOP 5: inside dual_article_score, two LLM calls run in parallel", style="List Bullet")

    # 6. dual_article_score
    add_heading(doc, "6. dual_article_score(): The Two Parallel LLM Calls", level=1)
    add_paragraph(doc, "For one stock, this function fires both LLM calls at the same time:")
    add_code_block(
        doc,
        '''def dual_article_score(headline, text, ticker, company_name):
    with ThreadPoolExecutor(max_workers=2) as executor:     # LOOP 5
        direction_future = executor.submit(
            score_article_direction, headline, text, ticker, company_name, 0
        )
        likelihood_future = executor.submit(
            score_article_likelihood, headline, text, ticker, company_name, 1
        )
        direction = direction_future.result()
        likelihood = likelihood_future.result()

    bs = direction * (likelihood / 50.0)
    return {"direction": direction, "likelihood": likelihood, "bs": round(bs, 4)}''',
    )

    # 7. LLM 1
    add_heading(doc, "7. LLM Call 1: Direction (Endpoint 0)", level=1)
    add_paragraph(doc, "score_article_direction() pins the request to config.TEXT_ENDPOINTS[0]:")
    add_code_block(
        doc,
        '''SYSTEM: "You evaluate whether a stock will go up, down, or stay neutral..."

USER:
Article headline: {headline}

Article text:
{text[:2000]}

Based on this news, will {ticker} ({company_name}) stock go up, down, or neutral?
Answer with only "1", "0", or "-1".''',
    )
    add_paragraph(doc, "The response is parsed to extract 1, 0, or -1. If parsing fails, it defaults to 0.")

    # 8. LLM 2
    add_heading(doc, "8. LLM Call 2: Likelihood (Endpoint 1)", level=1)
    add_paragraph(doc, "score_article_likelihood() pins the request to config.TEXT_ENDPOINTS[1]:")
    add_code_block(
        doc,
        '''SYSTEM: "You evaluate how likely a news article is to affect a specific stock..."

USER:
Article headline: {headline}

Article text:
{text[:2000]}

How likely is this news to materially affect {ticker} ({company_name})?
Answer with only an integer from 1 (very unlikely) to 99 (very likely).''',
    )
    add_paragraph(doc, "The response is parsed for an integer 1–99. If parsing fails, it defaults to 50.")

    # 9. BS calc
    add_heading(doc, "9. Naive Black-Scholes Calculation", level=1)
    add_paragraph(doc, "After both LLMs answer, the function computes:")
    add_code_block(doc, "bs = direction * (likelihood / 50.0)")
    add_paragraph(doc, "Examples:")
    add_paragraph(doc, "direction = 1, likelihood = 99 → bs = 1.98", style="List Bullet")
    add_paragraph(doc, "direction = 1, likelihood = 50 → bs = 1.00", style="List Bullet")
    add_paragraph(doc, "direction = -1, likelihood = 75 → bs = -1.50", style="List Bullet")
    add_paragraph(doc, "direction = 0 → bs = 0.00", style="List Bullet")

    # 10. Matrix storage
    add_heading(doc, "10. Storing Results in the Matrix", level=1)
    add_paragraph(doc, "The matrix is a Python dictionary keyed by ticker:")
    add_code_block(
        doc,
        '''matrix = {
    "AAPL": {
        "company_name": "Apple Inc.",
        "scores": {
            "Article 1: Canada edged into...": '{"direction": -1, "likelihood": 45, "bs": -0.9}',
            "Article 2: Awards Circuit": '{"direction": 0, "likelihood": 12, "bs": 0.0}',
        }
    },
    ...
}''',
    )

    # 11. CSV write
    add_heading(doc, "11. Writing the CSV After Each Article", level=1)
    add_paragraph(doc, "After Loop 4 finishes one article, the entire matrix CSV is rewritten with the new column:")
    add_code_block(
        doc,
        '''fieldnames = ["ticker", "company_name"] + article_columns
with matrix_path.open("w", newline="", encoding="utf-8") as fh:
    writer = csv.DictWriter(fh, fieldnames=fieldnames)
    writer.writeheader()
    for ticker in sorted(matrix.keys()):
        row = {"ticker": ticker, "company_name": matrix[ticker]["company_name"]}
        for col in article_columns:
            row[col] = matrix[ticker]["scores"].get(col, "")
        writer.writerow(row)''',
    )
    add_paragraph(doc, "This means you can copy results/dual_llm_scores.csv at any time and see the latest completed article columns.")

    # 12. Dashboard
    add_heading(doc, "12. Dashboard Updates", level=1)
    add_paragraph(doc, "While the loops run, the status window is updated:")
    add_paragraph(doc, "Current article: Article 5/565: Canada edged into...", style="List Bullet")
    add_paragraph(doc, "Article progress: 1500/2803 scored", style="List Bullet")
    add_paragraph(doc, "Current stock: MSFT", style="List Bullet")
    add_paragraph(doc, "Total dual-scores: grows as articles complete", style="List Bullet")

    # 13. After all articles
    add_heading(doc, "13. After All Articles Complete", level=1)
    add_paragraph(doc, "Loop 2 finishes. The CSV now has:")
    add_paragraph(doc, "2,803 rows (one per stock)", style="List Bullet")
    add_paragraph(doc, "565 article columns (one per captured article)", style="List Bullet")
    add_paragraph(doc, "Each cell is JSON with direction, likelihood, and bs", style="List Bullet")

    # 14. Rankings
    add_heading(doc, "14. Stage 2: User Presses [8] — Calculate Dual-LLM Rankings", level=1)
    add_paragraph(doc, "main() calls run_dual_llm_rankings().")
    add_paragraph(doc, "This function reads results/dual_llm_scores.csv and loops over every row and every JSON cell:")
    add_code_block(
        doc,
        '''for row in reader:                              # LOOP 6 (over stocks)
    ticker = row["ticker"]
    for col in article_cols:                    # LOOP 7 (over articles)
        data = json.loads(row[col])
        totals[ticker]["total_bs"] += data["bs"]
        totals[ticker]["avg_direction"] += data["direction"]
        totals[ticker]["avg_likelihood"] += data["likelihood"]''',
    )
    add_paragraph(doc, "It then sorts stocks by total_bs descending and writes results/dual_llm_rankings.csv.")

    # 15. Summary of loops
    add_heading(doc, "15. Summary of All Loops", level=1)
    add_paragraph(doc, "LOOP 1a: over downloaded_emails/*.json files", style="List Number")
    add_paragraph(doc, "LOOP 1b: over segments inside each JSON file", style="List Number")
    add_paragraph(doc, "LOOP 1c: over articles/*.txt files", style="List Number")
    add_paragraph(doc, "LOOP 2: over captured articles", style="List Number")
    add_paragraph(doc, "LOOP 3: over companies (creates scoring futures)", style="List Number")
    add_paragraph(doc, "LOOP 4: over completed futures (collects results)", style="List Number")
    add_paragraph(doc, "LOOP 5: inside dual_article_score, two parallel LLM calls", style="List Number")
    add_paragraph(doc, "LOOP 6: over stocks when calculating rankings", style="List Number")
    add_paragraph(doc, "LOOP 7: over article columns when calculating rankings", style="List Number")

    # Glossary
    doc.add_page_break()
    add_heading(doc, "Glossary", level=1)

    glossary = [
        ("as_completed", "A function that yields futures as they finish, so results are processed in completion order rather than submission order."),
        ("Black-Scholes (naive)", "In this context, a simple formula combining direction and likelihood: direction × (likelihood ÷ 50)."),
        ("CSV matrix", "A table where rows are stocks and columns are articles, with JSON values in the cells."),
        ("Direction score", "The first LLM's answer: 1 (up), 0 (neutral), or -1 (down)."),
        ("Dual-LLM", "Using two separate LLM calls per stock — one for direction, one for likelihood — pinned to different endpoints."),
        ("Endpoint", "A specific Ollama server URL, e.g., http://192.168.1.250:11434."),
        ("Future", "An object representing a result that will be available later. Used to run LLM calls in parallel."),
        ("JSON", "JavaScript Object Notation. The cell format used in the dual-LLM matrix CSV."),
        ("Likelihood score", "The second LLM's answer: an integer 1–99 measuring how likely the article is to affect the stock."),
        ("Loop", "Code that repeats over a collection, such as for article in captured."),
        ("Matrix", "A two-dimensional data structure. Here, stocks × articles."),
        ("ThreadPoolExecutor", "A Python class that runs many tasks concurrently using a pool of threads."),
    ]

    for term, definition in glossary:
        p = doc.add_paragraph()
        run = p.add_run(f"{term}: ")
        run.bold = True
        p.add_run(definition)

    out_path = Path("Part Three - How an Article Flows Through the Dual-LLM Scorer.docx")
    doc.save(str(out_path))
    print(f"Saved: {out_path.resolve()}")


if __name__ == "__main__":
    main()
