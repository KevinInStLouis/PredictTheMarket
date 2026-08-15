"""
Trafilatura Extractor

Uses the trafilatura library - best-in-class for news article extraction.
"""
from __future__ import annotations

from typing import Optional

from .base import BaseExtractor, ExtractorResult
from core.logger import get_logger

logger = get_logger(__name__)


class TrafilaturaExtractor(BaseExtractor):
    """
    Extractor using trafilatura library.
    
    Trafilatura is specifically designed for news article extraction
    and typically produces the cleanest results.
    """
    
    NAME = "trafilatura"
    PRIORITY = 10  # High priority - try first
    
    def __init__(self):
        super().__init__()
        # Import here to fail gracefully if not installed
        import trafilatura
        self.trafilatura = trafilatura
        logger.debug("TrafilaturaExtractor initialized")
    
    def can_extract(self, html: str, url: str) -> bool:
        """Trafilatura can handle most HTML."""
        return len(html) > 100
    
    def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
        """
        Extract article using trafilatura.
        
        Args:
            html: Raw HTML
            url: Source URL
        
        Returns:
            ExtractorResult or None
        """
        try:
            # Extract with metadata
            result = self.trafilatura.extract(
                html,
                url=url,
                include_metadata=True,
                include_comments=False,
                include_tables=False,
                deduplicate=True,
            )
            
            if not result:
                logger.debug("Trafilatura returned no content")
                return None
            
            # Get metadata separately for more details
            metadata = self.trafilatura.extract_metadata(html)
            
            title = metadata.title if metadata else None
            author = metadata.author if metadata else None
            date = metadata.date if metadata else None
            
            return ExtractorResult(
                text=result,
                title=title,
                author=author,
                publish_date=date,
                extractor_name=self.NAME,
                confidence=0.95 if title else 0.8,
            )
            
        except Exception as e:
            logger.warning(f"Trafilatura extraction failed: {e}")
            return None
