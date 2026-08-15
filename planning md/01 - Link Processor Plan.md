# Link Processor Plan

## Overview

Create a program (`link_processor.py`) that processes URLs saved by `gmail_downloader.py` from the `gmail_hyperlinks.csv` file. The program will:

1. Read the CSV of saved hyperlinks
2. Open each URL in a headless browser
3. Handle common popups (cookie consent, newsletter signups, age gates)
4. Extract the full article text
5. Save the extracted content as clean text files

---

## Why This Is Needed

The `gmail_downloader.py` saves email content, but emails often just contain links to full articles. This program bridges that gap by fetching the actual article content from those links.

---

## Components

### 1. CSV Reader Module
- Read `gmail_hyperlinks.csv`
- Parse columns: URL, Sender, Subject, Date, Source File, Extracted At
- Filter for unprocessed links (track progress)
- Support resuming interrupted runs

### 2. Browser Automation (Selenium + ChromeDriver)
- Use **Selenium WebDriver** with headless Chrome
- Configure Chrome options for:
  - Headless mode (no GUI)
  - Disable images (faster loading)
  - Set reasonable viewport
  - Handle SSL errors gracefully

### 3. Popup Handler
Common popups to detect and dismiss:

| Popup Type | Detection Strategy | Action |
|------------|-------------------|--------|
| Cookie consent | Button text: "Accept", "Allow", "Got it", "I understand" | Click accept or close |
| Newsletter signup | Input fields + "Subscribe" buttons | Close/escape |
| Paywall/Login | "Subscribe now", "Sign in" modals | Skip article, log URL |
| Age gate | Date picker or "I am 18+" | Click confirm |
| Notification request | "Allow notifications" browser prompt | Dismiss |
| GDPR banners | "Manage preferences", "Accept all" | Click minimal accept |

### 4. Article Extraction
Multiple strategies (try in order):

1. **trafilatura** (best for news articles) - extracts main content
2. **newspaper3k** - alternative article extractor
3. **Readability-lxml** - Mozilla's readability algorithm
4. **BeautifulSoup fallback** - extract all paragraph text

### 5. Content Cleaner
- Remove excess whitespace
- Remove ads/junk text patterns
- Normalize encoding to UTF-8
- Preserve article structure (headings, paragraphs)

### 6. Output Writer
- Save to `processed_articles/` folder
- Filename format: `{index:04d}_{date}_{domain}_{title_slug}.txt`
- Also append to `processed_links.csv` to track what's been done
- Log errors to `debugging/link_processor.log`

---

## File Structure

```
LMAgent/
├── gmail_hyperlinks.csv          # Input: links from gmail downloader
├── link_processor.py             # Main program
├── processed_articles/           # Output folder
│   ├── 0001_2025-03-25_bloomberg-fed-raises-rates.txt
│   ├── 0002_2025-03-25_reuters-tech-stocks-surge.txt
│   └── ...
├── processed_links.csv           # Tracker: which links processed
│   └── Columns: URL, Status, OutputFile, ProcessedAt, Error
├── debugging/
│   └── link_processor.log        # Debug logs
└── planning md/
    └── 01 - Link Processor Plan.md   # This file
```

---

## User Flow

```
1. User runs: python link_processor.py

2. Program checks for gmail_hyperlinks.csv
   └── If not found: error message

3. Program loads already-processed links (from processed_links.csv)
   └── Filters out already-done URLs

4. Program asks user:
   - How many links to process? (default: all unprocessed)
   - Skip paywalled sites? (yes/no)
   - Extract images too? (yes/no - future feature)

5. For each link:
   a. Log: "Processing [1/50]: https://..."
   b. Launch headless browser
   c. Load page with timeout (30s)
   d. Attempt popup dismissal (3 attempts)
   e. Extract article text
   f. If successful:
      - Save to processed_articles/
      - Mark as done in processed_links.csv
   g. If failed:
      - Log error
      - Mark as failed in processed_links.csv
      - Continue to next link

6. Summary report:
   - Total processed
   - Success count
   - Failed count (with reasons)
   - Output folder location
```

---

## Error Handling Strategy

| Error | Action |
|-------|--------|
| Timeout loading page | Retry 2x, then mark failed |
| Paywall detected | Skip, mark as "paywalled" |
| 404/403 error | Skip, mark as "unreachable" |
| Extraction fails | Try fallback extractors, then mark failed |
| Browser crash | Restart browser, resume from last |
| Keyboard interrupt | Save progress, graceful exit |

---

## Dependencies to Install

```bash
pip install selenium webdriver-manager trafilatura newspaper3k readability-lxml beautifulsoup4 lxml
```

Chrome browser must be installed (ChromeDriver will auto-download via webdriver-manager).

---

## Configuration Options

Create `link_processor_config.json`:

```json
{
  "headless": true,
  "load_timeout": 30,
  "popup_wait": 3,
  "max_retries": 2,
  "user_agent": "Mozilla/5.0 ...",
  "blocked_domains": ["facebook.com", "twitter.com"],
  "paywall_indicators": ["subscribe", "sign in to read", "premium content"],
  "min_article_length": 500
}
```

---

## Future Enhancements

1. **JavaScript rendering wait** - Wait for dynamic content to load
2. **Image extraction** - Download article images alongside text
3. **PDF handling** - Detect PDF links, download and OCR if needed
4. **Parallel processing** - Process multiple links concurrently
5. **Smart deduplication** - Skip URLs pointing to same article
6. **Content classification** - Tag articles by topic/sentiment
7. **RSS feed support** - Process RSS feeds in addition to CSV links

---

## Success Criteria

- [ ] Successfully processes 80%+ of non-paywalled links
- [ ] Handles top 5 common popup types automatically
- [ ] Resumes interrupted runs without re-processing
- [ ] Produces clean, readable text output
- [ ] Logs all actions for debugging
