"""
Fallback Extractor

Simple HTML tag stripping as last resort.
"""
from __future__ import annotations

import re
from typing import Optional

from .base import BaseExtractor, ExtractorResult
from core.logger import get_logger

logger = get_logger(__name__)


class FallbackExtractor(BaseExtractor):
    """
    Simple fallback extractor that strips HTML tags.
    
    Used when all other extractors fail.
    """
    
    NAME = "fallback"
    PRIORITY = 100  # Lowest priority - last resort
    
    def can_extract(self, html: str, url: str) -> bool:
        """Can always try."""
        return True
    
    def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
        """
        Strip HTML tags and return text.
        
        Args:
            html: Raw HTML
            url: Source URL
        
        Returns:
            ExtractorResult or None
        """
        try:
            # Remove script and style content
            text = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', html, flags=re.DOTALL | re.IGNORECASE)
            
            # Remove all HTML tags
            text = re.sub(r'<[^>]+>', ' ', text)
            
            # Decode common HTML entities
            entities = {
                '&nbsp;': ' ',
                '&lt;': '<',
                '&gt;': '>',
                '&amp;': '&',
                '&quot;': '"',
                '&apos;': "'",
            }
            for entity, char in entities.items():
                text = text.replace(entity, char)
            
            # Normalize whitespace
            text = re.sub(r'\s+', ' ', text).strip()
            
            # Extract title
            title_match = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
            title = title_match.group(1).strip() if title_match else None
            
            if len(text) > 200:
                logger.info(f"Fallback extraction: {len(text)} chars")
                return ExtractorResult(
                    text=text,
                    title=title,
                    extractor_name=self.NAME,
                    confidence=0.5,  # Low confidence
                )
            
            logger.debug("Fallback extractor: too little content")
            return None
            
        except Exception as e:
            logger.error(f"Fallback extraction failed: {e}")
            return None
