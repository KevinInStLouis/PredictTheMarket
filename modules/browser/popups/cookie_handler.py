"""
Cookie Consent Popup Handler

Handles various cookie consent banners and GDPR notices.
"""
from __future__ import annotations

from typing import Optional
from selenium.webdriver.common.by import By

from .base import BasePopupHandler, PopupResult, PopupInfo
from core.logger import get_logger

logger = get_logger(__name__)


class CookieConsentHandler(BasePopupHandler):
    """
    Handles cookie consent banners.
    
    Common patterns:
    - "Accept All" / "Allow All" buttons
    - "I Understand" / "Got it" buttons  
    - "Accept Cookies" buttons
    - Cookie banner containers with close buttons
    """
    
    NAME = "cookie_consent"
    PRIORITY = 10  # High priority - check early
    POPUP_TYPE = "cookie_consent"
    
    # Common button texts (case insensitive)
    ACCEPT_BUTTON_TEXTS = [
        "accept all",
        "allow all",
        "accept cookies",
        "allow cookies",
        "i understand",
        "got it",
        "agree",
        "yes, accept",
        "consent",
        "ok",
    ]
    
    # Common banner/container selectors
    BANNER_SELECTORS = [
        # IDs
        "cookie-banner",
        "cookie-banner",
        "cookie-notice",
        "gdpr-banner",
        "consent-banner",
        "onetrust-banner-sdk",
        "CybotCookiebotDialog",
        # Classes (partial match)
        "[class*='cookie-banner']",
        "[class*='cookie-notice']",
        "[class*='gdpr']",
        "[class*='consent']",
        "[class*='cookie-consent']",
        "[aria-label*='cookie' i]",
    ]
    
    def can_handle(self, browser) -> Optional[PopupInfo]:
        """Check for cookie consent banner."""
        # Try to find by common button texts first
        for text in self.ACCEPT_BUTTON_TEXTS:
            # XPath to find buttons containing the text
            xpath = f"//button[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{text}')]"
            element = browser.find_element(By.XPATH, xpath, timeout=2)
            if element:
                logger.debug(f"Found cookie button with text: '{text}'")
                return PopupInfo(
                    handler_name=self.NAME,
                    popup_type=self.POPUP_TYPE,
                    description=f"Cookie consent button: '{text}'",
                    element=element
                )
        
        # Try to find by banner/container selectors
        for selector in self.BANNER_SELECTORS:
            try:
                if selector.startswith('['):
                    # CSS selector
                    element = browser.find_element(By.CSS_SELECTOR, selector, timeout=1)
                else:
                    # ID
                    element = browser.find_element(By.ID, selector, timeout=1)
                
                if element and element.is_displayed():
                    logger.debug(f"Found cookie banner with selector: {selector}")
                    return PopupInfo(
                        handler_name=self.NAME,
                        popup_type=self.POPUP_TYPE,
                        description=f"Cookie banner: {selector}",
                        element=element
                    )
            except Exception:
                continue
        
        return None
    
    def handle(self, browser, popup_info: PopupInfo) -> PopupResult:
        """Click accept button or close banner."""
        try:
            # If we found a specific button, click it
            if popup_info.element:
                if browser.click(popup_info.element):
                    logger.info("Clicked cookie consent button")
                    return PopupResult.HANDLED
            
            # Otherwise try to find an accept button within the banner
            for text in self.ACCEPT_BUTTON_TEXTS:
                xpath = f"//button[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{text}')]"
                button = browser.find_element(By.XPATH, xpath, timeout=2)
                if button and browser.click(button):
                    logger.info(f"Clicked cookie button: '{text}'")
                    return PopupResult.HANDLED
            
            # Try close button
            close_xpath = "//button[contains(@class, 'close') or contains(@aria-label, 'close')]"
            close_btn = browser.find_element(By.XPATH, close_xpath, timeout=1)
            if close_btn and browser.click(close_btn):
                logger.info("Clicked cookie banner close button")
                return PopupResult.HANDLED
            
            logger.warning("Found cookie banner but couldn't dismiss it")
            return PopupResult.FAILED
            
        except Exception as e:
            logger.error(f"Error handling cookie banner: {e}")
            return PopupResult.FAILED
