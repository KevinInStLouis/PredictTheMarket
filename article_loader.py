"""
Article loading utilities.
Supports: .txt, .md, .pdf, URLs

Debug logs are written to debugging/article_loader.log
"""
from __future__ import annotations
from pathlib import Path
from typing import Optional
import re
import logging


# =============================================================================
# DEBUGGING SETUP - Configure logging before anything else
# =============================================================================

def setup_debug_logging() -> logging.Logger:
    """
    Set up debug logging to a file in the debugging folder.
    
    Log file is named after this Python module (article_loader.log).
    Logs include timestamps, log level, and the message.
    
    Returns:
        Logger instance configured for this module
    """
    # Get the name of this script (without .py extension) for the log filename
    script_name = Path(__file__).stem  # e.g., "article_loader"
    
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
        
        # Log the start of a new session
        logger.info("=" * 60)
        logger.info("NEW SESSION STARTED")
        logger.info(f"Log file: {log_file.absolute()}")
    
    return logger


# Initialize the logger immediately when module loads
logger = setup_debug_logging()


# =============================================================================
# ARTICLE CLASS - Data structure for article content
# =============================================================================

class Article:
    """A news article or economic report."""
    
    def __init__(self, title: str, content: str, source: str, date: Optional[str] = None):
        """
        Initialize an Article object.
        
        Args:
            title: The article title
            content: Full text content of the article
            source: Filename or URL where article came from
            date: Optional publication date
        """
        self.title = title
        self.content = content
        self.source = source  # filename or URL
        self.date = date
        
        logger.debug(f"Created Article: title='{title[:50]}...', source='{source}', "
                    f"content_length={len(content)} chars")
    
    def summary(self, max_chars: int = 500) -> str:
        """
        Get a summary of the article.
        
        Args:
            max_chars: Maximum characters to include in summary
        
        Returns:
            Truncated article content with ellipsis if truncated
        """
        logger.debug(f"Generating summary (max_chars={max_chars})")
        text = self.content[:max_chars].replace("\n", " ")
        if len(self.content) > max_chars:
            text += "..."
        return text
    
    def to_prompt(self, max_chars: int = 8000) -> str:
        """
        Format article for LLM prompt.
        
        Args:
            max_chars: Maximum characters of content to include
        
        Returns:
            Formatted string with title, date, source, and content
        """
        logger.debug(f"Formatting article for prompt (max_chars={max_chars})")
        
        parts = []
        if self.title:
            parts.append(f"Title: {self.title}")
        if self.date:
            parts.append(f"Date: {self.date}")
        parts.append(f"Source: {self.source}")
        parts.append("")
        
        content = self.content
        original_length = len(content)
        if len(content) > max_chars:
            content = content[:max_chars] + "\n\n[Article truncated for length...]"
            logger.debug(f"Truncated content from {original_length} to {max_chars} chars")
        
        parts.append(content)
        
        result = "\n".join(parts)
        logger.debug(f"Formatted prompt length: {len(result)} chars")
        return result


# =============================================================================
# FILE LOADING FUNCTIONS - Load articles from various sources
# =============================================================================

def load_txt_file(path: Path) -> Article:
    """
    Load plain text file.
    
    Args:
        path: Path to the .txt file
    
    Returns:
        Article object with extracted title and content
    """
    logger.info(f"Loading text file: {path}")
    
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
        logger.debug(f"Read {len(content)} chars from file")
    except Exception as e:
        logger.error(f"Failed to read file {path}: {e}")
        raise
    
    # Try to extract title from first line or filename
    lines = content.split("\n")
    title = ""
    body_start = 0
    
    # Check first 10 lines for a title
    for i, line in enumerate(lines[:10]):
        line = line.strip()
        if line and not title:
            # Use first non-empty line as title if it looks like a title
            if len(line) < 200 and not line.startswith("http"):
                title = line
                body_start = i + 1
                logger.debug(f"Extracted title from line {i}: '{title[:50]}...'")
                break
    
    # If no title found, use filename as title
    if not title:
        title = path.stem.replace("_", " ").replace("-", " ").title()
        logger.debug(f"Using filename as title: '{title}'")
    
    body = "\n".join(lines[body_start:]).strip()
    logger.info(f"Loaded article: '{title[:50]}...' ({len(body)} chars body)")
    
    return Article(title=title, content=body, source=str(path))


def load_pdf_file(path: Path) -> Article:
    """
    Load PDF file (requires PyPDF2 or similar).
    
    Args:
        path: Path to the .pdf file
    
    Returns:
        Article object with extracted text content
    """
    logger.info(f"Loading PDF file: {path}")
    
    # Try to import PyPDF2
    try:
        import PyPDF2
        logger.debug("PyPDF2 imported successfully")
    except ImportError:
        logger.error("PyPDF2 not installed")
        raise ImportError("PyPDF2 required for PDF support. Install: pip install PyPDF2")
    
    # Extract text from all pages
    text_parts = []
    try:
        with open(path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            num_pages = len(reader.pages)
            logger.debug(f"PDF has {num_pages} pages")
            
            for page_num, page in enumerate(reader.pages, 1):
                page_text = page.extract_text() or ""
                text_parts.append(page_text)
                logger.debug(f"Extracted {len(page_text)} chars from page {page_num}")
    except Exception as e:
        logger.error(f"Failed to read PDF {path}: {e}")
        raise
    
    # Combine all pages
    content = "\n\n".join(text_parts)
    title = path.stem.replace("_", " ").replace("-", " ").title()
    
    logger.info(f"Loaded PDF: '{title}' ({len(content)} chars, {num_pages} pages)")
    
    return Article(title=title, content=content, source=str(path))


def load_from_url(url: str) -> Article:
    """
    Load article from URL (basic text extraction).
    
    Args:
        url: The URL to fetch
    
    Returns:
        Article object with extracted content
    """
    logger.info(f"Loading article from URL: {url}")
    
    import urllib.request
    from urllib.parse import urlparse
    
    # Set headers to mimic a browser
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.0"
    }
    
    try:
        req = urllib.request.Request(url, headers=headers)
        
        logger.debug("Sending HTTP request...")
        with urllib.request.urlopen(req, timeout=30) as response:
            html = response.read().decode("utf-8", errors="replace")
            logger.debug(f"Received {len(html)} chars HTML response")
    except Exception as e:
        logger.error(f"Failed to fetch URL {url}: {e}")
        raise
    
    # Remove script and style elements (they contain no article content)
    original_len = len(html)
    html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)
    logger.debug(f"Removed scripts/styles, HTML length: {original_len} -> {len(html)}")
    
    # Extract title from HTML
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if title_match:
        title = title_match.group(1).strip()
        logger.debug(f"Extracted title from HTML: '{title[:50]}...'")
    else:
        title = urlparse(url).netloc
        logger.debug(f"Using domain as title: '{title}'")
    
    # Extract text (very basic HTML stripping)
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text).strip()
    logger.debug(f"Extracted {len(text)} chars of text content")
    
    logger.info(f"Loaded from URL: '{title[:50]}...' ({len(text)} chars)")
    
    return Article(title=title, content=text, source=url)


def load_article(source: str | Path) -> Article:
    """
    Load article from file or URL.
    
    Args:
        source: Path to file (.txt, .pdf) or URL
    
    Returns:
        Article object
    
    Raises:
        FileNotFoundError: If file doesn't exist
        ValueError: If source type is unsupported
    """
    logger.info(f"Loading article from source: {source}")
    
    # Convert to string if Path object
    source_str = str(source)
    
    # Check if it's a URL
    if source_str.startswith("http://") or source_str.startswith("https://"):
        logger.debug("Detected URL source")
        return load_from_url(source_str)
    
    # It's a file path
    path = Path(source)
    
    # Check file exists
    if not path.exists():
        logger.error(f"File not found: {path}")
        raise FileNotFoundError(f"Article not found: {source}")
    
    logger.debug(f"File exists: {path.absolute()}")
    
    # Load based on extension
    suffix = path.suffix.lower()
    logger.debug(f"File extension: {suffix}")
    
    if suffix == ".pdf":
        return load_pdf_file(path)
    elif suffix in (".txt", ".md", ".html", ".htm"):
        return load_txt_file(path)
    else:
        # Try as text for unknown extensions
        logger.warning(f"Unknown extension '{suffix}', trying as text file")
        return load_txt_file(path)


def detect_articles(directory: Path) -> list[Path]:
    """
    Find all article files in a directory.
    
    Args:
        directory: Path to directory to search
    
    Returns:
        List of paths to article files (.txt, .md, .pdf)
    """
    logger.info(f"Detecting articles in directory: {directory}")
    
    if not directory.exists():
        logger.warning(f"Directory does not exist: {directory}")
        return []
    
    files = []
    for ext in ["*.txt", "*.md", "*.pdf"]:
        matches = list(directory.glob(ext))
        files.extend(matches)
        logger.debug(f"Found {len(matches)} files with pattern '{ext}'")
    
    result = sorted(files)
    logger.info(f"Total articles found: {len(result)}")
    
    return result
