"""
Simple Link Processor (CLI-based, no browser)

Fetches URLs using HTTP requests and extracts content using trafilatura.
No browser automation needed - works entirely in CLI.
"""
from __future__ import annotations

import csv
import re
import time
from pathlib import Path
from typing import List, Optional, Dict
from datetime import datetime
from dataclasses import dataclass, asdict
from urllib.parse import urlparse

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

try:
    import trafilatura
    TRAFILATURA_AVAILABLE = True
except ImportError:
    TRAFILATURA_AVAILABLE = False

from core.logger import get_logger, mark_session_start
from .event_logger import EventLogger

logger = get_logger(__name__)

# File paths
HYPERLINKS_CSV = Path("gmail_hyperlinks.csv")
PROCESSED_CSV = Path("debugging/processed_links.csv")
PROCESSED_URLS_TXT = Path("debugging/processed_urls.txt")
OUTPUT_DIR = Path("results")

# Request settings
DEFAULT_TIMEOUT = 30
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
}


@dataclass
class ProcessingStats:
    """Statistics for a processing run."""
    total: int = 0
    success: int = 0
    failed: int = 0
    paywalled: int = 0
    captcha_blocked: int = 0
    timeout: int = 0
    
    @property
    def success_rate(self) -> float:
        if self.total == 0:
            return 0.0
        return self.success / self.total * 100


class SimpleLinkProcessor:
    """
    Simple CLI-based link processor using HTTP requests.
    
    Usage:
        processor = SimpleLinkProcessor()
        stats = processor.run_batch(max_links=50)
        print(f"Processed {stats.total}, {stats.success_rate:.1f}% success")
    """
    
    def __init__(
        self,
        timeout: int = DEFAULT_TIMEOUT,
        min_text_length: int = 500,
        delay_between_requests: float = 1.0,
    ):
        """
        Initialize simple link processor.
        
        Args:
            timeout: HTTP request timeout in seconds
            min_text_length: Minimum chars for successful extraction
            delay_between_requests: Seconds to wait between requests (be polite)
        """
        self.timeout = timeout
        self.min_text_length = min_text_length
        self.delay = delay_between_requests
        self.event_logger = EventLogger()
        
        # Ensure output directories exist
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        Path("debugging").mkdir(exist_ok=True)
        
        # Check dependencies
        if not REQUESTS_AVAILABLE:
            raise ImportError("requests module required. Install: pip install requests")
        if not TRAFILATURA_AVAILABLE:
            raise ImportError("trafilatura required. Install: pip install trafilatura")
        
        logger.info("SimpleLinkProcessor initialized (CLI mode)")
    
    def _load_hyperlinks(self) -> List[Dict[str, str]]:
        """Load hyperlinks from CSV."""
        if not HYPERLINKS_CSV.exists():
            logger.error(f"Hyperlinks file not found: {HYPERLINKS_CSV}")
            raise FileNotFoundError(f"No such file: {HYPERLINKS_CSV}")
        
        links = []
        with open(HYPERLINKS_CSV, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                links.append(row)
        
        logger.info(f"Loaded {len(links)} hyperlinks from CSV")
        return links
    
    def _load_processed_urls(self) -> set:
        """Load set of already processed URLs."""
        if not PROCESSED_URLS_TXT.exists():
            return set()
        
        processed = set()
        try:
            with open(PROCESSED_URLS_TXT, 'r', encoding='utf-8') as f:
                for line in f:
                    url = line.strip()
                    if url:
                        processed.add(url)
        except Exception as e:
            logger.warning(f"Error loading processed URLs: {e}")
        
        logger.info(f"Found {len(processed)} already processed URLs")
        return processed
    
    def _mark_url_processed(self, url: str) -> None:
        """Mark URL as processed for resumption."""
        try:
            with open(PROCESSED_URLS_TXT, 'a', encoding='utf-8') as f:
                f.write(f"{url}\n")
        except Exception as e:
            logger.warning(f"Could not mark URL as processed: {e}")
    
    def _fetch_url(self, url: str) -> tuple[bool, str, str]:
        """
        Fetch URL using requests.
        
        Returns:
            Tuple of (success, html_content, error_message)
        """
        try:
            logger.debug(f"Fetching: {url}")
            response = requests.get(
                url,
                headers=DEFAULT_HEADERS,
                timeout=self.timeout,
                allow_redirects=True,
            )
            response.raise_for_status()
            
            # Check content type
            content_type = response.headers.get('Content-Type', '')
            if 'text/html' not in content_type and 'application/xhtml' not in content_type:
                logger.warning(f"Non-HTML content type: {content_type}")
            
            return True, response.text, ""
            
        except requests.exceptions.Timeout:
            error = f"Request timed out after {self.timeout}s"
            logger.error(error)
            return False, "", error
            
        except requests.exceptions.TooManyRedirects:
            error = "Too many redirects"
            logger.error(error)
            return False, "", error
            
        except requests.exceptions.RequestException as e:
            error = f"Request failed: {e}"
            logger.error(error)
            return False, "", error
    
    def _detect_blocking(self, html: str, url: str) -> Optional[str]:
        """
        Detect if page is blocking us (CAPTCHA, paywall, etc.).
        
        Returns:
            Block type if detected, None otherwise
        """
        html_lower = html.lower()
        
        # CAPTCHA detection
        captcha_keywords = [
            "i'm not a robot", "i am not a robot",
            "verify you're human", "verify you are human",
            "captcha", "recaptcha",
            "prove you're human", "prove you are human",
            "security check", "are you human",
            "bot check", "g-recaptcha",
        ]
        for keyword in captcha_keywords:
            if keyword in html_lower:
                return f"captcha:{keyword}"
        
        # Paywall detection
        paywall_keywords = [
            "subscribe to read", "subscribe now",
            "sign in to read", "sign in to continue",
            "premium content", "premium article",
            "paywall", "upgrade to read",
            "create an account to read",
            "subscribers only", "members only",
        ]
        for keyword in paywall_keywords:
            if keyword in html_lower:
                return f"paywall:{keyword}"
        
        # Access denied
        if "access denied" in html_lower or "403 forbidden" in html_lower:
            return "access_denied"
        
        return None
    
    def _extract_content(self, html: str, url: str) -> tuple[Optional[str], Optional[str], int]:
        """
        Extract article content using trafilatura.
        
        Returns:
            Tuple of (title, text, word_count)
        """
        try:
            # Extract with metadata
            text = trafilatura.extract(
                html,
                url=url,
                include_metadata=False,
                include_comments=False,
                include_tables=False,
                deduplicate=True,
            )
            
            if not text:
                logger.debug("Trafilatura returned no content")
                return None, None, 0
            
            # Get metadata separately
            metadata = trafilatura.extract_metadata(html)
            title = metadata.title if metadata else None
            
            word_count = len(text.split())
            
            return title, text, word_count
            
        except Exception as e:
            logger.error(f"Extraction failed: {e}")
            return None, None, 0
    
    def _save_article(
        self,
        url: str,
        title: Optional[str],
        text: str,
        source_email: Optional[str],
        email_subject: Optional[str],
        status: str,
        word_count: int,
    ) -> Path:
        """Save extracted article to file."""
        # Create filename
        parsed = urlparse(url)
        domain = parsed.netloc.replace('.', '_')
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if title:
            title_slug = re.sub(r'[^\w\s-]', '', title)
            title_slug = re.sub(r'[-\s]+', '-', title_slug)[:40]
        else:
            title_slug = "untitled"
        
        filename = f"{timestamp}_{domain}_{status}_{title_slug}.txt"
        filepath = OUTPUT_DIR / filename
        
        # Build content
        content = f"""================================================================================
LMAgent Article Extraction (CLI Mode)
================================================================================
URL: {url}
Source Email: {source_email or 'Unknown'}
Email Subject: {email_subject or 'Unknown'}
Extracted At: {datetime.now().isoformat()}
Processing Status: {status}
Word Count: {word_count}

Title: {title or 'Unknown'}
================================================================================

{text}

================================================================================
END OF ARTICLE
================================================================================
"""
        filepath.write_text(content, encoding='utf-8')
        logger.info(f"Article saved: {filepath}")
        
        return filepath
    
    def _save_result_to_csv(
        self,
        url: str,
        status: str,
        title: Optional[str],
        word_count: int,
        filepath: Optional[Path],
        error: Optional[str],
    ) -> None:
        """Save processing result to CSV."""
        file_exists = PROCESSED_CSV.exists()
        
        with open(PROCESSED_CSV, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            if not file_exists:
                writer.writerow([
                    'url', 'status', 'title', 'word_count',
                    'output_file', 'error', 'processed_at'
                ])
            
            writer.writerow([
                url,
                status,
                title or '',
                word_count,
                str(filepath) if filepath else '',
                error or '',
                datetime.now().isoformat(),
            ])
    
    def process_single(self, link_data: Dict[str, str]) -> dict:
        """
        Process a single URL.
        
        Returns:
            Dict with results
        """
        url = link_data.get('URL', '')
        source_email = link_data.get('Sender')
        email_subject = link_data.get('Subject')
        
        start_time = datetime.now()
        
        result = {
            'url': url,
            'success': False,
            'title': None,
            'text': None,
            'word_count': 0,
            'status': 'failed',
            'error': None,
            'filepath': None,
        }
        
        logger.info(f"Processing: {url}")
        self.event_logger.log_event(url, 'processing_started', 'Beginning URL processing', 'start')
        
        # === FETCH URL ===
        self.event_logger.log_event(url, 'fetch_started', 'HTTP request initiated', 'fetch')
        
        success, html, error = self._fetch_url(url)
        
        if not success:
            result['error'] = error
            result['status'] = 'fetch_failed'
            self.event_logger.log_event(url, 'fetch_failed', error, 'fetch', False)
            self._mark_url_processed(url)
            self._save_result_to_csv(url, 'fetch_failed', None, 0, None, error)
            return result
        
        self.event_logger.log_event(url, 'fetch_success', f'Fetched {len(html)} bytes', 'fetch', True)
        
        # === DETECT BLOCKING ===
        block = self._detect_blocking(html, url)
        if block:
            block_type = block.split(':')[0]
            result['status'] = block_type
            result['error'] = f"Blocked: {block}"
            
            if block_type == 'captcha':
                self.event_logger.log_captcha_detected(url, block)
            elif block_type == 'paywall':
                self.event_logger.log_paywall_detected(url, block)
            else:
                self.event_logger.log_event(url, 'blocked', f'Access blocked: {block}', 'detection', False)
            
            self._mark_url_processed(url)
            self._save_result_to_csv(url, block_type, None, 0, None, block)
            return result
        
        # === EXTRACT CONTENT ===
        self.event_logger.log_extraction_started(url)
        
        title, text, word_count = self._extract_content(html, url)
        
        if not text or word_count < 10:
            result['error'] = "Extraction failed or content too short"
            result['status'] = 'extraction_failed'
            self.event_logger.log_extraction_failed(url, "No content extracted")
            self._mark_url_processed(url)
            self._save_result_to_csv(url, 'extraction_failed', None, 0, None, "No content")
            return result
        
        self.event_logger.log_extraction_success(url, 'trafilatura', word_count, len(text))
        
        result['title'] = title
        result['text'] = text
        result['word_count'] = word_count
        
        # === SAVE OUTPUT ===
        self.event_logger.log_save_started(url, str(OUTPUT_DIR))
        
        try:
            filepath = self._save_article(
                url, title, text, source_email, email_subject,
                'success', word_count
            )
            result['filepath'] = filepath
            result['success'] = True
            result['status'] = 'success'
            
            file_size = filepath.stat().st_size
            self.event_logger.log_save_complete(url, str(filepath), file_size)
            
            self._save_result_to_csv(url, 'success', title, word_count, filepath, None)
            
        except Exception as e:
            error = f"Save failed: {e}"
            result['error'] = error
            result['status'] = 'save_failed'
            self.event_logger.log_save_failed(url, str(OUTPUT_DIR), str(e))
            self._save_result_to_csv(url, 'save_failed', title, word_count, None, error)
        
        # Mark complete
        duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        self.event_logger.log_processing_complete(url, duration_ms, result['success'])
        self._mark_url_processed(url)
        
        return result
    
    def run_batch(self, max_links: Optional[int] = None) -> ProcessingStats:
        """
        Process batch of links.
        
        Args:
            max_links: Maximum to process (None = all unprocessed)
        
        Returns:
            ProcessingStats with results
        """
        mark_session_start(logger)
        
        stats = ProcessingStats()
        
        # Load data
        all_links = self._load_hyperlinks()
        processed_urls = self._load_processed_urls()
        
        # Filter to unprocessed
        to_process = [
            link for link in all_links
            if link.get('URL') not in processed_urls
        ]
        
        if max_links:
            to_process = to_process[:max_links]
        
        stats.total = len(to_process)
        
        if stats.total == 0:
            print("\nNo new links to process.")
            return stats
        
        print(f"\nProcessing {stats.total} links (CLI mode, no browser)...")
        print(f"  (Skipping {len(processed_urls)} already processed)")
        print("=" * 60)
        
        for i, link in enumerate(to_process, 1):
            url = link.get('URL', 'unknown')
            
            print(f"[{i}/{stats.total}] {url[:60]}...", end=" ", flush=True)
            
            try:
                result = self.process_single(link)
                
                if result['success']:
                    stats.success += 1
                    print(f"[OK] {result['word_count']} words")
                else:
                    status = result['status']
                    if status == 'captcha':
                        stats.captcha_blocked += 1
                        print(f"[CAPTCHA]")
                    elif status == 'paywall':
                        stats.paywalled += 1
                        print(f"[PAYWALL]")
                    else:
                        stats.failed += 1
                        print(f"[{status.upper()}]")
                        
            except KeyboardInterrupt:
                print("\n\nInterrupted by user. Progress saved.")
                break
            except Exception as e:
                logger.error(f"Unexpected error: {e}", exc_info=True)
                stats.failed += 1
                print(f"[ERROR] {e}")
                self._mark_url_processed(url)
            
            # Polite delay between requests
            if i < len(to_process):
                time.sleep(self.delay)
        
        # Summary
        print("\n" + "=" * 60)
        print("BATCH COMPLETE")
        print(f"  Total:     {stats.total}")
        print(f"  Success:   {stats.success} ({stats.success_rate:.1f}%)")
        print(f"  Failed:    {stats.failed}")
        print(f"  Paywalled: {stats.paywalled}")
        print(f"  CAPTCHA:   {stats.captcha_blocked}")
        print(f"  Output:    {OUTPUT_DIR.absolute()}")
        print(f"  Event Log: {self.event_logger.log_path}")
        print("=" * 60)
        
        logger.info(f"Batch complete: {asdict(stats)}")
        
        return stats
