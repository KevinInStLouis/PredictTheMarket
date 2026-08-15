# Link Processor Module

Main workflow orchestrator that processes URLs from `gmail_hyperlinks.csv`.

## Overview

The Link Processor coordinates all other modules through a state machine:

```
IDLE → INITIALIZING → LOADING_URL → HANDLING_POPUPS → CHECKING_PAYWALL → 
EXTRACTING_CONTENT → SAVING_OUTPUT → COMPLETED/FAILED → CLEANUP
```

## Usage

### Basic Usage

```python
from modules.link_processor import LinkProcessor

processor = LinkProcessor()
stats = processor.run_batch(max_links=50)

print(f"Processed: {stats.total}")
print(f"Success: {stats.success} ({stats.success_rate:.1f}%)")
print(f"Paywalled: {stats.paywalled}")
```

### With Options

```python
processor = LinkProcessor(
    headless=False,          # Show browser (for debugging)
    timeout=45,              # Longer timeout for slow sites
    min_text_length=1000,    # Require longer articles
)
```

## State Machine

The processor uses a finite state machine defined in `states.py`:

| State | Purpose | Transitions |
|-------|---------|-------------|
| `IDLE` | Starting point | `start` → `INITIALIZING` |
| `INITIALIZING` | Setup browser, extractors | `ready` → `LOADING_URL` |
| `LOADING_URL` | Navigate to URL | `loaded` → `HANDLING_POPUPS` |
| `HANDLING_POPUPS` | Dismiss popups | `popups_done` → `CHECKING_PAYWALL` |
| `CHECKING_PAYWALL` | Detect paywalls | `no_paywall` → `EXTRACTING` |
| `EXTRACTING_CONTENT` | Extract article | `extracted` → `SAVING_OUTPUT` |
| `SAVING_OUTPUT` | Write to file | `saved` → `COMPLETED` |
| `COMPLETED/FAILED` | Final state | `cleanup` → `CLEANUP` |

## Input/Output

### Input

Reads from `gmail_hyperlinks.csv`:
```csv
URL,Sender,Subject,Date,Source File,Extracted At
https://www.bloomberg.com/...,Bloomberg,Market Update,2024-01-15,...
```

Skips URLs already in `processed_links.csv` (resumable).

### Output

1. **Article files** in `data/processed_articles/`:
   ```
   20240115_143022_bloomberg-fed-raises-rates.txt
   ```

2. **Processing log** in `processed_links.csv`:
   ```csv
   url,status,output_file,extractor,title,word_count,...
   ```

## Resumability

The processor tracks processed URLs in `processed_links.csv`. If interrupted:

1. Run again with same command
2. Already-processed URLs are skipped
3. Continues from where it left off

## Error Handling

| Error | Action |
|-------|--------|
| Timeout | Mark failed, continue to next |
| Paywall | Mark as paywalled, skip extraction |
| Extraction fails | Try all extractors, then mark failed |
| Browser crash | Log error, continue if possible |
| Keyboard interrupt | Save progress, graceful exit |

## Debug Logs

Detailed logs in `debugging/modules_link_processor.log`:
- State transitions
- Extraction attempts
- Error details with stack traces
