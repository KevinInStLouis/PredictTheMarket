"""
Popup Handlers

Modular system for detecting and dismissing website popups.

Each handler is a class that extends BasePopupHandler and implements:
- can_handle(): Check if this popup is present
- handle(): Dismiss the popup

To add a new popup handler:
1. Create a new file in this directory
2. Extend BasePopupHandler
3. Implement can_handle() and handle()
4. Import it in popup_manager.py
"""

from .base import BasePopupHandler, PopupResult
from .cookie_handler import CookieConsentHandler
from .newsletter_handler import NewsletterHandler
from .paywall_handler import PaywallHandler

__all__ = [
    'BasePopupHandler',
    'PopupResult',
    'CookieConsentHandler',
    'NewsletterHandler',
    'PaywallHandler',
]
