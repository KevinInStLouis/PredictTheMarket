"""
Base Extractor Interface

Abstract base class for all content extractors.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class ExtractorResult:
    """Result of content extraction."""
    text: str
    title: Optional[str] = None
    author: Optional[str] = None
    publish_date: Optional[str] = None
    extractor_name: str = "unknown"
    confidence: float = 0.0  # 0-1 score of extraction quality


class BaseExtractor(ABC):
    """
    Abstract base class for content extractors.
    
    To create a new extractor:
    1. Extend BaseExtractor
    2. Set NAME class attribute
    3. Implement can_extract() and extract()
    
    Example:
        class MyExtractor(BaseExtractor):
            NAME = "my_extractor"
            
            def can_extract(self, html: str, url: str) -> bool:
                # Check if this extractor can handle the content
                return "specific-pattern" in html
            
            def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
                # Perform extraction
                text = do_extraction(html)
                if len(text) > 100:
                    return ExtractorResult(text=text, extractor_name=self.NAME)
                return None
    """
    
    NAME: str = "base"
    PRIORITY: int = 100  # Lower = tried first
    
    def __init__(self):
        """Initialize extractor."""
        pass
    
    @abstractmethod
    def can_extract(self, html: str, url: str) -> bool:
        """
        Check if this extractor can handle the given content.
        
        Args:
            html: Raw HTML content
            url: Source URL
        
        Returns:
            True if this extractor should be tried
        """
        pass
    
    @abstractmethod
    def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
        """
        Extract article text from HTML.
        
        Args:
            html: Raw HTML content
            url: Source URL (for context)
        
        Returns:
            ExtractorResult if successful, None otherwise
        """
        pass
    
    def __repr__(self):
        return f"{self.__class__.__name__}(name='{self.NAME}', priority={self.PRIORITY})"
