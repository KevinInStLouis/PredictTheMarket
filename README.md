# LMAgent - Stock Market Article Intelligence System

A modular system for collecting financial news from emails and web sources,
processing them into clean text for downstream stock analysis.

## Architecture

This project uses a **Modular Monolith** architecture:

```
LMAgent/
├── core/               # Infrastructure (state machine, logging, context)
├── modules/            # Business logic modules
│   ├── gmail/          # Gmail IMAP integration
│   ├── browser/        # Web automation with popup handling
│   ├── extractors/     # Content extraction (trafilatura, newspaper3k, etc.)
│   └── link_processor/ # Main workflow orchestrator
└── main.py             # CLI entry point
```

Each module is self-contained with its own README and clear interfaces.
Modules communicate through `core.ProcessingContext`, not direct calls.

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Gmail (for email downloading)

1. Enable 2-Step Verification in Google Account
2. Generate App Password: Google Account → Security → App passwords
3. Run: `python main.py gmail`

### 3. Process Links

```bash
# Process all unprocessed links
python main.py process

# Process with limits
python main.py process --max-links 50

# Show browser (for debugging)
python main.py process --max-links 10 --show-browser

# Full pipeline (gmail + process)
python main.py full --max-links 100
```

## Output Files

- `downloaded_emails/` - Saved email text files
- `gmail_hyperlinks.csv` - Extracted URLs from emails
- `data/processed_articles/` - Clean article text files
- `processed_links.csv` - Processing log with status
- `debugging/*.log` - Detailed debug logs

## Module Documentation

Each module has its own README:

- [`core/README.md`](core/README.md) - Infrastructure documentation
- [`modules/gmail/README.md`](modules/gmail/README.md) - Gmail integration
- [`modules/browser/README.md`](modules/browser/README.md) - Browser automation
- [`modules/extractors/README.md`](modules/extractors/README.md) - Content extraction
- [`modules/link_processor/README.md`](modules/link_processor/README.md) - Main workflow

## Development

### Running Tests

```bash
pip install -r requirements-dev.txt
pytest
```

### Adding a New Popup Handler

1. Create file in `modules/browser/popups/my_handler.py`
2. Extend `BasePopupHandler`
3. Implement `can_handle()` and `handle()`
4. Import in `modules/browser/popups/__init__.py`

See existing handlers for examples.

### Adding a New Extractor

1. Create file in `modules/extractors/my_extractor.py`
2. Extend `BaseExtractor`
3. Set `NAME` and `PRIORITY`
4. Implement `extract()`

The `ExtractorChain` will automatically pick it up.

## License

MIT License - See LICENSE file
