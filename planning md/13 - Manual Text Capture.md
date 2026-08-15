# Manual Text Capture Workflow

**Date:** 2026-03-27  
**Status:** Ready to use  
**Purpose:** Capture article text via copy-paste instead of PDF creation

---

## Overview

Instead of creating PDFs, this workflow lets you:
1. Open link in Microsoft Edge
2. Copy article text (Ctrl+A, Ctrl+C)
3. Paste into PowerShell (right-click)
4. Text is automatically saved to `results/captured_articles.jsonl`

**Advantage:** Raw text is easier to process programmatically than PDFs.

---

## Why JSONL Format?

For thousands of links, **JSON Lines (JSONL)** is best:

| Format | Pros | Cons |
|--------|------|------|
| **JSONL** | Append-friendly, line-by-line processing, handles large text | Slightly verbose |
| CSV | Good for spreadsheets | Text escaping issues, column limits |
| JSON | Human-readable | Must load entire file, hard to append |
| Plain text | Simple | No metadata, hard to parse |

**Each line is a JSON object:**
```json
{"timestamp": "2026-03-27T10:30:00", "url": "...", "sender": "...", "subject": "...", "domain": "...", "word_count": 500, "char_count": 3500, "captured_text": "..."}
```

---

## Usage

### 1. Launch

```powershell
cd "C:\Users\Kevin\Documents\Coding\LMAgent"
python main.py
```

Select: `[2] Manual Text Capture (RECOMMENDED)`

### 2. Workflow for Each Link

```
======================================================================
  Link 1 of 10
======================================================================
  URL:     https://link.ciodive.com/...
  From:    CIO Dive <newsletter@divenewsletter.com>
  Subject: IT budget planning tips
  Domain:  link.ciodive.com
----------------------------------------------------------------------
  ✓ Opened in Microsoft Edge

  Browser opened. Copy the article text now (Ctrl+A, Ctrl+C)
  Then return here and paste it.

  Press:
    [Paste text + Ctrl+Z + Enter] to save
    s + Enter to skip
    q + Enter to quit
    e + Enter if paste failed (empty) - will retry this link

  > [RIGHT-CLICK → PASTE HERE]
```

### 3. Commands

| Key | Action |
|-----|--------|
| `Ctrl+V` (or right-click → Paste) | Paste copied text |
| `Ctrl+Z` then `Enter` | Signal end of multi-line paste |
| `s` + `Enter` | Skip this link |
| `q` + `Enter` | Quit (progress saved) |
| `e` + `Enter` | Retry this link (if paste failed) |

---

## How to Paste in PowerShell

1. **Copy the article text in Edge:**
   - Click in the article
   - Press `Ctrl+A` to select all
   - Press `Ctrl+C` to copy

2. **Return to PowerShell:**
   - Click on the PowerShell window
   - **Right-click** to paste (or press `Ctrl+V` if enabled)
   - The text appears after the `>` prompt

3. **Signal end of input:**
   - Press `Ctrl+Z` then `Enter` (Windows EOF marker)
   - Or just `Enter` if single line

---

## Output Files

| File | Purpose |
|------|---------|
| `results/captured_articles.jsonl` | All captured articles (one JSON per line) |
| `debugging/text_capture_processed_urls.txt` | Tracks which URLs you've done |
| `debugging/text_capture_event_log.csv` | Event log for debugging |

---

## Processing Captured Data Later

### Interactive Browser

```powershell
python read_captured_articles.py
```

Menu options:
- View statistics
- List articles
- View specific article
- Search articles
- Export to CSV

### Command Line

```powershell
# Show statistics
python read_captured_articles.py --stats

# List all articles
python read_captured_articles.py --list

# Search for keyword
python read_captured_articles.py --search "supply chain"

# View specific article
python read_captured_articles.py --view 5

# Export to CSV
python read_captured_articles.py --export csv
```

---

## Reading JSONL in Python

```python
import json

# Read line by line (memory efficient for large files)
with open('results/captured_articles.jsonl', 'r') as f:
    for line in f:
        article = json.loads(line)
        print(f"URL: {article['url']}")
        print(f"Words: {article['word_count']}")
        print(f"Text: {article['captured_text'][:200]}...")
        print()

# Load all into list (if file fits in memory)
articles = []
with open('results/captured_articles.jsonl', 'r') as f:
    articles = [json.loads(line) for line in f if line.strip()]
```

---

## Comparison: Text Capture vs PDF

| Feature | Text Capture | PDF |
|---------|--------------|-----|
| Speed | ⚡ Fast (copy-paste) | 🐢 Slow (print dialog) |
| Format | Raw text (processable) | Binary (needs OCR) |
| Quality | ⚠️ User-dependent | ✅ Exact replica |
| Storage | Small (~KB per article) | Larger (~MB per article) |
| Batch processing | ✅ Easy | ❌ Hard |
| Handles paywalls | ✅ Yes (you're in browser) | ✅ Yes |

**Recommendation:**
- Use **Text Capture** if you want to analyze/process the content later
- Use **PDF** if you want exact visual preservation

---

## Tips for Efficient Copying

1. **Select only article body:**
   - Avoid copying navigation, ads, footers
   - Look for `<article>` tag or main content area
   - Use Reader Mode (F9 in Edge) for clean text

2. **Keyboard shortcuts:**
   - `F9` - Toggle Reader Mode (clean, no ads)
   - `Ctrl+A` - Select all
   - `Ctrl+C` - Copy
   - `Alt+F4` - Close Edge tab

3. **Batch by source:**
   - Process all CIO Dive links together
   - Then Retail Dive, etc.
   - Easier to develop rhythm

4. **Take breaks:**
   - Press `q` to quit anytime
   - Progress is saved
   - Resume later

---

## Troubleshooting

### "Paste not working"

In PowerShell, try:
- Right-click on the window title bar → Edit → Paste
- Or enable Ctrl+V: Right-click title bar → Properties → Options → Enable Ctrl key shortcuts

### "Text appears empty"

The tool detects if you pasted less than 10 characters. Options:
- Press `e` + Enter to retry
- Or `y` when asked "Retry this link?"

### "Edge didn't open"

Check Edge is installed:
- `C:/Program Files/Microsoft/Edge/Application/msedge.exe`
- `C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`

### "No links found"

Run Gmail Downloader first:
```powershell
python main.py
# Select [1] Gmail Downloader
```

---

## Files

- `manual_text_capture.py` - Main capture script
- `read_captured_articles.py` - Read/process captured data
- `main.py` - Launcher menu (option 2)

---

## Next Steps

1. Run `python main.py` → Select `[2] Manual Text Capture`
2. Process 10 links to test workflow
3. Run `python read_captured_articles.py --stats` to verify
4. Build up your captured text database
5. Use `read_captured_articles.py --export csv` for analysis

---

## Status

✅ Working - Ready to use  
✅ JSONL format - Append-friendly for thousands of links  
✅ Progress tracking - Resumable  
✅ Event logging - Records all actions  
✅ Data reader - Interactive and CLI modes  
