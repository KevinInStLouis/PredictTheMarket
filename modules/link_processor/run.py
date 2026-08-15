"""
Link Processor Runner

Command-line runner for the link processor module.
Called by main.py launcher.

Usage:
    python -m modules.link_processor.run [options]
    
Options:
    --max-links N       Process at most N links
    --timeout N         HTTP request timeout in seconds (default: 30)
    --delay N           Seconds between requests (default: 1.0)
    --browser           Use browser mode (requires Chrome)
"""
from __future__ import annotations

import sys
import argparse
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from core.logger import get_logger, mark_session_start

logger = get_logger("link_processor.run")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Process links from gmail_hyperlinks.csv and extract article content"
    )
    parser.add_argument(
        "--max-links", "-n",
        type=int,
        default=None,
        help="Maximum number of links to process (default: all unprocessed)"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="HTTP request timeout in seconds (default: 30)"
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Seconds to wait between requests (default: 1.0)"
    )
    parser.add_argument(
        "--min-length",
        type=int,
        default=500,
        help="Minimum article length in characters (default: 500)"
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Use browser mode with Selenium (requires Chrome)"
    )
    parser.add_argument(
        "--show-browser",
        action="store_true",
        help="Show browser window (browser mode only)"
    )
    
    args = parser.parse_args()
    
    mark_session_start(logger)
    logger.info(f"Starting link processor with args: {args}")
    
    # Choose processor
    if args.browser:
        # Browser mode (requires Chrome)
        logger.info("Using browser mode (Selenium)")
        from modules.link_processor import LinkProcessor
        processor = LinkProcessor(
            headless=not args.show_browser,
            timeout=args.timeout,
            min_text_length=args.min_length,
        )
    else:
        # CLI mode (HTTP requests)
        logger.info("Using CLI mode (HTTP requests)")
        from modules.link_processor import SimpleLinkProcessor
        processor = SimpleLinkProcessor(
            timeout=args.timeout,
            min_text_length=args.min_length,
            delay_between_requests=args.delay,
        )
    
    # Run batch
    stats = processor.run_batch(max_links=args.max_links)
    
    # Return exit code based on success rate
    if stats.total == 0:
        return 0
    
    success_rate = stats.success / stats.total * 100
    logger.info(f"Completed with {success_rate:.1f}% success rate")
    
    return 0 if success_rate >= 50 else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
