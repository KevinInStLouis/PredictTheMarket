"""
Newspaper3k Extractor

Alternative article extraction using newspaper3k library.
"""
from __future__ import annotations

from typing import Optional

from .base import BaseExtractor, ExtractorResult
from core.logger import get_logger

logger = get_logger(__name__)


class NewspaperExtractor(BaseExtractor):
    """
    Extractor using newspaper3k library.
    
    Good alternative when trafilatura fails.
    """
    
    NAME = "newspaper3k"
    PRIORITY = 20
    
    def __init__(self):
        super().__init__()
        from newspaper import Article
        self.Article = Article
        logger.debug("NewspaperExtractor initialized")
    
    def can_extract(self, html: str, url: str) -> bool:
        """Can handle most HTML."""
        return len(html) > 100
    
    def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
        """
        Extract article using newspaper3k.
        
        Args:
            html: Raw HTML
            url: Source URL
        
        Returns:
            ExtractorResult or None
        """
        try:
            # Create article from HTML
            article = self.Article(url)
            article.set_html(html)
            article.parse()
            
            if not article.text:
                logger.debug("Newspaper3k returned no text")
                return None
            
            return ExtractorResult(
                text=article.text,
                title=article.title,
                author=article.authors[0] if article.authors else None,
                publish_date=str(article.publish_date) if article.publish_date else None,
                extractor_name=self.NAME,
                confidence=0.85 if article.title else 0.7,
            )
            
        except Exception as e:
            logger.warning(f"Newspaper3k extraction failed: {e}")
            return None
