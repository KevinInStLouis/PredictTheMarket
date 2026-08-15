"""
Newsletter Signup Popup Handler

Handles newsletter subscription modals and email capture forms.
"""
from __future__ import annotations

from typing import Optional
from selenium.webdriver.common.by import By

from .base import BasePopupHandler, PopupResult, PopupInfo
from core.logger import get_logger

logger = get_logger(__name__)


class NewsletterHandler(BasePopupHandler):
    """
    Handles newsletter signup popups.
    
    Detects:
    - "Subscribe to our newsletter" modals
    - Email input + subscribe button combinations
    - Floating signup boxes
    - Exit-intent popups
    """
    
    NAME = "newsletter"
    PRIORITY = 20
    POPUP_TYPE = "newsletter"
    
    # Keywords that indicate newsletter popup
    NEWSLETTER_KEYWORDS = [
        "subscribe",
        "newsletter",
        "sign up",
        "signup",
        "join our list",
        "get updates",
        "stay informed",
    ]
    
    # Close button patterns
    CLOSE_SELECTORS = [
        "button[aria-label*='close' i]",
        "button[aria-label*='dismiss' i]",
        "button.close",
        ".modal-close",
        "[class*='close-button']",
        "[class*='dismiss']",
        "svg[class*='close']",
        "button:has(svg)",
    ]
    
    def can_handle(self, browser) -> Optional[PopupInfo]:
        """Check for newsletter signup popup."""
        # Look for modals with newsletter keywords
        for keyword in self.NEWSLETTER_KEYWORDS:
            # Check for modal/dialog containing keyword
            xpath = f"""
                //div[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{keyword}') 
                      or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{keyword}')]
                [ancestor::div[contains(@class, 'modal') or contains(@class, 'popup') or contains(@class, 'dialog')]]
            """
            element = browser.find_element(By.XPATH, xpath, timeout=1)
            if element and element.is_displayed():
                logger.debug(f"Found newsletter popup with keyword: '{keyword}'")
                return PopupInfo(
                    handler_name=self.NAME,
                    popup_type=self.POPUP_TYPE,
                    description=f"Newsletter signup: '{keyword}'",
                    element=element
                )
        
        # Check for email input + subscribe button combination
        email_input = browser.find_element(
            By.XPATH, 
            "//input[@type='email' and ancestor::div[contains(@class, 'modal') or contains(@class, 'popup')]]",
            timeout=1
        )
        if email_input and email_input.is_displayed():
            logger.debug("Found email input in modal/popup")
            return PopupInfo(
                handler_name=self.NAME,
                popup_type=self.POPUP_TYPE,
                description="Email signup form in modal",
                element=email_input
            )
        
        return None
    
    def handle(self, browser, popup_info: PopupInfo) -> PopupResult:
        """Close newsletter popup."""
        try:
            # Try close buttons
            for selector in self.CLOSE_SELECTORS:
                try:
                    if selector.startswith('//'):
                        close_btn = browser.find_element(By.XPATH, selector, timeout=1)
                    else:
                        close_btn = browser.find_element(By.CSS_SELECTOR, selector, timeout=1)
                    
                    if close_btn and close_btn.is_displayed():
                        if browser.click(close_btn):
                            logger.info("Closed newsletter popup via close button")
                            return PopupResult.HANDLED
                except Exception:
                    continue
            
            # Try Escape key
            try:
                from selenium.webdriver.common.keys import Keys
                body = browser.find_element(By.TAG_NAME, "body")
                if body:
                    body.send_keys(Keys.ESCAPE)
                    logger.info("Dismissed popup with Escape key")
                    return PopupResult.HANDLED
            except Exception:
                pass
            
            # Try clicking outside the modal
            try:
                browser.execute_script("""
                    var modal = document.querySelector('[class*=\"modal\"], [class*=\"popup\"], [class*=\"dialog\"]');
                    if (modal) modal.remove();
                """)
                logger.info("Removed popup via JavaScript")
                return PopupResult.HANDLED
            except Exception as e:
                logger.warning(f"JS removal failed: {e}")
            
            logger.warning("Found newsletter popup but couldn't close it")
            return PopupResult.FAILED
            
        except Exception as e:
            logger.error(f"Error handling newsletter popup: {e}")
            return PopupResult.FAILED
