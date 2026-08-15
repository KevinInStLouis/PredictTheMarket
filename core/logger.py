"""
Centralized Logging Configuration

Provides consistent logging across all modules.
Each module gets its own logger but shares the same configuration.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

# Default log directory - can be overridden
DEFAULT_LOG_DIR = Path("debugging")

# Log format: timestamp - module - level - message
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# Track configured loggers to avoid duplicates
_configured_loggers: set[str] = set()


def setup_logger(
    name: str,
    log_dir: Optional[Path] = None,
    level: int = logging.DEBUG,
    console_output: bool = True
) -> logging.Logger:
    """
    Set up a logger with both file and console handlers.
    
    Args:
        name: Logger name (typically __name__ from calling module)
        log_dir: Directory for log files (default: debugging/)
        level: Minimum log level to capture
        console_output: Also print to console?
    
    Returns:
        Configured logger instance
    """
    # Return existing logger if already configured
    if name in _configured_loggers:
        return logging.getLogger(name)
    
    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.handlers = []  # Clear any existing handlers
    
    # Ensure log directory exists
    log_path = log_dir or DEFAULT_LOG_DIR
    log_path.mkdir(parents=True, exist_ok=True)
    
    # File handler - writes to debugging/{name}.log
    # Use module name for log file (e.g., modules.gmail.downloader -> gmail.downloader.log)
    safe_name = name.replace('.', '_')
    log_file = log_path / f"{safe_name}.log"
    
    file_handler = logging.FileHandler(log_file, mode='a', encoding='utf-8')
    file_handler.setLevel(level)
    file_formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)
    
    # Console handler - prints to stdout
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)  # Console only shows INFO and above
        console_formatter = logging.Formatter('%(levelname)s: %(message)s')
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)
    
    # Mark as configured
    _configured_loggers.add(name)
    
    # Log session start marker
    logger.info("=" * 60)
    logger.info(f"Logger initialized: {name}")
    logger.info(f"Log file: {log_file}")
    
    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get an existing logger or create a basic one.
    
    Args:
        name: Logger name
    
    Returns:
        Logger instance
    """
    if name in _configured_loggers:
        return logging.getLogger(name)
    else:
        # Auto-setup if not configured
        return setup_logger(name)


def mark_session_start(logger: logging.Logger) -> None:
    """
    Add a visible marker in the log for new session starts.
    Call this at the beginning of main() or entry points.
    """
    logger.info("=" * 60)
    logger.info("NEW SESSION STARTED")
    logger.info("=" * 60)
