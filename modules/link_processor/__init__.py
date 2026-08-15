"""
Link Processor Module

Main workflow orchestrator that processes URLs from gmail_hyperlinks.csv.

Two modes available:
1. SimpleLinkProcessor - CLI-based using HTTP requests (recommended)
2. LinkProcessor - Browser-based using Selenium (requires Chrome)

Usage:
    from modules.link_processor import SimpleLinkProcessor
    
    processor = SimpleLinkProcessor()
    stats = processor.run_batch(max_links=50)
"""

from .simple_processor import SimpleLinkProcessor

# Browser-based processor (requires Chrome)
try:
    from .processor import LinkProcessor
except ImportError:
    LinkProcessor = None

from .event_logger import EventLogger

__all__ = [
    'SimpleLinkProcessor',
    'LinkProcessor',
    'EventLogger',
]
