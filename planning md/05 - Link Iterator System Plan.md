# Link Iterator System Plan

**Date Created:** 2026-03-26  
**Status:** In Progress  
**Purpose:** Iterate through gmail_hyperlinks.csv, extract article content, and log all events for debugging

---

## Overview

Create a robust link processing system that:
1. Reads `gmail_hyperlinks.csv` 
2. Iterates through each URL
3. Opens in browser, handles popups
4. Extracts article text
5. Saves to `results/` folder
6. Logs ALL events to `debugging/event_log.csv`

---

## Output Files

### 1. Extracted Articles
**Location:** `results/`
**Format:** `{timestamp}_{domain}_{title_snippet}.txt`

Contents:
```
URL: [original URL]
Source Email: [from gmail_hyperlinks.csv]
Subject: [from gmail_hyperlinks.csv]
Extracted At: [timestamp]
Processing Status: [success/failed/paywalled]
Events Encountered: [list of events]

[extracted article text]
```

### 2. Event Log (Debugging)
**Location:** `debugging/event_log.csv`
**Format:** CSV with columns:
- `timestamp` - When event occurred
- `url` - Which URL was being processed
- `event_type` - Type of event (see below)
- `event_description` - Human-readable description
- `event_data` - JSON with additional details
- `stage` - Which processing stage (loading, popup, extraction, etc.)
- `success` - Whether handling succeeded

**Event Types:**
- `page_load_started` - Browser beginning navigation
- `page_load_complete` - Page fully loaded
- `page_load_timeout` - Page took too long
- `page_load_error` - Error loading page
- `popup_detected` - Popup/banner detected
- `popup_handled` - Popup successfully dismissed
- `popup_failed` - Could not dismiss popup
- `paywall_detected` - Paywall/subscription gate found
- `captcha_detected` - CAPTCHA/"I'm not a robot" detected
- `extraction_started` - Beginning content extraction
- `extraction_success` - Successfully extracted content
- `extraction_failed` - Could not extract content
- `save_started` - Beginning to save file
- `save_complete` - File saved successfully
- `save_failed` - Could not save file
- `processing_complete` - URL processing finished
- `processing_failed` - URL processing failed
- `retry_attempt` - Retrying a failed operation

---

## System Components

### 1. EventLogger Class
```python
class EventLogger:
    def log_event(url, event_type, description, stage, data=None)
    def log_popup(url, popup_type, action_taken, success)
    def log_extraction(url, extractor_name, word_count, success)
    def log_error(url, error_message, stage)
```

### 2. LinkIterator Class
```python
class LinkIterator:
    def load_links() -> List[Dict]  # From gmail_hyperlinks.csv
    def process_link(link_data) -> Result
    def run_batch(max_links=None)
    def get_stats() -> Stats
```

### 3. BrowserController Class
```python
class BrowserController:
    def load_url(url) -> LoadResult
    def detect_popups() -> List[Popup]
    def handle_popup(popup) -> HandleResult
    def detect_captcha() -> bool
    def extract_content() -> str
```

---

## Processing Flow

```
FOR each link in gmail_hyperlinks.csv:
    1. LOG: processing_started
    
    2. Load URL
       LOG: page_load_started
       IF timeout: LOG: page_load_timeout
       IF error: LOG: page_load_error
       ELSE: LOG: page_load_complete
    
    3. Detect Popups
       FOR each popup detected:
           LOG: popup_detected (with type)
           IF CAPTCHA: LOG: captcha_detected, skip to next link
           Try to handle:
               IF success: LOG: popup_handled
               IF fail: LOG: popup_failed
    
    4. Detect Paywall
       IF paywall found: LOG: paywall_detected, skip to next link
    
    5. Extract Content
       LOG: extraction_started
       Try extractors in order:
           FOR each extractor:
               IF success: LOG: extraction_success (with word_count, extractor_name)
               IF fail: continue
       IF all fail: LOG: extraction_failed
    
    6. Save Result
       LOG: save_started
       IF success: LOG: save_complete (with file_path)
       IF fail: LOG: save_failed
    
    7. Finalize
       IF overall success: LOG: processing_complete
       IF overall fail: LOG: processing_failed
```

---

## CAPTCHA Detection

Look for:
- Text: "I'm not a robot", "Verify you're human", "CAPTCHA", "reCAPTCHA"
- Elements with id/class: `g-recaptcha`, `rc-anchor`, `captcha`
- Images with challenge text
- Input fields asking "What is 2+3?"

When detected:
- LOG: captcha_detected
- Save screenshot to `debugging/captchas/`
- Skip this URL (don't retry)
- Mark as "captcha_blocked" in results

---

## Resumption Strategy

Since this is a long-running process:

1. **Track processed URLs** in `debugging/processed_urls.txt`
   - One URL per line
   - Append after each successful/failed processing
   
2. **On restart:**
   - Read processed_urls.txt
   - Skip any URL in that list
   - Continue from where left off

3. **Partial results are saved** immediately after extraction
   - Even if later steps fail, we keep what we got

---

## Configuration

Create `link_iterator_config.yaml`:

```yaml
# Browser settings
browser:
  headless: true
  timeout: 30
  window_size: "1920,1080"
  user_agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

# Processing limits
limits:
  max_links_per_run: null  # null = all unprocessed
  min_article_length: 500
  max_retries: 2

# Detection settings
detection:
  captcha_keywords:
    - "i'm not a robot"
    - "verify you're human"
    - "captcha"
    - "recaptcha"
    - "prove you're human"
    - "security check"
  paywall_keywords:
    - "subscribe to read"
    - "sign in to continue"
    - "premium content"
    - "paywall"

# Output paths
paths:
  results: "results"
  debugging: "debugging"
  event_log: "debugging/event_log.csv"
  processed_urls: "debugging/processed_urls.txt"
```

---

## Testing Plan

1. **Small batch test:** 5 links with visible browser
2. **Event log verification:** Check all events recorded
3. **CAPTCHA detection test:** Find a CAPTCHA page, verify detection
4. **Paywall detection test:** Verify paywalls logged and skipped
5. **Resumption test:** Stop mid-batch, restart, verify continues
6. **Full batch:** Run all 8946 links (may take hours)

---

## Implementation Status

- [ ] EventLogger class
- [ ] LinkIterator class
- [ ] BrowserController class
- [ ] CAPTCHA detection
- [ ] Event logging throughout pipeline
- [ ] Results saving
- [ ] Resumption tracking
- [ ] Configuration file
- [ ] Integration with main.py menu
- [ ] Testing

---

## Notes for Future Context

**Current State:**
- gmail_hyperlinks.csv has 8,946 links
- No links processed yet
- System being built now

**Next Steps After Implementation:**
1. Run small test (5-10 links)
2. Review event_log.csv for issues
3. Adjust popup handlers if needed
4. Run medium test (100 links)
5. Run full batch

**Known Issues to Watch For:**
- CIO Dive links are tracking links (link.ciodive.com) - may redirect
- Some links may be expired/old
- Rate limiting on news sites
- Memory usage with large batches
