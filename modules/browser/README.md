# Browser Module

Web browser automation using Selenium with modular popup handling.

## Components

### Browser

Simplified Selenium WebDriver wrapper.

```python
from modules.browser import Browser

# Context manager (recommended)
with Browser(headless=True) as browser:
    browser.load("https://example.com")
    html = browser.get_page_source()

# With options
with Browser(
    headless=False,           # Show browser window
    timeout=30,               # Page load timeout
    disable_images=True,      # Faster loading
) as browser:
    browser.load(url)
```

### PopupManager

Detects and handles common website popups automatically.

```python
from modules.browser import Browser, PopupManager

with Browser() as browser:
    browser.load("https://example.com")
    
    # Handle all popups
    popup_mgr = PopupManager(browser)
    results = popup_mgr.handle_all_popups()
    
    print(f"Handled {results['handled']} popups")
    
    # Check for paywall
    if popup_mgr.has_paywall():
        print("Content is paywalled")
    else:
        html = browser.get_page_source()
```

## Popup Handlers

The module includes handlers for:

| Handler | Detects | Action |
|---------|---------|--------|
| `CookieConsentHandler` | GDPR/cookie banners | Clicks "Accept" or close button |
| `NewsletterHandler` | Email signup modals | Closes modal or presses Escape |
| `PaywallHandler` | Subscription gates | Reports paywall (doesn't bypass) |

### Adding Custom Popup Handlers

Create a new file in `popups/`:

```python
# modules/browser/popups/my_handler.py
from .base import BasePopupHandler, PopupResult, PopupInfo

class MyPopupHandler(BasePopupHandler):
    NAME = "my_popup"
    PRIORITY = 25  # Lower = checked earlier
    
    def can_handle(self, browser) -> Optional[PopupInfo]:
        # Detect your popup
        element = browser.find_element(By.ID, "my-popup")
        if element:
            return PopupInfo(
                handler_name=self.NAME,
                popup_type="my_type",
                description="My popup detected",
                element=element
            )
        return None
    
    def handle(self, browser, popup_info: PopupInfo) -> PopupResult:
        # Dismiss the popup
        close_btn = browser.find_element(By.CLASS_NAME, "close")
        if browser.click(close_btn):
            return PopupResult.HANDLED
        return PopupResult.FAILED
```

Then import it in `popups/__init__.py`.

## Configuration

Default timeout: 30 seconds
Default window size: 1920x1080

Chrome is required. ChromeDriver is auto-downloaded by webdriver-manager.
