"""
Base Popup Handler

Abstract base class for all popup handlers.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum, auto
from dataclasses import dataclass
from typing import Optional


class PopupResult(Enum):
    """Result of popup handling attempt."""
    HANDLED = auto()      # Popup was found and dismissed
    NOT_PRESENT = auto()  # This handler doesn't apply (no popup found)
    FAILED = auto()       # Popup found but couldn't dismiss


@dataclass
class PopupInfo:
    """Information about a detected popup."""
    handler_name: str
    popup_type: str
    description: str
    element: Optional[object] = None


class BasePopupHandler(ABC):
    """
    Abstract base class for popup handlers.
    
    To create a new popup handler:
    
    1. Create a new class extending BasePopupHandler
    2. Set NAME and PRIORITY class attributes
    3. Implement can_handle() to detect your popup
    4. Implement handle() to dismiss it
    
    Example:
        class AgeGateHandler(BasePopupHandler):
            NAME = "age_gate"
            PRIORITY = 50
            
            def can_handle(self, browser) -> Optional[PopupInfo]:
                # Look for age gate indicator
                element = browser.find_element(By.XPATH, "//div[contains(text(), '18+')]")
                if element:
                    return PopupInfo(self.NAME, "age_gate", "Age verification gate", element)
                return None
            
            def handle(self, browser, popup_info: PopupInfo) -> PopupResult:
                # Click the "Yes I'm 18" button
                button = browser.find_element(By.ID, "age-yes")
                if button and browser.click(button):
                    return PopupResult.HANDLED
                return PopupResult.FAILED
    """
    
    # Class attributes - override in subclasses
    NAME: str = "base"           # Unique handler name
    PRIORITY: int = 100          # Lower = checked first (0-1000)
    POPUP_TYPE: str = "unknown"  # Category of popup
    
    def __init__(self):
        """Initialize handler."""
        pass
    
    @abstractmethod
    def can_handle(self, browser) -> Optional[PopupInfo]:
        """
        Check if this handler can handle a popup on the current page.
        
        Args:
            browser: Browser instance
        
        Returns:
            PopupInfo if popup detected, None otherwise
        """
        pass
    
    @abstractmethod
    def handle(self, browser, popup_info: PopupInfo) -> PopupResult:
        """
        Attempt to dismiss the popup.
        
        Args:
            browser: Browser instance
            popup_info: Info about the popup from can_handle()
        
        Returns:
            PopupResult indicating outcome
        """
        pass
    
    def __repr__(self):
        return f"{self.__class__.__name__}(name='{self.NAME}', priority={self.PRIORITY})"
