"""
Readability Extractor

Uses Mozilla's readability algorithm via readability-lxml.
"""
from __future__ import annotations

from typing import Optional

from .base import BaseExtractor, ExtractorResult
from core.logger import get_logger

logger = get_logger(__name__)


class ReadabilityExtractor(BaseExtractor):
    """
    Extractor using Mozilla's readability algorithm.
    
    Good for general web pages, not just news.
    """
    
    NAME = "readability"
    PRIORITY = 30
    
    def __init__(self):
        super().__init__()
        from readability import Document
        self.Document = Document
        logger.debug("ReadabilityExtractor initialized")
    
    def can_extract(self, html: str, url: str) -> bool:
        """Can handle any HTML."""
        return len(html) > 100
    
    def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
        """
        Extract article using readability-lxml.
        
        Args:
            html: Raw HTML
            url: Source URL
        
        Returns:
            ExtractorResult or None
        """
        try:
            doc = self.Document(html)
            
            title = doc.title()
            summary = doc.summary()
            
            # Extract text from summary (it contains HTML)
            import re
            text = re.sub(r'<[^>]+>', ' ', summary)
            text = re.sub(r'\s+', ' ', text).strip()
            
            if not text or len(text) < 100:
                logger.debug("Readability returned too little content")
                return None
            
            return ExtractorResult(
                text=text,
                title=title,
                extractor_name=self.NAME,
                confidence=0.75,
            )
            
        except Exception as e:
            logger.warning(f"Readability extraction failed: {e}")
            return None
