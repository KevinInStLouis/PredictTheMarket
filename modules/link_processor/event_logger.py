"""
Event Logger for Link Processing

Logs all events during link processing to a CSV file for debugging.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any
from core.logger import get_logger

logger = get_logger(__name__)

# Default paths
DEBUG_DIR = Path("debugging")
EVENT_LOG_CSV = DEBUG_DIR / "event_log.csv"


class EventLogger:
    """
    Logs processing events to CSV for debugging and analysis.
    
    Events logged:
    - page_load_started/complete/timeout/error
    - popup_detected/handled/failed
    - captcha_detected
    - paywall_detected
    - extraction_started/success/failed
    - save_started/complete/failed
    - processing_complete/failed
    """
    
    def __init__(self, log_path: Optional[Path] = None):
        """
        Initialize event logger.
        
        Args:
            log_path: Path to CSV log file (default: debugging/event_log.csv)
        """
        self.log_path = log_path or EVENT_LOG_CSV
        self._ensure_file_exists()
        logger.debug(f"EventLogger initialized: {self.log_path}")
    
    def _ensure_file_exists(self) -> None:
        """Create CSV file with headers if it doesn't exist."""
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        
        if not self.log_path.exists():
            with open(self.log_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'timestamp',
                    'url',
                    'event_type',
                    'event_description',
                    'stage',
                    'success',
                    'event_data'
                ])
            logger.info(f"Created event log: {self.log_path}")
    
    def log_event(
        self,
        url: str,
        event_type: str,
        description: str,
        stage: str,
        success: Optional[bool] = None,
        data: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Log a processing event.
        
        Args:
            url: URL being processed
            event_type: Type of event (popup_detected, extraction_success, etc.)
            description: Human-readable description
            stage: Processing stage (loading, popup, extraction, saving)
            success: Whether the event/action succeeded
            data: Additional data as dict (will be JSON serialized)
        """
        try:
            with open(self.log_path, 'a', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    datetime.now().isoformat(),
                    url,
                    event_type,
                    description,
                    stage,
                    'yes' if success else 'no' if success is False else '',
                    json.dumps(data) if data else ''
                ])
            
            # Also log to debug logger
            logger.debug(f"[{stage}] {event_type}: {description}")
            
        except Exception as e:
            logger.error(f"Failed to log event: {e}")
    
    def log_page_load_started(self, url: str) -> None:
        """Log page load start."""
        self.log_event(url, 'page_load_started', 'Browser beginning navigation', 'loading')
    
    def log_page_load_complete(self, url: str, title: str = '') -> None:
        """Log successful page load."""
        self.log_event(
            url, 'page_load_complete', f'Page loaded successfully: {title[:50]}',
            'loading', True, {'title': title}
        )
    
    def log_page_load_timeout(self, url: str, timeout: int) -> None:
        """Log page load timeout."""
        self.log_event(
            url, 'page_load_timeout', f'Page load timed out after {timeout}s',
            'loading', False, {'timeout_seconds': timeout}
        )
    
    def log_page_load_error(self, url: str, error: str) -> None:
        """Log page load error."""
        self.log_event(
            url, 'page_load_error', f'Error loading page: {error}',
            'loading', False, {'error': error}
        )
    
    def log_popup_detected(self, url: str, popup_type: str, description: str) -> None:
        """Log popup detection."""
        self.log_event(
            url, 'popup_detected', f'Detected {popup_type}: {description}',
            'popup', data={'popup_type': popup_type}
        )
    
    def log_popup_handled(self, url: str, popup_type: str, method: str) -> None:
        """Log successful popup dismissal."""
        self.log_event(
            url, 'popup_handled', f'Successfully dismissed {popup_type} using {method}',
            'popup', True, {'popup_type': popup_type, 'method': method}
        )
    
    def log_popup_failed(self, url: str, popup_type: str, reason: str) -> None:
        """Log failed popup dismissal."""
        self.log_event(
            url, 'popup_failed', f'Failed to dismiss {popup_type}: {reason}',
            'popup', False, {'popup_type': popup_type, 'reason': reason}
        )
    
    def log_captcha_detected(self, url: str, captcha_type: str) -> None:
        """Log CAPTCHA detection."""
        self.log_event(
            url, 'captcha_detected', f'CAPTCHA detected: {captcha_type}',
            'popup', False, {'captcha_type': captcha_type}
        )
    
    def log_paywall_detected(self, url: str, paywall_type: str) -> None:
        """Log paywall detection."""
        self.log_event(
            url, 'paywall_detected', f'Paywall detected: {paywall_type}',
            'popup', False, {'paywall_type': paywall_type}
        )
    
    def log_extraction_started(self, url: str) -> None:
        """Log content extraction start."""
        self.log_event(url, 'extraction_started', 'Beginning content extraction', 'extraction')
    
    def log_extraction_success(
        self, url: str, extractor_name: str, word_count: int, char_count: int
    ) -> None:
        """Log successful extraction."""
        self.log_event(
            url, 'extraction_success',
            f'Extracted {word_count} words using {extractor_name}',
            'extraction', True,
            {'extractor': extractor_name, 'word_count': word_count, 'char_count': char_count}
        )
    
    def log_extraction_failed(self, url: str, reason: str) -> None:
        """Log failed extraction."""
        self.log_event(
            url, 'extraction_failed', f'Content extraction failed: {reason}',
            'extraction', False, {'reason': reason}
        )
    
    def log_save_started(self, url: str, filepath: str) -> None:
        """Log file save start."""
        self.log_event(
            url, 'save_started', f'Beginning save to {filepath}',
            'saving', data={'filepath': filepath}
        )
    
    def log_save_complete(self, url: str, filepath: str, size_bytes: int) -> None:
        """Log successful save."""
        self.log_event(
            url, 'save_complete', f'Successfully saved to {filepath}',
            'saving', True, {'filepath': filepath, 'size_bytes': size_bytes}
        )
    
    def log_save_failed(self, url: str, filepath: str, error: str) -> None:
        """Log failed save."""
        self.log_event(
            url, 'save_failed', f'Failed to save to {filepath}: {error}',
            'saving', False, {'filepath': filepath, 'error': error}
        )
    
    def log_processing_complete(self, url: str, duration_ms: int, success: bool) -> None:
        """Log completion of URL processing."""
        status = 'success' if success else 'failure'
        self.log_event(
            url, 'processing_complete', f'Processing completed with {status}',
            'complete', success, {'duration_ms': duration_ms, 'status': status}
        )
    
    def log_retry_attempt(self, url: str, attempt_number: int, max_attempts: int) -> None:
        """Log retry attempt."""
        self.log_event(
            url, 'retry_attempt', f'Retry {attempt_number}/{max_attempts}',
            'retry', data={'attempt': attempt_number, 'max_attempts': max_attempts}
        )
