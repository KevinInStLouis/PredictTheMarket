"""
Extractor Chain

Tries multiple extractors in order of priority until one succeeds.
"""
from __future__ import annotations

from typing import List, Type, Optional

from .base import BaseExtractor, ExtractorResult
from .fallback_ext import FallbackExtractor
from core.logger import get_logger

logger = get_logger(__name__)


class ExtractorChain:
    """
    Chain of extractors tried in priority order.
    
    Usage:
        chain = ExtractorChain()
        result = chain.extract(html, url)
        
        if result:
            print(result.text)
            print(f"Used: {chain.last_extractor_used}")
    """
    
    def __init__(self, min_text_length: int = 500):
        """
        Initialize extractor chain with all available extractors.
        
        Args:
            min_text_length: Minimum text length to consider successful extraction
        """
        self.extractors: List[BaseExtractor] = []
        self.min_text_length = min_text_length
        self.last_extractor_used: Optional[str] = None
        
        # Auto-discover and register extractors
        self._register_default_extractors()
        
        logger.debug(f"ExtractorChain initialized with {len(self.extractors)} extractors")
    
    def _register_default_extractors(self):
        """Register all available extractors in priority order."""
        extractor_classes = []
        
        # Try to import optional extractors
        try:
            from .trafilatura_ext import TrafilaturaExtractor
            extractor_classes.append(TrafilaturaExtractor)
        except ImportError:
            logger.debug("Trafilatura not available")
        
        try:
            from .newspaper_ext import NewspaperExtractor
            extractor_classes.append(NewspaperExtractor)
        except ImportError:
            logger.debug("Newspaper3k not available")
        
        try:
            from .readability_ext import ReadabilityExtractor
            extractor_classes.append(ReadabilityExtractor)
        except ImportError:
            logger.debug("Readability-lxml not available")
        
        # Fallback always available
        extractor_classes.append(FallbackExtractor)
        
        # Instantiate and sort by priority
        self.extractors = [cls() for cls in extractor_classes]
        self.extractors.sort(key=lambda e: e.PRIORITY)
        
        logger.info(f"Registered extractors: {[e.NAME for e in self.extractors]}")
    
    def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
        """
        Try extractors until one succeeds.
        
        Args:
            html: Raw HTML content
            url: Source URL
        
        Returns:
            ExtractorResult if any extractor succeeds, None otherwise
        """
        logger.info(f"Starting extraction chain for: {url}")
        
        for extractor in self.extractors:
            try:
                logger.debug(f"Trying extractor: {extractor.NAME}")
                
                # Check if extractor can handle this
                if not extractor.can_extract(html, url):
                    logger.debug(f"  {extractor.NAME} skipped (can_extract=False)")
                    continue
                
                # Attempt extraction
                result = extractor.extract(html, url)
                
                if result and len(result.text) >= self.min_text_length:
                    logger.info(f"Extraction successful with {extractor.NAME}: "
                              f"{len(result.text)} chars")
                    self.last_extractor_used = extractor.NAME
                    return result
                elif result:
                    logger.debug(f"  {extractor.NAME} returned too short: "
                               f"{len(result.text)} chars")
                else:
                    logger.debug(f"  {extractor.NAME} returned None")
                    
            except Exception as e:
                logger.warning(f"Extractor {extractor.NAME} failed: {e}")
                continue
        
        logger.error("All extractors failed")
        return None
    
    def get_available_extractors(self) -> List[str]:
        """Get list of registered extractor names."""
        return [e.NAME for e in self.extractors]
