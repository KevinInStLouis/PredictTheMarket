"""
Browser Driver Wrapper

Simplified interface to Selenium WebDriver with sensible defaults
for content extraction tasks.
"""
from __future__ import annotations

import time
from typing import Optional, List
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
from webdriver_manager.chrome import ChromeDriverManager

from core.logger import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT = 30
DEFAULT_PAGE_LOAD_TIMEOUT = 30


class Browser:
    """
    High-level browser interface.
    
    Handles Chrome setup, navigation, and cleanup automatically.
    
    Usage:
        # Context manager (recommended)
        with Browser(headless=True) as browser:
            browser.load("https://example.com")
            html = browser.get_page_source()
        
        # Or manual management
        browser = Browser()
        browser.start()
        browser.load("https://example.com")
        browser.stop()
    """
    
    def __init__(
        self,
        headless: bool = True,
        timeout: int = DEFAULT_TIMEOUT,
        window_size: str = "1920,1080",
        user_agent: Optional[str] = None,
        disable_images: bool = True
    ):
        """
        Initialize browser configuration.
        
        Args:
            headless: Run without visible window?
            timeout: Default wait timeout in seconds
            window_size: Browser window dimensions
            user_agent: Custom user agent string
            disable_images: Don't load images (faster)
        """
        self.headless = headless
        self.timeout = timeout
        self.window_size = window_size
        self.user_agent = user_agent
        self.disable_images = disable_images
        
        self.driver: Optional[webdriver.Chrome] = None
        self.wait: Optional[WebDriverWait] = None
        
        logger.debug(f"Browser initialized (headless={headless})")
    
    def start(self) -> None:
        """Start the browser (creates WebDriver instance)."""
        if self.driver:
            logger.warning("Browser already started")
            return
        
        logger.info("Starting Chrome browser...")
        
        # Chrome options
        options = Options()
        
        if self.headless:
            options.add_argument("--headless=new")
        
        options.add_argument(f"--window-size={self.window_size}")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-extensions")
        
        if self.user_agent:
            options.add_argument(f"--user-agent={self.user_agent}")
        
        if self.disable_images:
            prefs = {"profile.managed_default_content_settings.images": 2}
            options.add_experimental_option("prefs", prefs)
        
        # Create driver
        try:
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)
            self.driver.set_page_load_timeout(DEFAULT_PAGE_LOAD_TIMEOUT)
            self.wait = WebDriverWait(self.driver, self.timeout)
            logger.info("Browser started successfully")
        except Exception as e:
            logger.error(f"Failed to start browser: {e}")
            if "cannot find Chrome binary" in str(e):
                raise RuntimeError(
                    "Chrome not found. Please install Google Chrome from https://www.google.com/chrome/"
                )
            raise
    
    def stop(self) -> None:
        """Stop the browser (quits WebDriver)."""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Browser stopped")
            except Exception as e:
                logger.warning(f"Error stopping browser: {e}")
            finally:
                self.driver = None
                self.wait = None
    
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensures browser stops."""
        self.stop()
    
    def load(self, url: str) -> bool:
        """
        Navigate to URL.
        
        Args:
            url: URL to load
        
        Returns:
            True if loaded successfully
        """
        if not self.driver:
            raise RuntimeError("Browser not started. Call start() or use context manager.")
        
        logger.info(f"Loading URL: {url}")
        
        try:
            self.driver.get(url)
            # Wait for body to be present
            self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            logger.debug(f"Page loaded: {self.driver.title}")
            return True
        except TimeoutException:
            logger.error(f"Timeout loading {url}")
            return False
        except Exception as e:
            logger.error(f"Error loading {url}: {e}")
            return False
    
    def get_page_source(self) -> str:
        """Get current page HTML source."""
        if not self.driver:
            raise RuntimeError("Browser not started")
        return self.driver.page_source
    
    def get_title(self) -> str:
        """Get current page title."""
        if not self.driver:
            raise RuntimeError("Browser not started")
        return self.driver.title
    
    def get_current_url(self) -> str:
        """Get current URL (after any redirects)."""
        if not self.driver:
            raise RuntimeError("Browser not started")
        return self.driver.current_url
    
    def find_element(self, by: By, value: str, timeout: Optional[int] = None):
        """
        Find element with explicit wait.
        
        Args:
            by: Locator strategy (By.ID, By.CSS_SELECTOR, etc.)
            value: Locator value
            timeout: Override default timeout
        
        Returns:
            WebElement if found, None otherwise
        """
        if not self.driver:
            raise RuntimeError("Browser not started")
        
        wait_time = timeout or self.timeout
        try:
            wait = WebDriverWait(self.driver, wait_time)
            return wait.until(EC.presence_of_element_located((by, value)))
        except TimeoutException:
            return None
    
    def find_elements(self, by: By, value: str) -> List:
        """
        Find all matching elements.
        
        Args:
            by: Locator strategy
            value: Locator value
        
        Returns:
            List of WebElements
        """
        if not self.driver:
            raise RuntimeError("Browser not started")
        return self.driver.find_elements(by, value)
    
    def click(self, element) -> bool:
        """
        Click an element safely.
        
        Args:
            element: WebElement to click
        
        Returns:
            True if click succeeded
        """
        try:
            # Scroll into view and click
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            time.sleep(0.5)  # Brief pause for scroll
            element.click()
            return True
        except Exception as e:
            logger.warning(f"Click failed: {e}")
            return False
    
    def execute_script(self, script: str, *args):
        """Execute JavaScript on the page."""
        if not self.driver:
            raise RuntimeError("Browser not started")
        return self.driver.execute_script(script, *args)
    
    def take_screenshot(self, path: Path) -> bool:
        """
        Save screenshot to file.
        
        Args:
            path: Where to save screenshot
        
        Returns:
            True if saved successfully
        """
        if not self.driver:
            raise RuntimeError("Browser not started")
        
        try:
            self.driver.save_screenshot(str(path))
            logger.debug(f"Screenshot saved: {path}")
            return True
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return False
    
    def scroll_to_bottom(self) -> None:
        """Scroll to bottom of page (for lazy-loaded content)."""
        if not self.driver:
            return
        
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1)
