"""
Browser Module

Web browser automation using Selenium with modular popup handling.

Main exports:
    - Browser: Selenium WebDriver wrapper
    - PopupManager: Detects and handles various popups
    - BasePopupHandler: Abstract base for custom popup handlers

Usage:
    from modules.browser import Browser, PopupManager
    
    with Browser() as browser:
        browser.load("https://example.com")
        
        popup_mgr = PopupManager(browser)
        popup_mgr.handle_all_popups()
        
        html = browser.get_page_source()
"""

from .browser import Browser
from .popup_manager import PopupManager
from .popups.base import BasePopupHandler, PopupResult

__all__ = [
    'Browser',
    'PopupManager', 
    'BasePopupHandler',
    'PopupResult',
]
