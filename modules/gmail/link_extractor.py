"""
Link Extraction from Email Content

Extracts URLs from email messages and text content.
"""
from __future__ import annotations

import re
from email.message import EmailMessage
from typing import List, Set
from core.logger import get_logger

logger = get_logger(__name__)

# Regex patterns for URL detection
URL_PATTERN = r'https?://[^\s<>"\'`\)\]\}]+|www\.[^\s<>"\'`\)\]\}]+'


def extract_links_from_text(text: str) -> List[str]:
    """
    Extract all URLs from plain text.
    
    Args:
        text: Text to search for URLs
    
    Returns:
        List of unique URLs found
    """
    if not text:
        return []
    
    matches = re.findall(URL_PATTERN, text)
    
    # Remove duplicates while preserving order
    seen: Set[str] = set()
    unique = []
    for url in matches:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    
    logger.debug(f"Extracted {len(unique)} unique URLs from text ({len(matches)} raw matches)")
    return unique


def get_email_body_text(msg: EmailMessage) -> str:
    """
    Extract text content from email message.
    
    Tries to get plain text first, falls back to HTML stripped of tags.
    
    Args:
        msg: Email message object
    
    Returns:
        Extracted text content
    """
    text_parts = []
    
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition", ""))
            
            # Skip attachments
            if "attachment" in content_disposition:
                continue
            
            # Prefer plain text
            if content_type == "text/plain":
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        text = payload.decode('utf-8', errors='ignore')
                        text_parts.append(text)
                        break  # Got plain text, done
                except Exception:
                    pass
            
            # Fall back to HTML
            elif content_type == "text/html":
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        html = payload.decode('utf-8', errors='ignore')
                        # Simple HTML to text
                        text = re.sub(r'<[^>]+>', ' ', html)
                        text = re.sub(r'\s+', ' ', text)
                        text_parts.append(text)
                except Exception:
                    pass
    else:
        # Single part
        try:
            payload = msg.get_payload(decode=True)
            if payload:
                text = payload.decode('utf-8', errors='ignore')
                text_parts.append(text)
            else:
                text_parts.append(str(msg.get_payload()))
        except Exception:
            text_parts.append(str(msg.get_payload()))
    
    return "\n".join(text_parts)


def extract_links_from_email(msg: EmailMessage) -> List[str]:
    """
    Extract all links from an email message.
    
    Args:
        msg: Email message object
    
    Returns:
        List of unique URLs found in the email
    """
    text = get_email_body_text(msg)
    return extract_links_from_text(text)


def normalize_url(url: str) -> str:
    """
    Normalize URL for comparison.
    
    - Strip whitespace
    - Add https:// to www. links
    - Remove trailing slashes
    
    Args:
        url: Raw URL
    
    Returns:
        Normalized URL
    """
    url = url.strip()
    
    # Add protocol if missing
    if url.startswith('www.'):
        url = 'https://' + url
    
    # Remove trailing slash for comparison
    url = url.rstrip('/')
    
    return url


def deduplicate_links(urls: List[str]) -> List[str]:
    """
    Remove duplicate URLs (accounting for normalization).
    
    Args:
        urls: List of URLs
    
    Returns:
        Deduplicated list
    """
    seen: Set[str] = set()
    unique = []
    
    for url in urls:
        normalized = normalize_url(url)
        if normalized not in seen:
            seen.add(normalized)
            unique.append(url)  # Keep original form
    
    return unique
