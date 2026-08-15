# Manual PDF Helper

**Date:** 2026-03-26  
**Purpose:** Open links in Microsoft Edge one at a time for manual PDF creation

---

## Overview

Instead of automated extraction, this tool helps you manually create PDFs from articles.

**Workflow:**
1. Script opens link in Microsoft Edge
2. You manually create PDF (Ctrl+P → Save as PDF)
3. Press Enter to continue to next link
4. Repeat until done

---

## Why Manual?

Some sites block automated extraction:
- CIO Dive links return 403 Forbidden
- Some sites have CAPTCHAs
- Paywalls block content

Manual PDF creation:
- ✅ Works on all sites
- ✅ You control quality
- ✅ Can handle paywalls/logins
- ✅ No 403 errors

---

## Usage

### 1. Run the Launcher

```powershell
cd "C:\Users\Kevin\Documents\Coding\LMAgent"
python main.py
```

### 2. Select Option 2

```
[2] Manual PDF Helper (RECOMMENDED)
    ↳ Opens links in Edge one at a time
    ↳ You create PDFs manually, then continue
```

### 3. Follow Prompts

```
How many to process? (Enter for all 5885): 10

Starting in 3 seconds...
Get ready to create PDFs!

======================================================================
  Link 1 of 10
======================================================================
  URL:     https://link.ciodive.com/...
  From:    CIO Dive <newsletter@divenewsletter.com>
  Subject: IT budget planning tips
  Domain:  link.ciodive.com
----------------------------------------------------------------------
  ✓ Opened in Microsoft Edge

  Browser opened. Create your PDF now.
  Then press Enter to continue (or 's' to skip, 'q' to quit)

  > [press Enter when done]
  ✓ Marked as complete.
```

---

## Commands

While running:

| Key | Action |
|-----|--------|
| `Enter` | Done with this link, go to next |
| `s` + `Enter` | Skip this link |
| `q` + `Enter` | Quit (save progress) |

---

## Creating PDFs in Edge

### Method 1: Print to PDF
1. Press `Ctrl+P`
2. Select "Save as PDF" as printer
3. Click Save
4. Choose location
5. Return to terminal, press Enter

### Method 2: Microsoft Print to PDF
1. Press `Ctrl+P`
2. Select "Microsoft Print to PDF"
3. Click Print
4. Choose filename and location
5. Return to terminal, press Enter

---

## Output Files

| File | Purpose |
|------|---------|
| `debugging/manual_processed_urls.txt` | Tracks which URLs you've done |
| `debugging/manual_event_log.csv` | Log of actions |

---

## Resumption

The tool remembers where you left off:

1. Run `python main.py`
2. Select `[2] Manual PDF Helper`
3. It skips already-processed URLs
4. Continue from where you stopped

---

## Tips

### Organizing Your PDFs

Create folders by source:
```
PDFs/
├── CIO_Dive/
├── Retail_Dive/
├── Supply_Chain_Dive/
└── Other/
```

### Naming Convention

When saving PDFs, use:
```
YYYY-MM-DD_Source_Title.pdf

Examples:
2026-03-26_CIODive_IT_Budget_Planning.pdf
2026-03-26_RetailDive_Store_Openings.pdf
```

### Speed Tips

1. **Use keyboard shortcuts:**
   - `Ctrl+P` → Print
   - `Tab` → Navigate to Save button
   - `Enter` → Save
   - `Alt+F4` → Close tab (returns to terminal)

2. **Batch by source:**
   - Process all CIO Dive links together
   - Then all Retail Dive links
   - Easier to organize

3. **Take breaks:**
   - Press `q` to quit anytime
   - Progress is saved
   - Resume later

---

## Comparison: Manual vs Auto

| Feature | Manual (Edge) | Auto (HTTP) |
|---------|---------------|-------------|
| Works on all sites | ✅ Yes | ❌ No (403 errors) |
| Handles paywalls | ✅ Yes | ❌ No |
| Speed | 🐢 Slow (1-2 min/link) | ⚡ Fast (5-10 sec/link) |
| Quality | ✅ High (you control it) | ⚠️ Varies |
| Can login first | ✅ Yes | ❌ No |
| Batch overnight | ❌ No | ✅ Yes |

---

## Recommended Workflow

For your 5,885 CIO Dive links:

1. **First pass - Manual PDF:**
   ```
   python main.py
   # Select [2] Manual PDF Helper
   # Process 50 links per day
   # Takes ~2-3 months for all
   ```

2. **Alternative - Hybrid:**
   ```
   # Try auto first on a batch
   python main.py
   # Select [3] Auto Link Processor
   # See success rate
   
   # If low success, switch to manual
   ```

3. **For important articles:**
   - Use Manual PDF Helper
   - Guarantees you get the content

---

## Troubleshooting

### "Microsoft Edge not found"

Edge not in standard location. Check:
- `C:/Program Files/Microsoft/Edge/Application/msedge.exe`
- `C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`

Or reinstall Edge.

### "No links extracted yet"

Run Gmail Downloader first:
```
python main.py
# Select [1] Gmail Downloader
```

### Edge opens but doesn't load URL

1. Check internet connection
2. Try refreshing Edge (`F5`)
3. URL might be expired/old

---

## Files

- `manual_pdf_helper.py` - Main script
- `main.py` - Launcher menu (option 2)

---

## Status

✅ Working - Ready to use  
✅ Edge detection - Finds Edge automatically  
✅ Progress tracking - Resumable  
✅ Event logging - Records actions  

---

## Next Steps

1. Run `python main.py`
2. Select `[2] Manual PDF Helper`
3. Start with 10 links to get comfortable
4. Increase batch size as you get faster
5. Organize PDFs into folders by source
