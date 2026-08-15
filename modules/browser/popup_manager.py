"""
Popup Manager

Coordinates multiple popup handlers to detect and dismiss various popups.
"""
from __future__ import annotations

import time
from typing import List, Type, Optional

from .popups.base import BasePopupHandler, PopupResult, PopupInfo
from .popups.cookie_handler import CookieConsentHandler
from .popups.newsletter_handler import NewsletterHandler
from .popups.paywall_handler import PaywallHandler

from core.logger import get_logger

logger = get_logger(__name__)

# Default handlers in priority order
DEFAULT_HANDLERS = [
    PaywallHandler,      # Check paywall first - if present, skip rest
    CookieConsentHandler,
    NewsletterHandler,
]


class PopupManager:
    """
    Manages popup detection and handling.
    
    Runs multiple handlers to detect popups, then uses the appropriate
    handler to dismiss them.
    
    Usage:
        with Browser() as browser:
            browser.load("https://example.com")
            
            popup_mgr = PopupManager(browser)
            results = popup_mgr.handle_all_popups()
            
            if popup_mgr.has_paywall():
                print("Paywalled - skipping")
            else:
                html = browser.get_page_source()
    """
    
    def __init__(self, browser, handlers: Optional[List[Type[BasePopupHandler]]] = None):
        """
        Initialize popup manager.
        
        Args:
            browser: Browser instance
            handlers: List of handler classes to use (default: all registered)
        """
        self.browser = browser
        
        # Instantiate handlers
        handler_classes = handlers or DEFAULT_HANDLERS
        self.handlers: List[BasePopupHandler] = [h() for h in handler_classes]
        
        # Sort by priority (lower number = higher priority)
        self.handlers.sort(key=lambda h: h.PRIORITY)
        
        # Track results
        self.results: List[tuple] = []  # (handler, popup_info, result)
        self.paywall_detected = False
        
        logger.debug(f"PopupManager initialized with {len(self.handlers)} handlers")
    
    def scan_for_popups(self) -> List[tuple[BasePopupHandler, PopupInfo]]:
        """
        Scan page for all popups without handling them.
        
        Returns:
            List of (handler, popup_info) tuples for detected popups
        """
        detected = []
        
        for handler in self.handlers:
            try:
                popup_info = handler.can_handle(self.browser)
                if popup_info:
                    detected.append((handler, popup_info))
                    logger.debug(f"Detected popup: {handler.NAME}")
            except Exception as e:
                logger.warning(f"Error in {handler.NAME}.can_handle(): {e}")
        
        return detected
    
    def handle_popup(self, handler: BasePopupHandler, popup_info: PopupInfo) -> PopupResult:
        """
        Handle a specific popup.
        
        Args:
            handler: Handler to use
            popup_info: Popup information from can_handle()
        
        Returns:
            PopupResult
        """
        logger.info(f"Handling popup with {handler.NAME}: {popup_info.description}")
        
        try:
            result = handler.handle(self.browser, popup_info)
            self.results.append((handler, popup_info, result))
            
            # Track paywall detection
            if handler.NAME == "paywall_detector" and result == PopupResult.HANDLED:
                self.paywall_detected = True
            
            if result == PopupResult.HANDLED:
                logger.info(f"Successfully handled popup: {handler.NAME}")
            elif result == PopupResult.FAILED:
                logger.warning(f"Failed to handle popup: {handler.NAME}")
            
            return result
            
        except Exception as e:
            logger.error(f"Error handling popup with {handler.NAME}: {e}")
            self.results.append((handler, popup_info, PopupResult.FAILED))
            return PopupResult.FAILED
    
    def handle_all_popups(self, max_rounds: int = 3) -> dict:
        """
        Handle all detected popups, with multiple rounds for nested popups.
        
        Args:
            max_rounds: Maximum detection rounds (some sites chain popups)
        
        Returns:
            Dict with results summary
        """
        logger.info(f"Starting popup handling (max {max_rounds} rounds)")
        
        total_handled = 0
        total_failed = 0
        
        for round_num in range(max_rounds):
            logger.debug(f"Popup detection round {round_num + 1}")
            
            # Scan for popups
            detected = self.scan_for_popups()
            
            if not detected:
                logger.debug("No popups detected")
                break
            
            # Handle each detected popup
            round_handled = 0
            for handler, popup_info in detected:
                result = self.handle_popup(handler, popup_info)
                
                if result == PopupResult.HANDLED:
                    round_handled += 1
                    total_handled += 1
                elif result == PopupResult.FAILED:
                    total_failed += 1
                
                # Brief pause after handling
                time.sleep(0.5)
            
            if round_handled == 0:
                # No progress this round, stop
                break
            
            # Wait for any animations/transitions
            time.sleep(1)
        
        summary = {
            'rounds': round_num + 1,
            'handled': total_handled,
            'failed': total_failed,
            'paywall_detected': self.paywall_detected,
        }
        
        logger.info(f"Popup handling complete: {summary}")
        return summary
    
    def has_paywall(self) -> bool:
        """Check if a paywall was detected."""
        return self.paywall_detected
    
    def get_results(self) -> List[tuple]:
        """Get all handling results."""
        return self.results.copy()
