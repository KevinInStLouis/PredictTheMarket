"""
Gmail Module

Handles Gmail IMAP connection, credential management, and email downloading.
Extracts hyperlinks from emails and saves them for downstream processing.

Main exports:
    - CredentialManager: Save/load Gmail credentials
    - ImapClient: Connect to Gmail and fetch emails
    - LinkExtractor: Extract URLs from email content
"""

from .credentials import CredentialManager
from .imap_client import ImapClient
from .link_extractor import extract_links_from_email, extract_links_from_text

__all__ = [
    'CredentialManager',
    'ImapClient',
    'extract_links_from_email',
    'extract_links_from_text',
]
