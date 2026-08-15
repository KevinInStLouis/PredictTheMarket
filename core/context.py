"""
Shared Processing Context

All modules communicate by reading from and writing to a shared ProcessingContext.
This eliminates tight coupling between modules - they don't call each other directly,
they just read/write context fields.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Dict
from pathlib import Path
from datetime import datetime


@dataclass
class ProcessingContext:
    """
    Shared context passed through all processing stages.
    
    Think of this as a "blackboard" where modules post information
    for other modules to consume.
    
    Usage:
        ctx = ProcessingContext(url="https://example.com/article")
        
        # Browser module loads page
        ctx.raw_html = driver.page_source
        
        # Extractor module reads html, writes extracted text
        ctx.extracted_text = trafilatura.extract(ctx.raw_html)
        
        # Writer module saves to file
        ctx.output_path = writer.save(ctx.extracted_text)
    """
    
    # ==================== INPUT FIELDS ====================
    # These are set at the start and generally don't change
    
    url: str
    """The URL being processed."""
    
    source_email: Optional[str] = None
    """Email address that contained this link (if from Gmail)."""
    
    email_subject: Optional[str] = None
    """Subject of the email containing this link."""
    
    email_date: Optional[str] = None
    """Date of the email containing this link."""
    
    # ==================== STATE FIELDS ====================
    # These are updated as processing progresses
    
    browser_instance: Any = None
    """Reference to the active browser/driver (set by browser module)."""
    
    raw_html: Optional[str] = None
    """Raw HTML content of the loaded page."""
    
    page_title: Optional[str] = None
    """Title extracted from the page."""
    
    extracted_text: Optional[str] = None
    """Clean extracted article text (output of extractors)."""
    
    extractor_used: Optional[str] = None
    """Name of the extractor that successfully extracted content."""
    
    popups_encountered: list[str] = field(default_factory=list)
    """List of popup types that were detected and handled."""
    
    # ==================== OUTPUT FIELDS ====================
    
    output_path: Optional[Path] = None
    """Path where extracted content was saved."""
    
    success: bool = False
    """Whether processing completed successfully."""
    
    error_message: Optional[str] = None
    """Error message if processing failed."""
    
    error_stage: Optional[str] = None
    """Which stage failed (e.g., 'loading', 'extraction')."""
    
    # ==================== METADATA ====================
    
    started_at: datetime = field(default_factory=datetime.now)
    """When processing started."""
    
    completed_at: Optional[datetime] = None
    """When processing completed (success or failure)."""
    
    processing_time_ms: Optional[int] = None
    """Total processing time in milliseconds."""
    
    retry_count: int = 0
    """Number of retries attempted."""
    
    # ==================== PLUGIN STORAGE ====================
    # Private namespace for plugins to store their own data
    
    _plugin_data: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    def set_plugin_data(self, plugin_name: str, key: str, value: Any) -> None:
        """
        Store plugin-specific data without polluting main context.
        
        Args:
            plugin_name: Name of the plugin (e.g., 'browser', 'extractor')
            key: Data key
            value: Data value
        """
        if plugin_name not in self._plugin_data:
            self._plugin_data[plugin_name] = {}
        self._plugin_data[plugin_name][key] = value
    
    def get_plugin_data(self, plugin_name: str, key: str, default: Any = None) -> Any:
        """
        Retrieve plugin-specific data.
        
        Args:
            plugin_name: Name of the plugin
            key: Data key
            default: Default value if not found
        
        Returns:
            Stored value or default
        """
        return self._plugin_data.get(plugin_name, {}).get(key, default)
    
    def mark_complete(self, success: bool = True) -> None:
        """
        Mark processing as complete and record timing.
        
        Args:
            success: Whether processing succeeded
        """
        self.completed_at = datetime.now()
        self.success = success
        
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.processing_time_ms = int(delta.total_seconds() * 1000)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert context to dictionary (for logging/serialization).
        
        Returns:
            Dictionary representation of context
        """
        return {
            'url': self.url,
            'source_email': self.source_email,
            'email_subject': self.email_subject,
            'success': self.success,
            'error_message': self.error_message,
            'error_stage': self.error_stage,
            'extractor_used': self.extractor_used,
            'output_path': str(self.output_path) if self.output_path else None,
            'processing_time_ms': self.processing_time_ms,
            'retry_count': self.retry_count,
        }
