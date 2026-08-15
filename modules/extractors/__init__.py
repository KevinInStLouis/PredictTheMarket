"""
Content Extractors Module

Extract clean article text from HTML using multiple strategies.

Main exports:
    - ExtractorChain: Tries multiple extractors in order
    - TrafilaturaExtractor: Best for news articles
    - NewspaperExtractor: Alternative extraction
    - ReadabilityExtractor: Mozilla's readability algorithm
    - FallbackExtractor: Simple HTML stripping

Usage:
    from modules.extractors import ExtractorChain
    
    chain = ExtractorChain()
    text = chain.extract(html, url="https://example.com/article")
    
    if text:
        print(f"Extracted {len(text)} characters")
        print(f"Used extractor: {chain.last_extractor_used}")
"""

from .base import ExtractorResult, BaseExtractor
from .chain import ExtractorChain

# Try to import optional extractors
try:
    from .trafilatura_ext import TrafilaturaExtractor
except ImportError:
    TrafilaturaExtractor = None

try:
    from .newspaper_ext import NewspaperExtractor
except ImportError:
    NewspaperExtractor = None

try:
    from .readability_ext import ReadabilityExtractor
except ImportError:
    ReadabilityExtractor = None

from .fallback_ext import FallbackExtractor

__all__ = [
    'ExtractorResult',
    'BaseExtractor',
    'ExtractorChain',
    'TrafilaturaExtractor',
    'NewspaperExtractor', 
    'ReadabilityExtractor',
    'FallbackExtractor',
]
