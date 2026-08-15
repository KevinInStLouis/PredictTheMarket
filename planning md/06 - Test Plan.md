# Test Plan - Link Processor

**Date:** 2026-03-26  
**Status:** Ready to test

---

## Prerequisites

### 1. Install Dependencies

```powershell
pip install selenium webdriver-manager trafilatura
```

### 2. Install Google Chrome

Selenium requires Chrome browser:
- Download from: https://www.google.com/chrome/
- Install with default settings

Or use Microsoft Edge (requires code modification - ask if needed)

---

## Test 1: Import Test

Verify all modules import correctly:

```powershell
cd "C:\Users\Kevin\Documents\Coding\LMAgent"
python -c "
import sys
sys.path.insert(0, '.')
from modules.link_processor import LinkProcessor, EventLogger
print('All imports OK')
"
```

**Expected:** No errors

---

## Test 2: Small Batch (5 links)

Run with just 5 links and visible browser:

```powershell
python main.py
```

Select:
- `[2] Link Processor`
- Max links: `5`
- Show browser: `yes`

**Expected outputs:**
- 5 files in `results/` folder
- `debugging/event_log.csv` with events logged
- `debugging/processed_urls.txt` with 5 URLs
- Console shows progress for each link

---

## Test 3: Verify Event Log

Check the event log was created:

```powershell
Get-Content debugging/event_log.csv | Select-Object -First 20
```

**Expected columns:**
- timestamp, url, event_type, event_description, stage, success, event_data

**Expected events:**
- page_load_started/complete
- popup_detected/handled
- extraction_started/success
- save_started/complete
- processing_complete

---

## Test 4: Resumption Test

Run again with same 5 links:

```powershell
python main.py
# Select [2] Link Processor
# Max links: 5
```

**Expected:** 
- Should skip already processed URLs
- Message: "Skipping X already processed"
- No duplicate files in results/

---

## Test 5: CAPTCHA Detection (if encountered)

If any link shows CAPTCHA:

**Expected:**
- Console shows: "✗ CAPTCHA BLOCKED"
- Event log shows: captcha_detected
- File saved with `_captcha_` in name
- URL marked as processed (skips on retry)

---

## Test 6: Full Run (headless)

Run larger batch without browser window:

```powershell
python main.py
# Select [2] Link Processor
# Max links: 100 (or blank for all)
# Show browser: no
```

---

## Output Locations

| File | Purpose |
|------|---------|
| `results/*.txt` | Extracted articles |
| `debugging/event_log.csv` | Detailed event log |
| `debugging/processed_urls.txt` | Resumption tracking |
| `debugging/processed_links.csv` | Results summary |
| `debugging/*.log` | Debug logs |

---

## Article File Format

Each file in `results/` contains:

```
================================================================================
LMAgent Article Extraction
================================================================================
URL: [original URL]
Source Email: [sender]
Email Subject: [subject]
Extracted At: [timestamp]
Processing Status: [success/captcha/paywall/failed]
Processing Time: [ms]

Events Encountered:
[popup1 (handled)]
[popup2 (failed)]
...

Title: [article title]
Extractor Used: [trafilatura/newspaper/etc]
Word Count: [N]
================================================================================

[article text]

================================================================================
END OF ARTICLE
================================================================================
```

---

## Known Limitations

1. **CIO Dive links** are tracking links - they redirect to actual articles
2. **Rate limiting** - Some sites may block rapid requests
3. **Memory** - Large batches use more RAM
4. **Time** - 8,946 links could take many hours

---

## Next Steps After Testing

1. Review `debugging/event_log.csv` for common issues
2. Add more popup handlers if needed
3. Adjust timeouts if pages load slowly
4. Run full batch overnight
