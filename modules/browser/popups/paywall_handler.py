"""
Paywall Detection Handler

Detects paywalls and subscription gates - doesn't try to bypass,
just marks the content as inaccessible.
"""
from __future__ import annotations

from typing import Optional
from selenium.webdriver.common.by import By

from .base import BasePopupHandler, PopupResult, PopupInfo
from core.logger import get_logger

logger = get_logger(__name__)


class PaywallHandler(BasePopupHandler):
    """
    Detects paywalls and subscription barriers.
    
    Unlike other handlers, this doesn't try to dismiss the popup - 
    it just detects it so the system can skip extraction.
    
    Paywall indicators:
    - "Subscribe to read more"
    - "Sign in to continue"
    - "Premium content"
    - Hard paywall overlays
    """
    
    NAME = "paywall_detector"
    PRIORITY = 5  # Check BEFORE other handlers
    POPUP_TYPE = "paywall"
    
    # Keywords indicating paywall
    PAYWALL_KEYWORDS = [
        "subscribe to read",
        "subscribe now",
        "sign in to read",
        "sign in to continue",
        "premium content",
        "premium article",
        "exclusive content",
        "member only",
        "subscribers only",
        "paywall",
        "upgrade to read",
        "create an account to read",
    ]
    
    # Known paywall service selectors
    PAYWALL_SERVICES = [
        "[class*='paywall']",
        "[class*='meter-modal']",
        "[class*='subscribe-wall']",
        "#gateway-content",  # NYT
        ".regwall",  # Various
        "[data-testid*='paywall']",
    ]
    
    def can_handle(self, browser) -> Optional[PopupInfo]:
        """Check for paywall presence."""
        # Check for paywall keywords in page
        page_text = browser.get_page_source().lower()
        
        for keyword in self.PAYWALL_KEYWORDS:
            if keyword in page_text:
                logger.info(f"Detected paywall keyword: '{keyword}'")
                return PopupInfo(
                    handler_name=self.NAME,
                    popup_type=self.POPUP_TYPE,
                    description=f"Paywall detected: '{keyword}'",
                    element=None
                )
        
        # Check for paywall service elements
        for selector in self.PAYWALL_SERVICES:
            element = browser.find_element(By.CSS_SELECTOR, selector, timeout=1)
            if element and element.is_displayed():
                logger.info(f"Detected paywall element: {selector}")
                return PopupInfo(
                    handler_name=self.NAME,
                    popup_type=self.POPUP_TYPE,
                    description=f"Paywall element: {selector}",
                    element=element
                )
        
        # Check for subscription CTAs overlaying content
        sub_buttons = browser.find_elements(
            By.XPATH,
            "//button[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'subscribe')]"
        )
        for btn in sub_buttons:
            if btn.is_displayed():
                # Check if it's in a modal/overlay
                parent = browser.execute_script("""
                    var el = arguments[0];
                    while (el && el.parentElement) {
                        el = el.parentElement;
                        if (getComputedStyle(el).position === 'fixed') return true;
                    }
                    return false;
                """, btn)
                
                if parent:
                    logger.info("Detected subscription modal overlay")
                    return PopupInfo(
                        handler_name=self.NAME,
                        popup_type=self.POPUP_TYPE,
                        description="Subscription modal overlay",
                        element=btn
                    )
        
        return None
    
    def handle(self, browser, popup_info: PopupInfo) -> PopupResult:
        """
        Paywall handler doesn't actually dismiss - it just reports.
        
        This is intentional - we don't try to bypass paywalls,
        we just mark the content as inaccessible.
        """
        logger.warning(f"Paywall detected: {popup_info.description}")
        # We return HANDLED because we successfully identified the situation
        # The caller should check for paywall and skip extraction
        return PopupResult.HANDLED
