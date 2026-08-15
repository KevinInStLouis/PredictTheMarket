"""
Gmail Email Downloader

Downloads emails from specified senders/domains and saves them to a folder.
Also extracts all hyperlinks from emails and saves them to a CSV file.
Uses IMAP to connect to Gmail.

Requirements:
    - Gmail account with "App Password" enabled (required if 2FA is on)
    - If 2FA is not enabled, you may need to allow "Less secure app access"

Usage:
    python gmail_downloader.py

Setup App Password:
    1. Go to Google Account settings
    2. Security -> 2-Step Verification -> App passwords
    3. Generate app password for "Mail"

Output Files:
    - downloaded_emails/      : Folder containing saved email text files
    - gmail_hyperlinks.csv    : CSV file with all extracted hyperlinks
    - debugging/              : Debug log files
    - config.json             : Saved credentials (if you choose to save them)

SECURITY NOTE:
    If you choose to save credentials, they are stored in plain text in config.json.
    This is convenient but not secure. Only use this on a trusted, private computer.
"""
from __future__ import annotations

# =============================================================================
# STANDARD LIBRARY IMPORTS
# =============================================================================
import re
import csv
import imaplib
import email
import email.header
import sys
import logging
import json
from email.message import EmailMessage
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Tuple, Dict
import getpass
import argparse

from bs4 import BeautifulSoup, NavigableString

try:
    from dashboard import StatusWindow, file_summary
    _DASHBOARD_OK = True
except Exception:
    _DASHBOARD_OK = False


# =============================================================================
# DEBUGGING SETUP - Configure logging before anything else
# =============================================================================

def setup_debug_logging() -> logging.Logger:
    """
    Set up debug logging to a file in the debugging folder.
    
    Log file is named after this Python module (gmail_downloader.log).
    Logs include timestamps, log level, and the message.
    
    Returns:
        Logger instance configured for this module
    """
    # Get the name of this script (without .py extension) for the log filename
    script_name = Path(__file__).stem  # e.g., "gmail_downloader"
    
    # Create debugging folder if it doesn't exist
    debug_dir = Path("debugging")
    debug_dir.mkdir(parents=True, exist_ok=True)
    
    # Full path to the log file
    log_file = debug_dir / f"{script_name}.log"
    
    # Create logger instance for this module
    logger = logging.getLogger(script_name)
    logger.setLevel(logging.DEBUG)  # Capture all levels (DEBUG and up)
    
    # Prevent duplicate handlers if this function is called multiple times
    if not logger.handlers:
        # File handler - writes logs to file
        file_handler = logging.FileHandler(log_file, mode='a', encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        
        # Format: timestamp - logger name - level - message
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        
        # Also log the start of a new session
        logger.info("=" * 60)
        logger.info("NEW SESSION STARTED")
        logger.info(f"Log file: {log_file.absolute()}")
    
    return logger


# Initialize the logger immediately when module loads
logger = setup_debug_logging()


# =============================================================================
# CONFIGURATION - File paths and constants
# =============================================================================

# Directory where email text files will be saved
OUTPUT_DIR = Path("downloaded_emails")

# Path to the CSV file containing extracted hyperlinks
HYPERLINKS_CSV = Path("gmail_hyperlinks.csv")

# Path to the config file for saving credentials
CONFIG_FILE = Path("gmail_config.json")

# Gmail IMAP server settings (don't change unless using a different provider)
IMAP_SERVER = "imap.gmail.com"
IMAP_PORT = 993

# ---------------------------------------------------------------------------
# SENDER PROFILES — what to save per sender
# ---------------------------------------------------------------------------
# Each profile controls how emails from a given domain/sender are stored.
#   save_html      : keep raw HTML body
#   save_links     : extract and store hyperlinks
#   save_txt       : keep the old plain-text conversion (legacy)
#   resolve_links  : follow redirects to get final URLs (expensive)
# ---------------------------------------------------------------------------
SENDER_PROFILES: Dict[str, Dict[str, bool]] = {
    "bloomberg.com": {
        "save_html": True,
        "save_links": True,
        "save_txt": False,
        "resolve_links": False,
    },
    "divenewsletter.com": {
        "save_html": True,
        "save_links": True,
        "save_txt": False,
        "resolve_links": False,
    },
    "variety.com": {
        "save_html": True,
        "save_links": True,
        "save_txt": False,
        "resolve_links": False,
    },
    "breakingdefense.com": {
        "save_html": True,
        "save_links": True,
        "save_txt": False,
        "resolve_links": False,
    },
    "default": {
        "save_html": True,
        "save_links": True,
        "save_txt": False,
        "resolve_links": False,
    },
}


def _profile_for_sender(sender: str) -> Dict[str, bool]:
    """Return the sender profile that best matches this From address."""
    sender_lower = sender.lower()
    for domain, profile in SENDER_PROFILES.items():
        if domain == "default":
            continue
        if domain in sender_lower:
            return profile
    return SENDER_PROFILES["default"]


# ---------------------------------------------------------------------------
# PLACEHOLDER MODE — temporarily writing a stub file while we decide on
# the real output format.  Set to False to restore live Gmail IMAP downloads.
# ---------------------------------------------------------------------------
PLACEHOLDER_MODE = False
PLACEHOLDER_FILE = Path("downloaded_emails") / "placeholder_download.txt"

# =============================================================================
# PRESET SENDER COLLECTIONS — one-click domain bundles for quant workflows
# =============================================================================
PRESETS: Dict[str, List[str]] = {
    "deep-dive": [
        "@divenewsletter.com",   # Industry Dive newsletters (CIO Dive, Supply Chain Dive, etc.)
        "bloomberg.com",         # Bloomberg newsletters / alerts
        "variety.com",           # Variety media/industry coverage
        "breakingdefense.com",   # Breaking Defense (defense industry / gov contracting)
    ],
    "news": [
        "@divenewsletter.com",
        "bloomberg.com",
        "reuters.com",
        "wsj.com",
    ],
}



# =============================================================================
# CREDENTIAL MANAGEMENT - Save and load credentials between sessions
# =============================================================================

def load_saved_credentials() -> Optional[Dict[str, str]]:
    """
    Load saved credentials from config file if it exists.
    
    Returns:
        Dictionary with 'username' and 'password' if config exists, None otherwise
    """
    if not CONFIG_FILE.exists():
        logger.debug(f"Config file not found: {CONFIG_FILE}")
        return None
    
    try:
        logger.info(f"Loading credentials from: {CONFIG_FILE}")
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        # Validate required fields
        if 'username' in config and 'password' in config:
            logger.info(f"Loaded saved credentials for user: {config['username']}")
            return config
        else:
            logger.warning("Config file missing username or password field")
            return None
    except json.JSONDecodeError as e:
        logger.error(f"Config file is invalid JSON: {e}")
        return None
    except Exception as e:
        logger.error(f"Error reading config file: {e}")
        return None


def save_credentials(username: str, password: str) -> bool:
    """
    Save credentials to config file for future sessions.
    
    WARNING: Credentials are stored in plain text. Only use on trusted computers.
    
    Args:
        username: Gmail email address
        password: Gmail password or app password
    
    Returns:
        True if saved successfully, False otherwise
    """
    config = {
        'username': username,
        'password': password,
        'saved_at': datetime.now().isoformat()
    }
    
    try:
        logger.info(f"Saving credentials to: {CONFIG_FILE}")
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2)
        logger.info("Credentials saved successfully")
        return True
    except Exception as e:
        logger.error(f"Error saving credentials: {e}")
        return False


def delete_saved_credentials() -> bool:
    """
    Delete the saved credentials file.
    
    Returns:
        True if deleted or didn't exist, False if deletion failed
    """
    if CONFIG_FILE.exists():
        try:
            CONFIG_FILE.unlink()
            logger.info("Saved credentials deleted")
            return True
        except Exception as e:
            logger.error(f"Error deleting credentials: {e}")
            return False
    return True


def get_credentials() -> Tuple[Optional[str], Optional[str]]:
    """
    Get Gmail credentials from user, with option to use saved credentials.
    
    Flow:
    1. Check if saved credentials exist
    2. If yes, ask user if they want to use them
    3. If no or user declines, prompt for new credentials
    4. Ask if user wants to save the new credentials
    
    Returns:
        Tuple of (username, password) or (None, None) if cancelled
    """
    # Try to load saved credentials
    saved = load_saved_credentials()
    
    if saved:
        saved_user = saved['username']
        print(f"\nSaved credentials found for: {saved_user}")
        print("  [1] Use saved credentials")
        print("  [2] Enter new credentials")
        print("  [3] Delete saved credentials and enter new ones")
        
        choice = input("\nChoice (1-3): ").strip()
        logger.info(f"User credential choice: {choice}")
        
        if choice == '1':
            # Use saved credentials
            logger.info("Using saved credentials")
            return saved['username'], saved['password']
        
        elif choice == '3':
            # Delete saved and enter new
            if delete_saved_credentials():
                print("Saved credentials deleted.")
            else:
                print("Warning: Could not delete saved credentials.")
            # Fall through to enter new credentials
        
        # Choice 2 or invalid choice: enter new credentials
    
    # Prompt for new credentials
    print("\n" + "=" * 60)
    print("Enter your Gmail credentials:")
    print("(Use an App Password if you have 2FA enabled)")
    print("  -> Google Account -> Security -> App passwords")
    print("=" * 60)
    
    username = input("  Email: ").strip()
    password = getpass.getpass("  Password: ")
    
    if not username or not password:
        logger.error("Username or password is empty")
        print("\nError: Username and password are required.")
        return None, None
    
    logger.info(f"New credentials entered for user: {username}")
    
    # Ask if user wants to save these credentials
    print("\n" + "-" * 60)
    print("SECURITY WARNING:")
    print("  Credentials will be saved in plain text to config.json")
    print("  Only save if this is your private, trusted computer!")
    print("-" * 60)
    
    save_choice = input("\nSave credentials for next time? (yes/no): ").strip().lower()
    
    if save_choice in ('yes', 'y'):
        if save_credentials(username, password):
            print(f"[OK] Credentials saved to: {CONFIG_FILE}")
            print("  (Delete this file if you no longer want saved credentials)")
        else:
            print("[ERROR] Failed to save credentials")
    else:
        logger.info("User chose not to save credentials")
    
    return username, password


# =============================================================================
# HELPER FUNCTIONS - Text processing and file operations
# =============================================================================

def decode_header_value(value: str) -> str:
    """
    Decode a MIME-encoded email header (e.g. =?utf-8?B?Q2FuYWRh...?=).
    Returns plain Unicode string.
    """
    if not value:
        return ""
    try:
        parts = email.header.decode_header(value)
        decoded = []
        for part, charset in parts:
            if isinstance(part, bytes):
                decoded.append(part.decode(charset or 'utf-8', errors='ignore'))
            else:
                decoded.append(part)
        return "".join(decoded)
    except Exception:
        return value


def clean_filename(text: str) -> str:
    """
    Clean text to be safe for use as a filename.
    
    Args:
        text: The raw text to clean (could be sender name, subject, etc.)
    
    Returns:
        A sanitized string safe for use as a filename
    """
    logger.debug(f"Cleaning filename for text: {text[:50]}...")
    
    # Remove or replace invalid filename characters with underscore
    # Windows invalid chars: < > : " / \ | ? *
    text = re.sub(r'[<>:"/\\|?*]', '_', text)
    
    # Replace multiple spaces with single underscore
    text = re.sub(r'\s+', '_', text)
    
    # Limit filename length to avoid filesystem errors
    result = text[:100]
    logger.debug(f"Cleaned filename result: {result[:50]}...")
    return result


def extract_hyperlinks(text: str) -> List[str]:
    """
    Extract all URLs/hyperlinks from a text string.
    
    Args:
        text: The text to search for URLs (email body, HTML content, etc.)
    
    Returns:
        A list of unique URLs found in the text
    """
    logger.debug("Extracting hyperlinks from text...")
    
    # Regular expression pattern to match URLs
    # Matches http://, https://, and www. prefixes
    url_pattern = r'https?://[^\s<>"\'`\)\]\}]+|www\.[^\s<>"\'`\)\]\}]+'
    
    # Find all matches in the text
    matches = re.findall(url_pattern, text)
    logger.debug(f"Found {len(matches)} raw URL matches")
    
    # Remove duplicates while preserving order (using dict.fromkeys trick)
    unique_urls = list(dict.fromkeys(matches))
    logger.debug(f"After deduplication: {len(unique_urls)} unique URLs")
    
    return unique_urls


def _save_debug_html(html: str, prefix: str = "email") -> None:
    """Save raw HTML to debugging folder for inspection."""
    debug_dir = Path("debugging")
    debug_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = debug_dir / f"{prefix}_{timestamp}.html"
    filepath.write_text(html, encoding='utf-8')
    logger.debug(f"Saved debug HTML to: {filepath}")


def html_to_text(html: str, sender: str = "", save_debug: bool = False) -> str:
    """
    Convert HTML email content to clean, readable plain text.
    
    Preserves structure (headings, paragraphs, lists) and keeps
    hyperlink URLs inline so newsletter content is fully readable.
    
    Args:
        html: Raw HTML string from the email
        sender: Sender email (for logging context)
        save_debug: If True, save raw HTML to debugging folder
    
    Returns:
        Clean plain text representation
    """
    soup = BeautifulSoup(html, 'html.parser')
    
    if save_debug:
        _save_debug_html(html, prefix=f"html_{clean_filename(sender)[:30]}")
    
    # Log structural summary before we decompose anything
    headings = soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
    links = soup.find_all('a', href=True)
    images = soup.find_all('img')
    tables = soup.find_all('table')
    divs = soup.find_all('div')
    logger.debug(
        f"HTML structure: {len(headings)} headings, {len(links)} links, "
        f"{len(images)} images, {len(tables)} tables, {len(divs)} divs, "
        f"html_len={len(html)}"
    )
    
    # Log first few link texts + hrefs to diagnose anchor-wrapping issues
    for i, a in enumerate(links[:8]):
        href = a.get('href', '')[:80]
        text = a.get_text(strip=True)[:60]
        parent = a.parent.name if a.parent else 'none'
        # Detect if anchor wraps block children
        has_block_child = any(c.name in ('div', 'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table')
                              for c in a.children if hasattr(c, 'name'))
        logger.debug(
            f"  Link #{i}: parent=<{parent}> wraps_block={has_block_child} "
            f"text='{text}' href='{href}...'"
        )
    
    # Remove non-content tags that clutter output
    for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
        tag.decompose()
    
    # Tags that trigger a paragraph break when rendered as text
    BLOCK_TAGS = {
        'address', 'article', 'aside', 'blockquote', 'canvas', 'dd', 'div',
        'dl', 'dt', 'fieldset', 'figcaption', 'figure', 'footer', 'form',
        'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header', 'hr', 'li', 'main',
        'nav', 'ol', 'p', 'pre', 'section', 'table', 'tfoot',
        'ul', 'video', 'tr', 'td', 'th', 'tbody', 'thead', 'caption'
    }
    
    SKIP_TAGS = {'script', 'style', 'noscript', 'meta', 'head'}
    
    def walk(node) -> list:
        result = []
        for child in node.children:
            if isinstance(child, NavigableString):
                result.append(str(child))
            elif child.name in SKIP_TAGS:
                continue
            elif child.name == 'br':
                result.append('\n')
            elif child.name == 'a':
                href = child.get('href', '').strip()
                text_parts = walk(child)
                text = ''.join(text_parts).strip()
                if href and text:
                    result.append(f"{text} ({href})")
                elif text:
                    result.append(text)
                elif href:
                    result.append(href)
            elif child.name == 'img':
                alt = child.get('alt', '').strip()
                if alt:
                    result.append(f"[Image: {alt}]")
            elif child.name == 'hr':
                result.append('\n\n---\n\n')
            elif child.name in BLOCK_TAGS:
                block_parts = walk(child)
                block = ''.join(block_parts).strip()
                if block:
                    if child.name in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
                        result.append(f"\n\n{block}\n{'=' * len(block)}\n\n")
                    elif child.name == 'li':
                        result.append(f"\n  • {block}\n")
                    else:
                        result.append(f"\n\n{block}\n\n")
            else:
                # Inline element (span, strong, em, etc.)
                result.extend(walk(child))
        return result
    
    text = ''.join(walk(soup))
    
    # Post-processing
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&quot;', '"', text)
    text = re.sub(r'&#\d+;', ' ', text)       # numeric entities
    text = re.sub(r'&\w+;', ' ', text)        # other named entities
    text = re.sub(r'[ \t]+', ' ', text)       # collapse horizontal space
    text = re.sub(r'\n{3,}', '\n\n', text)    # max two consecutive newlines
    text = text.strip()
    
    logger.debug(f"html_to_text: input={len(html)} chars -> output={len(text)} chars")
    return text


def get_email_body(msg: EmailMessage, sender: str = "") -> Tuple[str, str, str]:
    """
    Extract plain text body, raw content (for link extraction), and raw HTML
    from an email.
    
    For newsletter-style emails the HTML part usually contains the readable
    headlines, article snippets and inline links, while the plain-text part is
    often just a skeleton.  We therefore:
      * collect **both** plain text and HTML from every part,
      * convert HTML to clean text with ``html_to_text``,
      * prefer the HTML-derived body when it is substantially richer,
      * also return the raw HTML so callers can save it directly.
    
    Args:
        msg: The email message object
        sender: Sender string (for logging context)
    
    Returns:
        Tuple of (plain_text_body, raw_content_for_link_extraction, raw_html)
        - plain_text_body: Clean text for saving to file
        - raw_content_for_link_extraction: Original content with all URLs intact
        - raw_html: The original HTML part (empty if none)
    """
    logger.debug(f"Extracting email body content for: {sender[:60]}")
    
    plain_text = ""     # Best plain-text part found
    html_content = ""   # Best HTML part found
    raw_content = ""    # Everything decoded, for link extraction
    
    # Check if email has multiple parts (text, HTML, attachments)
    if msg.is_multipart():
        logger.debug("Email is multipart, walking through parts...")
        
        # Walk through each part of the email
        for part in msg.walk():
            content_type = part.get_content_type()
            logger.debug(f"Found part with content type: {content_type}")
            
            # Get content disposition to check if it's an attachment
            content_disposition = str(part.get("Content-Disposition", ""))
            
            # Skip attachments - we only want body content
            if "attachment" in content_disposition:
                logger.debug("  -> Skipping attachment")
                continue
            
            # Handle plain text parts
            if content_type == "text/plain":
                try:
                    decoded = part.get_payload(decode=True)
                    if decoded:
                        text_content = decoded.decode('utf-8', errors='ignore')
                        plain_text = text_content
                        raw_content += text_content + "\n"
                        logger.debug(f"  -> Extracted plain text: {len(text_content)} chars")
                except Exception as e:
                    logger.warning(f"  -> Failed to decode plain text: {e}")
                    pass
            
            # Handle HTML parts
            elif content_type == "text/html":
                try:
                    decoded = part.get_payload(decode=True)
                    if decoded:
                        html_part = decoded.decode('utf-8', errors='ignore')
                        html_content = html_part
                        raw_content += html_part + "\n"
                        logger.debug(f"  -> Extracted HTML: {len(html_part)} chars")
                except Exception as e:
                    logger.warning(f"  -> Failed to decode HTML: {e}")
                    pass
    else:
        logger.debug("Email is single part")
        try:
            decoded = msg.get_payload(decode=True)
            if decoded:
                content = decoded.decode('utf-8', errors='ignore')
                raw_content = content
                # Guess whether this single part is HTML
                if content.strip().startswith('<'):
                    html_content = content
                else:
                    plain_text = content
                logger.debug(f"Extracted single part: {len(content)} chars")
            else:
                content = str(msg.get_payload())
                raw_content = content
                plain_text = content
        except Exception as e:
            logger.warning(f"Failed to decode single part: {e}")
            content = str(msg.get_payload())
            raw_content = content
            plain_text = content
    
    # ------------------------------------------------------------------
    # Decide which source to use for the saved body
    # ------------------------------------------------------------------
    body = ""
    
    # Log preview of plain text for comparison
    plain_preview = plain_text.strip()[:200].replace('\n', ' | ')
    logger.debug(f"PLAIN preview: '{plain_preview}'")
    
    # Save debug HTML for known newsletter domains so we can inspect the raw markup
    is_newsletter = any(domain in sender.lower() for domain in
                        ['breakingdefense', 'divenewsletter', 'bloomberg',
                         'variety', 'ciodive', 'supplychaindive'])
    
    if html_content:
        html_body = html_to_text(html_content, sender=sender, save_debug=is_newsletter)
        html_preview = html_body.strip()[:200].replace('\n', ' | ')
        logger.debug(f"HTML  preview: '{html_preview}'")
        
        # Heuristic: if the HTML-derived text is significantly longer than
        # the plain text, the email is almost certainly a newsletter whose
        # real content lives in HTML.  Use the converted HTML.
        html_len = len(html_body.strip())
        plain_len = len(plain_text.strip())
        
        if plain_len == 0 or html_len > plain_len * 1.2:
            body = html_body
            logger.info(
                f"CHOSE HTML body for {sender[:40]}: html={html_len} chars, "
                f"plain={plain_len} chars"
            )
        else:
            body = plain_text
            logger.info(
                f"CHOSE PLAIN body for {sender[:40]}: plain={plain_len} chars, "
                f"html={html_len} chars"
            )
    else:
        body = plain_text
        logger.info(f"No HTML found; using plain body ({len(body)} chars) for {sender[:40]}")
    
    return body, raw_content, html_content


def save_email(sender: str, subject: str, date: str, body: str, index: int) -> Path:
    """
    LEGACY: Save email content to a text file.
    Kept for backward compatibility; new code should use save_email_package().
    """
    logger.debug(f"Saving email (legacy .txt): sender={sender[:30]}, subject={subject[:30]}")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    sender_clean = clean_filename(sender)
    subject_clean = clean_filename(subject)
    date_clean = clean_filename(date)
    filename = f"{index:04d}_{date_clean}_{sender_clean}_{subject_clean}.txt"
    filepath = OUTPUT_DIR / filename
    content = f"""From: {sender}\nSubject: {subject}\nDate: {date}\n{'='*60}\n\n{body}\n"""
    filepath.write_text(content, encoding='utf-8')
    logger.info(f"Saved email to: {filepath}")
    return filepath


def save_email_package(
    index: int,
    sender: str,
    subject: str,
    date: str,
    html_body: str,
    links: List[str],
    profile: Dict[str, bool],
) -> dict:
    """
    Save an email according to its sender profile.
    
    By default saves:
      - {base}.html   : raw HTML body
      - {base}.json   : metadata + extracted links
    
    Returns a dict with paths to what was saved.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    sender_clean = clean_filename(sender)
    subject_clean = clean_filename(decode_header_value(subject))
    date_clean = clean_filename(date)
    base = f"{index:04d}_{date_clean}_{sender_clean}_{subject_clean}"

    saved = {"base": base, "paths": []}

    # 1. Raw HTML
    if profile.get("save_html", True) and html_body:
        html_path = OUTPUT_DIR / f"{base}.html"
        html_path.write_text(html_body, encoding='utf-8')
        saved["paths"].append(str(html_path))
        logger.info(f"Saved HTML to: {html_path}")

    # 2. Metadata + links JSON
    if profile.get("save_links", True):
        json_path = OUTPUT_DIR / f"{base}.json"
        data = {
            "index": index,
            "sender": sender,
            "subject": decode_header_value(subject),
            "subject_raw": subject,
            "date": date,
            "filename_base": base,
            "profile": {k: v for k, v in profile.items()},
            "links": links,
            "segments": [],
        }
        
        # Extract story segments from HTML if available
        if profile.get("save_html", True) and html_body:
            try:
                from email_segmenter import extract_segments_from_html
                segments = extract_segments_from_html(html_body, source=sender)
                data["segments"] = [
                    {
                        "headline": seg.headline,
                        "snippet": seg.snippet,
                        "link": seg.link,
                        "link_text": seg.link_text,
                        "links": seg.links,
                        "category": seg.category,
                        "has_full_text": seg.has_full_text,
                        "full_text": seg.full_text,
                    }
                    for seg in segments
                ]
                logger.info(f"Extracted {len(segments)} segments for {base}")
            except Exception as e:
                logger.warning(f"Segment extraction failed for {base}: {e}")
        
        json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        saved["paths"].append(str(json_path))
        logger.info(f"Saved metadata to: {json_path}")

    # 3. Legacy plain text (opt-in via profile)
    if profile.get("save_txt", False):
        # We no longer compute body text here; this branch is for legacy only.
        txt_path = OUTPUT_DIR / f"{base}.txt"
        saved["paths"].append(str(txt_path))

    return saved


def save_hyperlinks_to_csv(
    hyperlinks: List[Tuple[str, str, str, str, str]], 
    csv_path: Path
) -> None:
    """
    Save extracted hyperlinks to a CSV file.
    
    Args:
        hyperlinks: List of tuples (url, sender, subject, date, source_file)
        csv_path: Path to the CSV file to create/append
    
    Note:
        - If file exists, new links are appended
        - Duplicate URLs from the same sender are skipped
    """
    logger.info(f"Saving {len(hyperlinks)} hyperlinks to CSV: {csv_path}")
    
    # Track existing URLs to avoid duplicates
    existing_urls = set()
    
    # If file exists, read existing URLs to avoid duplicates
    if csv_path.exists():
        logger.debug("CSV exists, reading existing URLs...")
        try:
            with open(csv_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f)
                next(reader, None)  # Skip header row
                for row in reader:
                    # Create a unique key from URL + sender
                    if len(row) >= 2:
                        existing_urls.add((row[0], row[1]))
            logger.debug(f"Found {len(existing_urls)} existing URL+sender pairs")
        except Exception as e:
            logger.warning(f"Could not read existing CSV: {e}")
            pass
    
    # Open file in append mode (or create if doesn't exist)
    # 'a' = append mode, '+' = create if doesn't exist
    mode = 'a' if csv_path.exists() else 'w'
    logger.debug(f"Opening CSV in mode: {mode}")
    
    with open(csv_path, mode, newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Write header only if creating new file
        if mode == 'w':
            writer.writerow([
                'URL',                    # The actual hyperlink
                'Sender',                 # Who sent the email
                'Subject',                # Email subject line
                'Date',                   # When email was sent
                'Source File',            # Filename of saved email
                'Extracted At'            # When we extracted this link
            ])
            logger.debug("Wrote CSV header")
        
        # Write each hyperlink that isn't already in the file
        new_count = 0
        for url, sender, subject, date, source_file in hyperlinks:
            # Skip duplicates (same URL from same sender)
            if (url, sender) not in existing_urls:
                writer.writerow([
                    url,
                    sender,
                    subject,
                    date,
                    source_file,
                    datetime.now().isoformat()
                ])
                existing_urls.add((url, sender))
                new_count += 1
    
    logger.info(f"Wrote {new_count} new hyperlinks to CSV")


# =============================================================================
# GMAIL IMAP FUNCTIONS - Connection and email retrieval
# =============================================================================

def connect_to_gmail(username: str, password: str) -> imaplib.IMAP4_SSL:
    """
    Connect and login to Gmail IMAP server.
    
    Args:
        username: Gmail email address
        password: Gmail password or App Password
    
    Returns:
        Connected IMAP4_SSL object
    
    Raises:
        imaplib.IMAP4.error: If login fails
    """
    logger.info(f"Connecting to IMAP server: {IMAP_SERVER}:{IMAP_PORT}")
    print(f"Connecting to {IMAP_SERVER}...")
    
    try:
        # Create SSL connection to IMAP server
        mail = imaplib.IMAP4_SSL(IMAP_SERVER, IMAP_PORT)
        logger.debug("SSL connection established")
        
        # Login with credentials
        mail.login(username, password)
        logger.info(f"Login successful for user: {username}")
        
        print("[OK] Login successful")
        return mail
    except imaplib.IMAP4.error as e:
        logger.error(f"IMAP login failed: {e}")
        raise
    except Exception as e:
        logger.error(f"Connection error: {e}")
        raise


def search_emails_from_senders(
    mail: imaplib.IMAP4_SSL, 
    senders: List[str], 
    limit: int = 100
) -> List[str]:
    """
    Search for emails from specified senders or domains.
    
    Args:
        mail: Connected IMAP object
        senders: List of email addresses or domains to search for
                 - Full email: "user@example.com"
                 - Domain only: "@example.com" or "example.com"
        limit: Maximum number of emails to return (most recent)
    
    Returns:
        List of email IDs matching the criteria
    """
    logger.info(f"Searching for emails from {len(senders)} sender(s)")
    logger.debug(f"Sender filters: {senders}")
    
    # Select the inbox folder
    logger.debug("Selecting inbox...")
    mail.select("inbox")
    
    # This will hold all found email IDs
    email_ids = []
    
    # Process each sender/domain in the list
    for sender in senders:
        # Strip whitespace
        sender = sender.strip()
        
        if not sender:
            logger.debug("Skipping empty sender")
            continue
        
        print(f"\nSearching for emails from: {sender}")
        logger.info(f"Searching for sender: {sender}")
        
        # Check if this is a domain-level search
        # Domain searches start with @ or don't contain @ at all
        is_domain_search = sender.startswith('@') or '@' not in sender
        
        if is_domain_search:
            # Domain search: remove @ if present for consistency
            domain = sender[1:] if sender.startswith('@') else sender
            logger.debug(f"Detected domain search for: {domain}")
            
            # IMAP FROM search - try with domain
            search_criteria = f'FROM "@{domain}"'
            print(f"  (Domain search for: {domain})")
        else:
            # Full email address search
            search_criteria = f'FROM "{sender}"'
            logger.debug(f"Full email search: {sender}")
        
        # Execute the search
        logger.debug(f"IMAP search criteria: {search_criteria}")
        status, messages = mail.search(None, search_criteria)
        
        if status == "OK":
            # messages[0] is a space-separated string of email IDs
            ids = messages[0].split()
            logger.info(f"  Found {len(ids)} emails for {sender}")
            print(f"  Found {len(ids)} emails")
            email_ids.extend(ids)
        else:
            logger.warning(f"  Search failed with status: {status}")
            print(f"  Search failed with status: {status}")
    
    # Remove duplicate IDs (same email matching multiple criteria)
    # Convert to set and back to list, then sort numerically
    unique_ids = sorted(set(email_ids), key=lambda x: int(x))
    logger.info(f"Total unique emails found: {len(unique_ids)} (from {len(email_ids)} total matches)")
    
    # Apply limit - keep only the most recent emails
    if limit and len(unique_ids) > limit:
        logger.info(f"Limiting to most recent {limit} emails")
        print(f"\nLimiting to most recent {limit} emails (from {len(unique_ids)} total)")
        unique_ids = unique_ids[-limit:]
    
    return unique_ids


def download_emails(
    mail: imaplib.IMAP4_SSL, 
    email_ids: List[str]
) -> Tuple[int, List[Tuple[str, str, str, str, str]]]:
    """
    Download and save the specified emails.
    
    Args:
        mail: Connected IMAP object
        email_ids: List of email IDs to download
    
    Returns:
        Tuple of (downloaded_count, list_of_hyperlinks)
        - downloaded_count: Number of emails successfully saved
        - list_of_hyperlinks: List of tuples (url, sender, subject, date, source_file)
    """
    logger.info(f"Starting download of {len(email_ids)} emails")
    
    downloaded_count = 0      # Counter for successful downloads
    all_hyperlinks = []       # Will hold all extracted links
    
    print(f"\nDownloading {len(email_ids)} emails...")
    print("=" * 60)
    
    # Process each email
    for idx, email_id in enumerate(email_ids, 1):
        logger.debug(f"Processing email {idx}/{len(email_ids)} (ID: {email_id})")
        
        try:
            # Fetch the full email (RFC822 = complete message)
            logger.debug(f"Fetching email ID: {email_id}")
            status, msg_data = mail.fetch(email_id, "(RFC822)")
            
            if status != "OK":
                logger.warning(f"Failed to fetch email {email_id}: status={status}")
                print(f"  [{idx}/{len(email_ids)}] Failed to fetch email {email_id}")
                continue
            
            # Parse the raw email bytes into an email object
            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)
            logger.debug(f"Parsed email {email_id}, extracting headers...")
            
            # Extract email fields from headers
            sender = msg.get("From", "Unknown")
            subject = msg.get("Subject", "No Subject")
            date = msg.get("Date", datetime.now().isoformat())
            
            logger.debug(f"Email headers - From: {sender[:50]}, Subject: {subject[:50]}")
            
            # Determine sender profile
            profile = _profile_for_sender(sender)
            
            # Get plain text body, raw content for links, and raw HTML
            body, raw_content, html_content = get_email_body(msg, sender=sender)
            logger.debug(
                f"Body length: {len(body)} chars, "
                f"Raw content: {len(raw_content)} chars, "
                f"HTML content: {len(html_content)} chars"
            )
            
            # Extract hyperlinks from the raw email content
            links = extract_hyperlinks(raw_content)
            logger.debug(f"Extracted {len(links)} hyperlinks from email")
            
            # Save according to sender profile
            saved = save_email_package(
                index=idx,
                sender=sender,
                subject=subject,
                date=date,
                html_body=html_content,
                links=links,
                profile=profile,
            )
            downloaded_count += 1
            
            # Add each link to our collection with metadata
            for link in links:
                all_hyperlinks.append((
                    link,                           # The URL
                    sender,                         # Who sent it
                    decode_header_value(subject),   # Decoded subject
                    date,                           # Email date
                    saved["base"]                   # Filename base
                ))
            
            # Print progress
            sender_name = sender.split('<')[0].strip() if '<' in sender else sender
            sender_name = sender_name[:30]  # Truncate long names
            file_list = ", ".join(Path(p).suffix for p in saved["paths"])
            print(f"  [{idx}/{len(email_ids)}] {saved['base'][:50]:50} | {len(links):2d} links | {file_list}")
            
        except Exception as e:
            logger.error(f"Error processing email {email_id}: {e}", exc_info=True)
            print(f"  [{idx}/{len(email_ids)}] Error processing email {email_id}: {e}")
    
    logger.info(f"Download complete. Saved {downloaded_count} emails, found {len(all_hyperlinks)} total hyperlinks")
    return downloaded_count, all_hyperlinks


# =============================================================================
# USER INTERFACE - Interactive prompts
# =============================================================================

def get_senders_from_user() -> List[str]:
    """
    Prompt user for sender email addresses or domains to filter by.
    
    Users can enter:
    - Full email: "newsletter@example.com"
    - Domain: "@example.com" or "example.com"
    
    Returns:
        List of sender filters entered by user
    """
    print("\n" + "=" * 60)
    print("Enter sender email addresses or domains to download from.")
    print("")
    print("Examples:")
    print("  newsletter@example.com  - Specific email address")
    print("  @bloomberg.com          - All emails from this domain")
    print("  bloomberg.com           - Same as @bloomberg.com")
    print("")
    print("Leave blank and press Enter when done.")
    print("=" * 60)
    
    logger.info("Prompting user for sender filters")
    
    senders = []
    while True:
        # Prompt for next sender
        prompt = f"  Sender/Domain {len(senders) + 1}: "
        sender = input(prompt).strip()
        
        if not sender:
            # Empty input means user is done
            logger.info(f"User entered {len(senders)} sender(s)")
            break
        
        senders.append(sender)
        logger.debug(f"User added sender: {sender}")
    
    return senders


def get_search_method() -> str:
    """
    Ask user how they want to search for emails.
    
    Returns:
        "senders" - Search by specific senders/domains
        "all" - Download all recent emails
    """
    print("\n" + "=" * 60)
    print("Search Method:")
    print("  1. Search by specific senders or domains")
    print("  2. Download ALL recent emails")
    print("=" * 60)
    
    logger.info("Prompting user for search method")
    
    while True:
        choice = input("Choose (1 or 2): ").strip()
        if choice == "1":
            logger.info("User chose: search by senders")
            return "senders"
        elif choice == "2":
            logger.info("User chose: download all")
            return "all"
        else:
            print("Please enter 1 or 2")


# =============================================================================
# PRESET DOWNLOAD — Non-interactive entry point for quant pipelines
# =============================================================================

def download_preset(
    preset_name: str = "deep-dive",
    limit: int = 100,
    username: Optional[str] = None,
    password: Optional[str] = None,
    quiet: bool = False,
) -> int:
    """
    Download emails using a named preset without any interactive prompts.

    This is the primary entry point for calling the downloader from
    the LMAgent quant pipeline (main.py, scoring_engine.py, etc.).

    Args:
        preset_name: Key in PRESETS dict (default: "deep-dive")
        limit: Max emails to download (0 = unlimited)
        username: Gmail address (if None, loads from saved config)
        password: App password (if None, loads from saved config)
        quiet: If True, suppresses most console output

    Returns:
        Exit code: 0 = success, 1 = error
    """
    if PLACEHOLDER_MODE:
        path = _write_placeholder(preset_name=preset_name, senders=PRESETS.get(preset_name, []), limit=limit)
        if not quiet:
            print("\n" + "=" * 60)
            print("  PLACEHOLDER MODE")
            print("=" * 60)
            print(f"\n  Preset: {preset_name}")
            print(f"  No emails were actually downloaded.")
            print(f"  Placeholder written to: {path}")
            print("\n  We will discuss the real output format next.")
            print("=" * 60)
        return 0

    if preset_name not in PRESETS:
        logger.error(f"Unknown preset '{preset_name}'. Available: {list(PRESETS.keys())}")
        if not quiet:
            print(f"[ERROR] Unknown preset '{preset_name}'. Available: {list(PRESETS.keys())}")
        return 1

    senders = PRESETS[preset_name]

    # -------------------------------------------------------------------------
    # Credentials
    # -------------------------------------------------------------------------
    if not username or not password:
        saved = load_saved_credentials()
        if saved:
            username = saved["username"]
            password = saved["password"]
            logger.info(f"Using saved credentials for: {username}")
        else:
            logger.error("No credentials provided and no saved config found.")
            if not quiet:
                print("[ERROR] No Gmail credentials. Run interactively first to save them.")
            return 1

    # -------------------------------------------------------------------------
    # Connect
    # -------------------------------------------------------------------------
    try:
        mail = connect_to_gmail(username, password)
    except imaplib.IMAP4.error as e:
        logger.error(f"Login failed: {e}")
        if not quiet:
            print(f"[ERROR] Gmail login failed: {e}")
        return 1
    except Exception as e:
        logger.error(f"Connection error: {e}")
        if not quiet:
            print(f"[ERROR] Connection error: {e}")
        return 1

    # -------------------------------------------------------------------------
    # Search & download
    # -------------------------------------------------------------------------
    try:
        if not quiet:
            print(f"\nPreset: {preset_name} -> {senders}")
        email_ids = search_emails_from_senders(mail, senders, limit if limit > 0 else None)

        if not email_ids:
            logger.info("No emails found for preset")
            if not quiet:
                print("No emails found.")
            mail.logout()
            return 0

        if not quiet:
            print(f"\nDownloading {len(email_ids)} emails...")

        downloaded_count, hyperlinks = download_emails(mail, email_ids)

        if hyperlinks:
            save_hyperlinks_to_csv(hyperlinks, HYPERLINKS_CSV)

        if not quiet:
            print("\n" + "=" * 60)
            print("DOWNLOAD COMPLETE")
            print("=" * 60)
            print(f"Emails downloaded: {downloaded_count}")
            print(f"Hyperlinks saved:  {len(hyperlinks)}")
            print("=" * 60)

        logger.info(f"Preset '{preset_name}' complete: {downloaded_count} emails, {len(hyperlinks)} links")
        return 0

    except Exception as e:
        logger.error(f"Error during preset download: {e}", exc_info=True)
        if not quiet:
            print(f"[ERROR] Error: {e}")
        return 1
    finally:
        try:
            mail.logout()
            logger.info("Logged out of Gmail")
        except Exception:
            pass


# =============================================================================
# MAIN PROGRAM - Entry point and orchestration
# =============================================================================

def _count_lines(path: Path) -> int:
    if not path.exists():
        return 0
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return sum(1 for _ in f)
    except Exception:
        return 0


def _dashboard_for_gmail() -> "StatusWindow | None":
    """Open a status window showing source/destination info."""
    if not _DASHBOARD_OK:
        return None
    try:
        win = StatusWindow("Gmail Downloader")
        win.set_field("Source", f"Gmail IMAP ({IMAP_SERVER})")
        win.set_field("Destination", f"{OUTPUT_DIR}  +  {HYPERLINKS_CSV}")
        win.set_status("Existing emails", str(len(list(OUTPUT_DIR.glob("*.txt"))) if OUTPUT_DIR.exists() else "0"))
        win.set_status("Existing links", str(max(0, _count_lines(HYPERLINKS_CSV) - 1)))
        win.log("Ready to download.")
        return win
    except Exception as e:
        logger.warning(f"Dashboard failed to open: {e}")
        return None


def _write_placeholder(preset_name: str = "", senders: list = None, limit: int = 100) -> Path:
    """Write a placeholder text file instead of performing a real download."""
    PLACEHOLDER_FILE.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().isoformat()
    content_lines = [
        "=" * 60,
        "  GMAIL DOWNLOADER — PLACEHOLDER OUTPUT",
        "=" * 60,
        "",
        f"Generated at: {now}",
        f"Preset:       {preset_name or 'interactive'}",
        f"Limit:        {limit}",
        f"Senders:      {senders or 'N/A'}",
        "",
        "NOTE: Placeholder mode is active. No actual emails were downloaded.",
        "      We are deciding on the real output format.",
        "",
        "When this file is replaced by real output it should contain:",
        "  - Raw email text (subject, sender, date, body)",
        "  - Extracted hyperlinks with metadata",
        "  - Or structured JSON/JSONL records",
        "",
        "=" * 60,
    ]
    PLACEHOLDER_FILE.write_text("\n".join(content_lines) + "\n", encoding="utf-8")
    return PLACEHOLDER_FILE


def main():
    """
    Main entry point for the Gmail downloader.

    Flow:
    1. Get credentials (from saved or prompt user)
    2. Determine search method (senders vs all)
    3. Connect to Gmail
    4. Search for matching emails
    5. Download and save emails
    6. Extract and save hyperlinks
    7. Display summary
    """
    # Parse CLI arguments first
    parser = argparse.ArgumentParser(description="Gmail Email Downloader")
    parser.add_argument("--preset", choices=list(PRESETS.keys()),
                        help="Run a non-interactive preset download")
    parser.add_argument("--limit", type=int, default=100,
                        help="Max emails to download (default: 100, 0=unlimited)")
    parser.add_argument("--quiet", action="store_true",
                        help="Suppress console output")
    args = parser.parse_args()

    # If a preset was requested, run non-interactively and exit
    if args.preset:
        logger.info(f"CLI preset mode: {args.preset}, limit={args.limit}")
        return download_preset(
            preset_name=args.preset,
            limit=args.limit,
            quiet=args.quiet,
        )

    logger.info("Starting Gmail downloader main()")

    # Placeholder shortcut
    if PLACEHOLDER_MODE:
        path = _write_placeholder(limit=args.limit)
        print("\n" + "=" * 60)
        print("  PLACEHOLDER MODE")
        print("=" * 60)
        print(f"\n  No emails were actually downloaded.")
        print(f"  Placeholder written to: {path}")
        print("\n  We will discuss the real output format next.")
        print("=" * 60)
        return 0

    # Pop-up dashboard
    dash = _dashboard_for_gmail()

    # Print welcome header
    print("=" * 60)
    print("Gmail Email Downloader")
    print("=" * 60)
    
    # Show credential status
    if CONFIG_FILE.exists():
        print(f"\n[Config file exists: {CONFIG_FILE}]")
        if dash:
            dash.log(f"Config file exists: {CONFIG_FILE}")
    else:
        print(f"\n[No saved credentials - you'll be prompted to enter them]")
        if dash:
            dash.log("No saved credentials - prompt incoming.")
    
    # -------------------------------------------------------------------------
    # Step 1: Get credentials (saved or new)
    # -------------------------------------------------------------------------
    username, password = get_credentials()
    
    if not username or not password:
        logger.error("No credentials provided, exiting")
        return 1
    
    # -------------------------------------------------------------------------
    # Step 2: Determine search criteria
    # -------------------------------------------------------------------------
    search_method = get_search_method()
    
    senders = []  # Will hold sender filters
    email_ids = []  # Will hold found email IDs
    
    if search_method == "senders":
        # Get specific senders/domains from user
        senders = get_senders_from_user()
        
        if not senders:
            logger.info("No senders specified, exiting")
            print("\nNo senders specified. Exiting.")
            return 0
    
    # Get download limit from user
    try:
        limit_input = input("\nMaximum emails to download (default: 100, 0=unlimited): ").strip()
        if limit_input == "0":
            limit = None  # No limit
        elif limit_input:
            limit = int(limit_input)
        else:
            limit = 100  # Default
    except ValueError:
        limit = 100  # Fallback on invalid input
    
    logger.info(f"Download limit set to: {limit}")
    
    # -------------------------------------------------------------------------
    # Step 3: Connect to Gmail
    # -------------------------------------------------------------------------
    if dash:
        dash.log("Connecting to Gmail...")
    try:
        mail = connect_to_gmail(username, password)
        if dash:
            dash.log("Login successful.")
    except imaplib.IMAP4.error as e:
        # Login failed - provide helpful troubleshooting
        logger.error(f"Login failed: {e}")
        print(f"\n[ERROR] Login failed: {e}")
        print("\n" + "=" * 60)
        print("Troubleshooting:")
        print("=" * 60)
        print("1. Make sure you're using an App Password")
        print("   (not your regular Gmail password)")
        print("   -> Google Account -> Security -> 2-Step Verification")
        print("   -> App passwords -> Generate")
        print("")
        print("2. If you don't have 2FA enabled:")
        print("   -> Google Account -> Security")
        print("   -> 'Less secure app access' -> Turn ON")
        print("")
        print("3. Make sure IMAP is enabled:")
        print("   -> Gmail Settings -> Forwarding and POP/IMAP")
        print("   -> IMAP Access -> Enable IMAP")
        return 1
    except Exception as e:
        logger.error(f"Connection error: {e}", exc_info=True)
        print(f"\n[ERROR] Connection error: {e}")
        return 1
    
    # -------------------------------------------------------------------------
    # Step 4: Search for emails
    # -------------------------------------------------------------------------
    if dash:
        dash.log(f"Search method: {search_method}")
    try:
        if search_method == "all":
            # Download all recent emails from inbox
            logger.info("Searching for all emails in inbox")
            print("\nSearching for all emails in inbox...")
            mail.select("inbox")
            status, messages = mail.search(None, "ALL")
            
            if status == "OK":
                email_ids = messages[0].split()
                logger.info(f"Found {len(email_ids)} total emails")
                print(f"  Found {len(email_ids)} total emails")
                
                # Apply limit if specified
                if limit and len(email_ids) > limit:
                    logger.info(f"Limiting to most recent {limit} from {len(email_ids)}")
                    print(f"  Limiting to most recent {limit}")
                    email_ids = email_ids[-limit:]
            else:
                logger.error(f"Search failed: {status}")
                print(f"  Search failed: {status}")
        else:
            # Search by specific senders/domains
            email_ids = search_emails_from_senders(mail, senders, limit)
        
        # Check if we found any emails
        if not email_ids:
            logger.info("No emails found matching criteria")
            print("\nNo emails found matching your criteria.")
            mail.logout()
            return 0
        
        logger.info(f"Total emails to download: {len(email_ids)}")
        print(f"\nTotal emails to download: {len(email_ids)}")
        
        # -------------------------------------------------------------------------
        # Step 5: Download emails and extract hyperlinks
        # -------------------------------------------------------------------------
        if dash:
            dash.log(f"Downloading {len(email_ids)} emails...")
        downloaded_count, hyperlinks = download_emails(mail, email_ids)
        if dash:
            dash.log(f"Downloaded {downloaded_count} emails, {len(hyperlinks)} links extracted.")
        
        # -------------------------------------------------------------------------
        # Step 6: Save hyperlinks to CSV
        # -------------------------------------------------------------------------
        if hyperlinks:
            logger.info(f"Saving {len(hyperlinks)} hyperlinks to CSV")
            save_hyperlinks_to_csv(hyperlinks, HYPERLINKS_CSV)
            if dash:
                dash.log(f"Hyperlinks saved to {HYPERLINKS_CSV}")
        else:
            logger.info("No hyperlinks found to save")
            if dash:
                dash.log("No hyperlinks found.")
        
        # -------------------------------------------------------------------------
        # Step 7: Display summary
        # -------------------------------------------------------------------------
        summary_lines = [
            "",
            "=" * 60,
            "DOWNLOAD COMPLETE",
            "=" * 60,
            f"Emails downloaded: {downloaded_count}",
            f"Output folder:     {OUTPUT_DIR.absolute()}",
            f"Hyperlinks saved:  {HYPERLINKS_CSV.absolute()}",
            f"  Total links:     {len(hyperlinks)}",
            f"  Unique links:    {len(set(h[0] for h in hyperlinks))}",
        ]
        if CONFIG_FILE.exists():
            summary_lines += [
                f"\nCredentials saved: {CONFIG_FILE}",
                "  (Run again to use saved credentials, or delete this file)",
            ]
        summary_lines.append("=" * 60)
        summary = "\n".join(summary_lines)
        print(summary)
        if dash:
            for line in summary_lines:
                dash.log(line)
            dash.log("\nClose this window when done.")
        
        logger.info("Download complete")
        logger.info(f"  Emails: {downloaded_count}")
        logger.info(f"  Hyperlinks: {len(hyperlinks)}")
        
    except KeyboardInterrupt:
        # Handle Ctrl+C gracefully
        logger.warning("Download interrupted by user (KeyboardInterrupt)")
        print("\n\nDownload interrupted by user.")
        if dash:
            dash.log("Download interrupted by user.")
    except Exception as e:
        logger.error(f"Error during download: {e}", exc_info=True)
        print(f"\n[ERROR] Error: {e}")
        if dash:
            dash.log(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        # Always logout, even on error
        try:
            mail.logout()
            logger.info("Logged out of Gmail")
        except Exception as e:
            logger.warning(f"Error during logout: {e}")
        print("\nLogged out of Gmail.")
        if dash:
            dash.log("Logged out of Gmail.")

    # Keep dashboard open so user can review
    if dash and not dash.is_closed():
        print("\n(Dashboard window is still open — close it when ready)")
        dash.wait_for_close()

    logger.info("Program finished successfully")
    return 0


# =============================================================================
# ENTRY POINT - Run main when script is executed directly
# =============================================================================

if __name__ == "__main__":
    # Exit with the return code from main()
    exit_code = main()
    logger.info(f"Exiting with code: {exit_code}")
    logger.info("=" * 60)
    exit(exit_code)
