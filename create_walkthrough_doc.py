"""
Create a Word document walkthrough of main.py for the LMAgent project.
"""
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH


def add_heading(doc, text, level=1):
    return doc.add_heading(text, level=level)


def add_paragraph(doc, text, style=None):
    p = doc.add_paragraph(text, style=style)
    return p


def add_code_block(doc, code):
    p = doc.add_paragraph()
    run = p.add_run(code)
    run.font.name = "Courier New"
    run.font.size = Pt(9)
    return p


def main():
    doc = Document()

    # Title
    title = doc.add_heading("Part One: How Your Python Program Works", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Introduction
    add_paragraph(
        doc,
        "This document walks through the LMAgent unified launcher (main.py), "
        "explaining what each menu option does and which function is called at each stage.",
    )

    # Section 1: Entry point
    add_heading(doc, "1. Entry Point", level=1)
    add_paragraph(doc, "The program starts at the bottom of main.py:")
    add_code_block(doc, 'if __name__ == "__main__":\n    main()')
    add_paragraph(
        doc,
        "main() is an infinite loop that prints the menu, reads your choice, and dispatches "
        "to the correct function. It exits when you press 0.",
    )
    add_code_block(
        doc,
        '''def main():
    while True:
        show_menu()
        choice = input("\\nSelect option: ").strip()
        if choice == "0":
            print("\\nGoodbye!")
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
            run_script("check_ollama.py")''',
    )

    # Section 2: Menu
    add_heading(doc, "2. The Menu", level=1)
    add_paragraph(doc, "show_menu() prints the banner and the available options. "
        "print_status() shows quick counts such as downloaded emails, captured articles, "
        "questions in the pool, and the latest score date.")

    # Section 3: Full pipeline
    add_heading(doc, "3. [1] Run Full Pipeline → run_full_pipeline()", level=1)
    add_paragraph(doc, "This is the end-to-end workflow. It runs four stages automatically:")
    add_paragraph(doc, "1. Download emails using gmail_downloader.py.", style="List Number")
    add_paragraph(doc, "2. Capture articles from the downloaded emails.", style="List Number")
    add_paragraph(doc, "3. Generate universal questions from captured articles.", style="List Number")
    add_paragraph(doc, "4. Run the stock scoring engine.", style="List Number")
    add_code_block(
        doc,
        '''def run_full_pipeline():
    # 1. Download
    from gmail_downloader import download_preset
    rc = download_preset(preset_name="deep-dive", limit=100)

    # 2. Capture articles
    queue = _collect_uncaptured_segments(json_dir)
    for batch in batches:
        for item in batch:
            _capture_one_segment(item)
        _save_captured_segments(batch)

    # 3. Generate questions
    captured = _collect_captured_articles(json_dir)
    for art in captured:
        suggestions = generate_universal_questions(...)

    # 4. Score
    run_scoring_engine()''',
    )

    # Section 4: Download emails
    add_heading(doc, "4. [2] Download Emails → run_script()", level=1)
    add_paragraph(doc, "run_script() launches another Python script as a subprocess. "
        "For option 2, it runs gmail_downloader.py, which connects to Gmail over IMAP and "
        "saves emails as JSON files under downloaded_emails/.")
    add_code_block(
        doc,
        '''def run_script(name: str, *extra_args: str) -> bool:
    result = subprocess.run(
        [sys.executable, str(script), *extra_args],
        cwd=Path.cwd(),
        capture_output=False,
    )''',
    )

    # Section 5: Capture articles
    add_heading(doc, "5. [3] Capture Articles from Emails → run_capture_articles()", level=1)
    add_paragraph(doc, "This function automatically finds the next uncaptured article link across "
        "all downloaded emails, opens it in the browser, and prompts you to paste the article text.")
    add_paragraph(doc, "Key helpers:")
    add_paragraph(doc, "_find_next_uncaptured() scans every .json email file for segments that have a link but no full_text.", style="List Bullet")
    add_paragraph(doc, "_capture_one_segment() opens the browser and shows the paste dialog.", style="List Bullet")
    add_paragraph(doc, "Skip counts are tracked in link_skip_counts.json; any link skipped 5 times is auto-skipped in future runs.", style="List Bullet")
    add_paragraph(doc, "Paste dialog buttons:")
    add_paragraph(doc, "Continue (Ctrl+Enter) — save pasted text and move to next link.", style="List Bullet")
    add_paragraph(doc, "Skip (Ctrl+S) — mark link as skipped.", style="List Bullet")
    add_paragraph(doc, "Save & Quit (Ctrl+Q) — save current text and exit capture.", style="List Bullet")

    # Section 6: Auto article scoring
    add_heading(doc, "6. [4] Automatic Article-by-Article Stock Scoring → run_auto_article_scoring()", level=1)
    add_paragraph(doc, "For every captured article, this function scores every NYSE company by asking the LLM:")
    add_paragraph(doc, '"Based on this news, will [ticker] ([name]) stock go up, down, or neutral? Answer with only 1, 0, or -1."')
    add_code_block(
        doc,
        '''with ThreadPoolExecutor(max_workers=4) as executor:
    futures = {
        executor.submit(score_article_direction, headline, text, c.ticker, c.name): c
        for c in companies
    }
    for future in as_completed(futures):
        score = future.result()   # 1, 0, or -1''',
    )
    add_paragraph(doc, "It produces two CSVs in results/:")
    add_paragraph(doc, "auto_article_scores.csv — one row per article/ticker score.", style="List Bullet")
    add_paragraph(doc, "auto_article_scores_aggregated.csv — per-ticker totals ranked by total score.", style="List Bullet")

    # Section 7: Question Workshop
    add_heading(doc, "7. [5] Question Workshop → run_question_workshop()", level=1)
    add_paragraph(doc, "Manages the pool of questions that feed the scoring engine.")
    add_paragraph(doc, "View all questions", style="List Bullet")
    add_paragraph(doc, "Add new question (run_generate_questions) — copy-paste prompt for an external LLM", style="List Bullet")
    add_paragraph(doc, "Toggle active/inactive", style="List Bullet")
    add_paragraph(doc, "Remove a question", style="List Bullet")
    add_paragraph(doc, "Import suggested questions from News Analyzer", style="List Bullet")
    add_paragraph(doc, "The question pool is stored in questions.py and questions/questions.txt.")

    # Section 8: Stock scoring engine
    add_heading(doc, "8. [6] Run Stock Scoring Engine → run_scoring_engine()", level=1)
    add_paragraph(doc, "Launches scoring_engine.py. Before it runs, it asks whether to resume a previous run or start fresh:")
    add_paragraph(doc, "[r] Resume — continue from progress.json.", style="List Bullet")
    add_paragraph(doc, "[f] Fresh — delete progress.json, keep old DB entries.", style="List Bullet")
    add_paragraph(doc, "[F] Fresh + reset DB — delete progress and SQLite database.", style="List Bullet")
    add_paragraph(doc, "The scoring engine evaluates every active question against every NYSE company using the LLM and saves results to SQLite and CSVs.")

    # Section 9: Check Ollama
    add_heading(doc, "9. [7] Check Ollama Connection → run_script()", level=1)
    add_paragraph(doc, "Runs check_ollama.py to verify connectivity to the configured Ollama endpoints.")

    # Section 10: Data flow
    add_heading(doc, "10. Summary Data Flow", level=1)
    add_paragraph(doc, "[2] Download Emails → downloaded_emails/*.json")
    add_paragraph(doc, "[3] Capture Articles → adds full_text to the same JSON files")
    add_paragraph(doc, "[4] Auto Article Scoring → results/auto_article_scores.csv + auto_article_scores_aggregated.csv")
    add_paragraph(doc, "[5] Question Workshop → questions.py / questions/questions.txt")
    add_paragraph(doc, "[6] Stock Scoring Engine → results/nyse_scores.sqlite3 + nyse_scores.csv + nyse_reasoning.csv")

    # Glossary
    doc.add_page_break()
    add_heading(doc, "Glossary of Python Terms, Programs, and Concepts", level=1)

    glossary = [
        ("API", "Application Programming Interface. A set of rules that lets one program talk to another. Here, the Ollama API is used to send prompts to the LLM."),
        ("Boolean", "A data type that is either True or False. Used for flags such as has_full_text."),
        ("CSV", "Comma-Separated Values. A plain-text file format for tables. The program uses CSVs to export scores so they can be opened in Excel."),
        ("Dataclass", "A Python decorator (@dataclass) that automatically generates __init__ and other methods for classes that mainly store data, such as Company and Question."),
        ("Dictionary", "A Python data structure that stores key-value pairs, written with curly braces: {'key': 'value'}. Used heavily for JSON-like data."),
        ("Function", "A reusable block of code that performs a specific task. For example, run_capture_articles() handles article capture."),
        ("Future", "An object returned by ThreadPoolExecutor representing a result that will be available later. as_completed() waits for futures as they finish."),
        ("Gmail IMAP", "Internet Message Access Protocol. The protocol gmail_downloader.py uses to fetch emails from Gmail."),
        ("JSON", "JavaScript Object Notation. A lightweight data format used to store downloaded emails and configuration."),
        ("LLM", "Large Language Model. The AI (running via Ollama) that answers scoring questions and generates article-based questions."),
        ("List", "An ordered collection of items in Python, written with square brackets: [1, 2, 3]."),
        ("Loop", "Code that repeats. main() uses a while loop, and for loops iterate over emails, links, companies, and questions."),
        ("Module", "A Python file that can be imported into another file. Examples: llm_client.py, company_loader.py."),
        ("None", "A special Python value meaning 'no value' or 'empty'. A skipped article returns None for its text."),
        ("Ollama", "A tool that runs LLMs locally. LMAgent sends prompts to Ollama endpoints on the local network."),
        ("Path", "From Python's pathlib module. Represents a file or directory path in an OS-independent way."),
        ("Prompt", "The text sent to the LLM. The program carefully engineers prompts to get consistent 1/0/-1 or Is-questions answers."),
        ("Return value", "The value a function sends back to its caller. score_article_direction returns 1, 0, or -1."),
        ("Set", "An unordered collection of unique items. Useful for tracking modified files without duplicates."),
        ("SQLite", "A lightweight disk-based database stored in a single file. The scoring engine uses it to store responses and totals."),
        ("String", "Text data in Python, written with quotes: 'hello'."),
        ("Subprocess", "A child process launched from Python. run_script() uses subprocess.run() to start helper scripts."),
        ("ThreadPoolExecutor", "A Python class that runs tasks in parallel using a pool of threads. Used to score many companies at once."),
        ("Ticker", "A short stock symbol such as AAPL or MSFT."),
        ("Tuple", "An ordered, immutable collection: (1, 2). text_paste_dialog returns a tuple of (text, action)."),
        ("Variable", "A named container for a value, such as captured = [] or score = 1."),
        ("Verdict", "The LLM's answer: Up, Down, or Neutral (mapped to +1, -1, or 0)."),
        ("WebBrowser module", "Python's built-in module for opening URLs in the default browser."),
    ]

    for term, definition in glossary:
        p = doc.add_paragraph()
        run = p.add_run(f"{term}: ")
        run.bold = True
        p.add_run(definition)

    # Save
    out_path = Path("Part One - How Your Python Program Works.docx")
    doc.save(str(out_path))
    print(f"Saved: {out_path.resolve()}")


if __name__ == "__main__":
    main()
