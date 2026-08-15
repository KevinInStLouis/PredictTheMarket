"""
Link Processor

Main orchestrator that processes URLs from gmail_hyperlinks.csv.
Coordinates browser, popups, and extraction with full event logging.
"""
from __future__ import annotations

import csv
import re
import time
from pathlib import Path
from typing import List, Optional, Dict, Callable
from datetime import datetime
from dataclasses import dataclass, asdict

from core.context import ProcessingContext
from core.logger import get_logger, mark_session_start

from modules.browser import Browser, PopupManager
from modules.browser.popups.base import PopupResult
from modules.extractors import ExtractorChain

from .event_logger import EventLogger
from .states import ProcessingState, create_state_machine

logger = get_logger(__name__)

# File paths
HYPERLINKS_CSV = Path("gmail_hyperlinks.csv")
PROCESSED_CSV = Path("debugging/processed_links.csv")
PROCESSED_URLS_TXT = Path("debugging/processed_urls.txt")
OUTPUT_DIR = Path("results")

# CAPTCHA detection keywords
CAPTCHA_KEYWORDS = [
    "i'm not a robot",
    "i am not a robot",
    "verify you're human",
    "verify you are human",
    "captcha",
    "recaptcha",
    "prove you're human",
    "prove you are human",
    "security check",
    "are you human",
    "bot check",
    "g-recaptcha",
]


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


class LinkProcessor:
    """
    Main link processor with full event logging.
    
    Usage:
        processor = LinkProcessor()
        stats = processor.run_batch(max_links=50)
        print(f"Processed {stats.total}, {stats.success_rate:.1f}% success")
    """
    
    def __init__(
        self,
        headless: bool = True,
        timeout: int = 30,
        min_text_length: int = 500,
    ):
        """
        Initialize link processor.
        
        Args:
            headless: Run browser headlessly?
            timeout: Page load timeout
            min_text_length: Minimum chars for successful extraction
        """
        self.headless = headless
        self.timeout = timeout
        self.min_text_length = min_text_length
        
        self.browser: Optional[Browser] = None
        self.popup_manager: Optional[PopupManager] = None
        self.extractor_chain: Optional[ExtractorChain] = None
        self.event_logger = EventLogger()
        
        # Ensure output directories exist
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        Path("debugging").mkdir(exist_ok=True)
        
        logger.info("LinkProcessor initialized")
    
    def _detect_captcha(self, html: str, url: str) -> Optional[str]:
        """
        Detect if page has a CAPTCHA.
        
        Args:
            html: Page HTML
            url: Page URL
        
        Returns:
            CAPTCHA type if detected, None otherwise
        """
        html_lower = html.lower()
        
        for keyword in CAPTCHA_KEYWORDS:
            if keyword in html_lower:
                logger.warning(f"CAPTCHA detected ({keyword}): {url}")
                return f"keyword: {keyword}"
        
        # Check for common CAPTCHA elements
        captcha_indicators = [
            'id="g-recaptcha"',
            'class="g-recaptcha"',
            'data-sitekey',
            'recaptcha/api',
            'challenge-form',
            'cf-turnstile',  # Cloudflare
        ]
        
        for indicator in captcha_indicators:
            if indicator in html_lower:
                logger.warning(f"CAPTCHA element detected ({indicator}): {url}")
                return f"element: {indicator}"
        
        return None
    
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
    
    def _save_result_to_csv(self, context: ProcessingContext) -> None:
        """Save processing result to CSV."""
        file_exists = PROCESSED_CSV.exists()
        
        with open(PROCESSED_CSV, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            # Write header if new file
            if not file_exists:
                writer.writerow([
                    'url', 'status', 'output_file', 'extractor',
                    'title', 'word_count', 'processing_time_ms',
                    'error_message', 'error_stage', 'processed_at'
                ])
            
            writer.writerow([
                context.url,
                'success' if context.success else 'failed',
                str(context.output_path) if context.output_path else '',
                context.extractor_used or '',
                context.page_title or '',
                len(context.extracted_text.split()) if context.extracted_text else 0,
                context.processing_time_ms or 0,
                context.error_message or '',
                context.error_stage or '',
                datetime.now().isoformat(),
            ])
    
    def _save_article(self, context: ProcessingContext) -> Path:
        """Save extracted article to file in results/ folder."""
        # Create filename from URL and date
        url_parts = context.url.replace('https://', '').replace('http://', '').split('/')
        domain = url_parts[0].replace('.', '_')
        
        # Add timestamp for uniqueness
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Clean title for filename
        if context.page_title:
            title_slug = re.sub(r'[^\w\s-]', '', context.page_title)
            title_slug = re.sub(r'[-\s]+', '-', title_slug)[:50]
        else:
            title_slug = "untitled"
        
        # Determine status for filename
        if context.success:
            status = "success"
        elif context.error_stage == "captcha":
            status = "captcha"
        elif context.error_stage == "paywall":
            status = "paywall"
        else:
            status = "failed"
        
        filename = f"{timestamp}_{domain}_{status}_{title_slug}.txt"
        filepath = OUTPUT_DIR / filename
        
        # Build content
        events_str = "\n".join(context.popups_encountered) if context.popups_encountered else "None"
        
        content = f"""================================================================================
LMAgent Article Extraction
================================================================================
URL: {context.url}
Source Email: {context.source_email or 'Unknown'}
Email Subject: {context.email_subject or 'Unknown'}
Extracted At: {datetime.now().isoformat()}
Processing Status: {status}
Processing Time: {context.processing_time_ms or 0}ms

Events Encountered:
{events_str}

Title: {context.page_title or 'Unknown'}
Extractor Used: {context.extractor_used or 'None'}
Word Count: {len(context.extracted_text.split()) if context.extracted_text else 0}
================================================================================

{context.extracted_text or '[No content extracted]'}

================================================================================
END OF ARTICLE
================================================================================
"""
        filepath.write_text(content, encoding='utf-8')
        logger.info(f"Article saved: {filepath}")
        
        return filepath
    
    def process_single(self, link_data: Dict[str, str]) -> ProcessingContext:
        """
        Process a single URL with full event logging.
        
        Args:
            link_data: Dict with 'URL', 'Sender', 'Subject', etc.
        
        Returns:
            ProcessingContext with results
        """
        url = link_data.get('URL', '')
        start_time = datetime.now()
        
        # Create context
        context = ProcessingContext(
            url=url,
            source_email=link_data.get('Sender'),
            email_subject=link_data.get('Subject'),
            email_date=link_data.get('Date'),
        )
        
        logger.info(f"Processing: {url}")
        
        # === STAGE 1: Initialize Browser ===
        logger.debug("STAGE: Initialization")
        try:
            self.browser = Browser(headless=self.headless, timeout=self.timeout)
            self.browser.start()
            self.popup_manager = PopupManager(self.browser)
            self.extractor_chain = ExtractorChain(min_text_length=self.min_text_length)
            logger.debug("Browser initialized")
        except Exception as e:
            error_msg = f"Browser initialization failed: {e}"
            logger.error(error_msg)
            context.error_message = error_msg
            context.error_stage = "initialization"
            context.mark_complete(success=False)
            self.event_logger.log_processing_complete(url, 0, False)
            self._mark_url_processed(url)
            return context
        
        # === STAGE 2: Load URL ===
        logger.debug("STAGE: Loading URL")
        self.event_logger.log_page_load_started(url)
        
        try:
            success = self.browser.load(url)
            if not success:
                error_msg = "Page load failed (returned False)"
                logger.error(error_msg)
                context.error_message = error_msg
                context.error_stage = "loading"
                self.event_logger.log_page_load_error(url, error_msg)
                context.mark_complete(success=False)
                self.event_logger.log_processing_complete(url, 0, False)
                self._mark_url_processed(url)
                return context
            
            context.raw_html = self.browser.get_page_source()
            context.page_title = self.browser.get_title()
            self.event_logger.log_page_load_complete(url, context.page_title)
            
        except Exception as e:
            error_msg = f"Page load error: {e}"
            logger.error(error_msg)
            context.error_message = error_msg
            context.error_stage = "loading"
            self.event_logger.log_page_load_error(url, str(e))
            context.mark_complete(success=False)
            self.event_logger.log_processing_complete(url, 0, False)
            self._mark_url_processed(url)
            return context
        
        # === STAGE 3: Check for CAPTCHA ===
        logger.debug("STAGE: CAPTCHA Detection")
        captcha_type = self._detect_captcha(context.raw_html, url)
        if captcha_type:
            context.error_message = f"CAPTCHA detected: {captcha_type}"
            context.error_stage = "captcha"
            self.event_logger.log_captcha_detected(url, captcha_type)
            context.mark_complete(success=False)
            self.event_logger.log_processing_complete(url, 0, False)
            self._mark_url_processed(url)
            return context
        
        # === STAGE 4: Handle Popups ===
        logger.debug("STAGE: Handling Popups")
        try:
            results = self.popup_manager.handle_all_popups()
            
            # Log each popup
            for handler, popup_info, result in self.popup_manager.results:
                if result == PopupResult.HANDLED:
                    self.event_logger.log_popup_handled(url, popup_info.popup_type, handler.NAME)
                    context.popups_encountered.append(f"{popup_info.popup_type} (handled)")
                elif result == PopupResult.FAILED:
                    self.event_logger.log_popup_failed(url, popup_info.popup_type, "dismissal failed")
                    context.popups_encountered.append(f"{popup_info.popup_type} (failed)")
                else:
                    context.popups_encountered.append(f"{popup_info.popup_type} (detected)")
            
            logger.debug(f"Popup handling complete: {results}")
            
        except Exception as e:
            logger.warning(f"Popup handling error: {e}")
        
        # === STAGE 5: Check for Paywall ===
        logger.debug("STAGE: Paywall Detection")
        if self.popup_manager and self.popup_manager.has_paywall():
            context.error_message = "Paywall detected"
            context.error_stage = "paywall"
            self.event_logger.log_paywall_detected(url, "subscription_gate")
            context.mark_complete(success=False)
            self.event_logger.log_processing_complete(url, 0, False)
            self._mark_url_processed(url)
            return context
        
        # === STAGE 6: Extract Content ===
        logger.debug("STAGE: Content Extraction")
        self.event_logger.log_extraction_started(url)
        
        try:
            result = self.extractor_chain.extract(context.raw_html, url)
            
            if result:
                context.extracted_text = result.text
                context.page_title = result.title or context.page_title
                context.extractor_used = result.extractor_name
                
                word_count = len(result.text.split())
                char_count = len(result.text)
                
                self.event_logger.log_extraction_success(
                    url, result.extractor_name, word_count, char_count
                )
                logger.info(f"Extracted {word_count} words using {result.extractor_name}")
            else:
                error_msg = "All extractors failed"
                logger.error(error_msg)
                context.error_message = error_msg
                context.error_stage = "extraction"
                self.event_logger.log_extraction_failed(url, "all extractors returned None")
                context.mark_complete(success=False)
                self.event_logger.log_processing_complete(url, 0, False)
                self._mark_url_processed(url)
                return context
                
        except Exception as e:
            error_msg = f"Extraction error: {e}"
            logger.error(error_msg)
            context.error_message = error_msg
            context.error_stage = "extraction"
            self.event_logger.log_extraction_failed(url, str(e))
            context.mark_complete(success=False)
            self.event_logger.log_processing_complete(url, 0, False)
            self._mark_url_processed(url)
            return context
        
        # === STAGE 7: Save Output ===
        logger.debug("STAGE: Saving Output")
        self.event_logger.log_save_started(url, str(OUTPUT_DIR))
        
        try:
            filepath = self._save_article(context)
            context.output_path = filepath
            context.success = True
            
            file_size = filepath.stat().st_size
            self.event_logger.log_save_complete(url, str(filepath), file_size)
            
            # Save to CSV log
            self._save_result_to_csv(context)
            
        except Exception as e:
            error_msg = f"Save error: {e}"
            logger.error(error_msg)
            context.error_message = error_msg
            context.error_stage = "saving"
            self.event_logger.log_save_failed(url, str(context.output_path or 'unknown'), str(e))
            context.mark_complete(success=False)
            self.event_logger.log_processing_complete(url, 0, False)
            self._mark_url_processed(url)
            return context
        
        # === COMPLETE ===
        context.mark_complete(success=True)
        duration_ms = context.processing_time_ms or 0
        self.event_logger.log_processing_complete(url, duration_ms, True)
        self._mark_url_processed(url)
        
        return context
    
    def run_batch(
        self,
        max_links: Optional[int] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> ProcessingStats:
        """
        Process batch of links from gmail_hyperlinks.csv.
        
        Args:
            max_links: Maximum to process (None = all unprocessed)
            progress_callback: Called with (current, total, status)
        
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
        
        print(f"\nProcessing {stats.total} links...")
        print(f"  (Skipping {len(processed_urls)} already processed)")
        print("=" * 60)
        
        for i, link in enumerate(to_process, 1):
            url = link.get('URL', 'unknown')
            
            if progress_callback:
                progress_callback(i, stats.total, f"Processing {url[:50]}...")
            else:
                print(f"[{i}/{stats.total}] {url[:60]}...", end=" ", flush=True)
            
            try:
                context = self.process_single(link)
                
                if context.success:
                    stats.success += 1
                    word_count = len(context.extracted_text.split()) if context.extracted_text else 0
                    print(f"[OK] {context.extractor_used} ({word_count} words)")
                else:
                    if context.error_stage == "captcha":
                        stats.captcha_blocked += 1
                        print(f"[CAPTCHA] BLOCKED")
                    elif context.error_stage == "paywall":
                        stats.paywalled += 1
                        print(f"[PAYWALL] BLOCKED")
                    else:
                        stats.failed += 1
                        print(f"[FAIL] {context.error_message[:30]}")
                        
            except KeyboardInterrupt:
                print("\n\nInterrupted by user. Progress saved.")
                break
            except Exception as e:
                logger.error(f"Unexpected error processing {url}: {e}", exc_info=True)
                stats.failed += 1
                print(f"[ERROR] {e}")
                self._mark_url_processed(url)  # Mark to skip on retry
        
        # Cleanup
        if self.browser:
            self.browser.stop()
        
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
