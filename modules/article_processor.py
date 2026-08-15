"""
Article Processor Module

Processes articles.txt using LLM-powered analysis for stock market insights.
Uses the existing LLM client for intelligent extraction and analysis.
"""
from __future__ import annotations

import json
import re
import socket
import time
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Optional, Dict, Any
from datetime import datetime

from core.logger import get_logger
import config
from llm_router import get_router

logger = get_logger("article_processor")


@dataclass
class ProcessedArticle:
    """Structured representation of a processed article."""
    title: str
    source: str
    date: Optional[str]
    content: str
    companies_mentioned: List[Dict[str, Any]]  # [{"name": "", "ticker": "", "sentiment": ""}]
    themes: List[str]
    macro_indicators: List[str]
    sentiment: str  # "bullish", "bearish", "neutral"
    relevance_score: int  # 1-10
    summary: str
    raw_text_start: str  # First 200 chars for reference


@dataclass
class ProcessingConfig:
    """Toggles and limits for article processing."""
    # Chunking
    max_chunk_size: int = 10000
    chunk_size_warn_threshold: int = 9000
    max_chunks_to_segment: int = 0  # 0 = unlimited
    # Segmentation
    segmentation_max_tokens: int = 1024  # was 4096
    # Article content limits
    max_article_content_length: int = 4000  # was 6000
    truncate_oversized: bool = True
    # Processing limits
    max_articles_to_segment: int = 0  # 0 = unlimited
    max_articles_to_analyze: int = 0  # 0 = unlimited
    # Analysis depth
    analysis_max_tokens: int = 512  # was 1024
    simple_analysis: bool = True  # fewer fields, shorter prompts
    # Question generation mode
    question_gen_mode: str = "single_llm"  # default to single for speed
    skip_question_gen: bool = False
    # Staging / resume
    save_stages: bool = True  # write intermediate JSONL between stages
    stages_dir: str = "debugging/stages"
    # Debugging
    enable_size_debugging: bool = True
    log_every_llm_call: bool = True
    save_failed_raw_chunks: bool = True


class ArticleProcessor:
    """
    Main processor for articles.txt using LLM-powered analysis.
    """
    
    def __init__(self, llm_client=None, config: Optional[ProcessingConfig] = None):
        """
        Initialize the processor.
        
        Args:
            llm_client: Optional LLM client. If None, will import from llm_client module.
            config: ProcessingConfig with toggles and limits.
        """
        self.llm_client = llm_client
        self.cfg = config or ProcessingConfig()
        self.articles: List[ProcessedArticle] = []
        self.raw_articles: List[Dict[str, str]] = []
        self.llm_available = self._check_llm_connection()
        self._debug_stats = {
            "chunks_created": 0,
            "chunks_oversized": 0,
            "articles_segmented": 0,
            "articles_analyzed": 0,
            "articles_failed": 0,
            "llm_calls_made": 0,
            "llm_calls_failed": 0,
            "total_llm_time_ms": 0,
            "questions_generated": 0,
            "questions_failed": 0,
            "truncated_articles": 0,
        }
        logger.info(f"ArticleProcessor initialized (LLM available: {self.llm_available})")
        logger.info(f"ProcessingConfig: {self.cfg}")
    
    def _size_debug(self, label: str, text: str, threshold: int = 0):
        """Log size metrics for a text blob."""
        if not self.cfg.enable_size_debugging:
            return
        chars = len(text)
        words = len(text.split())
        msg = f"SIZE [{label}] chars={chars} words={words}"
        if threshold and chars > threshold:
            logger.warning(f"{msg}  >>> EXCEEDS threshold={threshold}")
        else:
            logger.debug(msg)
    
    def _log_debug_stats(self):
        """Dump accumulated debug stats."""
        logger.info("=" * 60)
        logger.info("PROCESSING DEBUG STATS")
        for k, v in self._debug_stats.items():
            logger.info(f"  {k}: {v}")
        logger.info("=" * 60)
    
    def _check_llm_connection(self) -> bool:
        """Check if Ollama is running and accessible."""
        try:
            import requests
            # Try to connect using the configured URL
            url = config.OLLAMA_URL
            logger.debug(f"Checking Ollama at {url}")
            
            # Quick health check - Ollama tags endpoint
            base_url = url.replace('/api/generate', '')
            response = requests.get(f"{base_url}/api/tags", timeout=5)
            if response.status_code == 200:
                logger.info(f"Ollama connection successful")
                return True
            return False
                
        except requests.exceptions.ConnectionError as e:
            logger.warning(f"Cannot connect to Ollama at {config.OLLAMA_URL}")
            return False
        except Exception as e:
            logger.warning(f"LLM connection check failed: {e}")
            return False
    
    def get_connection_help(self) -> str:
        """Return help message for connection issues."""
        return """
================================================================================
Ollama Connection Error
================================================================================

Could not connect to Ollama at: {url}

To use the Article Processor, you need:

1. Ollama running on the configured host/port
2. The server accessible on the network

Steps to fix:
--------------
1. Verify Ollama is running on the remote host
2. Check that the host is reachable from this machine
3. Ensure the correct model is pulled on the Ollama server

Or update the URL in config.py:
   OLLAMA_URL = "http://YOUR_HOST:11434/api/generate"

Current config: {url}
================================================================================
""".format(url=config.OLLAMA_URL)
    
    def _get_llm_client(self):
        """Lazy load LLM client if not provided."""
        if self.llm_client is None:
            from llm_client import _post
            self.llm_client = _post
        return self.llm_client
    
    def _decode_mime_header(self, text: str) -> str:
        """Decode RFC 2047 MIME encoded-words like =?utf-8?B?SGVsbG8=?=."""
        import base64
        decoded = []
        pattern = re.compile(r'=\?([^?]+)\?([BbQq])\?([^?]+)\?=')
        pos = 0
        for m in pattern.finditer(text):
            decoded.append(text[pos:m.start()])
            charset, encoding, data = m.group(1), m.group(2).upper(), m.group(3)
            try:
                if encoding == 'B':
                    decoded.append(base64.b64decode(data).decode(charset, errors='replace'))
                else:
                    # Quoted-printable not handled for now
                    decoded.append(data)
            except Exception:
                decoded.append(m.group(0))
            pos = m.end()
        decoded.append(text[pos:])
        return ''.join(decoded).strip()
    
    def _is_cruft_line(self, line: str) -> bool:
        """Detect newsletter/header cruft that isn't a real title."""
        stripped = line.strip().lower()
        cruft_patterns = [
            r'^={4,}\s*$',       # separator lines
            r'^-{4,}$',           # dashed separators
            r'^\*+$',             # asterisk lines
            r'^view online',       # newsletter links
            r'^signup',            # signup prompts
            r'^unsubscribe',       # unsubscribe links
            r'^update preferences',
            r'^privacy policy',
            r'^terms of service',
            r'^forward this email',
            r'^add us to your address book',
            r'^\s*$',              # empty lines
            r'^skip to main content',
            r'^search$',           # standalone "search"
            r'^searchclose',
            r'^sign up$',
            r'^subscribe$',
            r'^share this article',
            r'^share$',
            r'^license this article',
            r'^license$',
            r'^set preferred source',
            r'^add us on google',
            r'^advertise$',
            r'^contact us$',
            r'^manage account$',
            r'^jobs$',
            r'^press center$',
            r'^user agreement$',
            r'^your california privacy rights',
            r'^ad choices$',
            r'^all rights reserved',
            r'^site map$',
            r'^accessibility help$',
            r'^archive$',
            r'^rss$',
            r'^editorial standards$',
            r'^explore our brands',
            r'^deep dive$',
            r'^podcasts$',
            r'^library$',
            r'^events$',
            r'^press releases$',
            r'^topics$',
            r'^operations$',
            r'^marketing$',
            r'^technology$',
            r'^dtc$',
            r'^distressed retail$',
            r'^department stores$',
            r'^executives$',
            r'^financial news$',
            r'^trends$',
            r'^e-commerce$',
            r'^reviews and guides',
            r'^reviews$',
            r'^buying guides$',
            r'^streaming guides$',
            r'^wearables$',
            r'^coupons$',
            r'^gift guides$',
            r'^faq$',
            r'^livestreams$',
            r'^travel$',
            r'^keep up with the story',
            r'^email:$',
            r'^work email address$',
            r'^brought to you by',
            r'^sponsored content',
            r'^more from \w+',
            r'^[|\-/\\]+$',        # just "|", "-", "/"
            r'^\W+$',              # only punctuation/symbols
            r'^\w+(?:\s+\w+){0,2}\s+dive$',  # "CX Dive", "Supply Chain Dive", etc.
            r'^informa tech target',
            r'^retail dive$',
            r'^ciodive$',
            r'^\w+ staff$',       # "WIRED Staff"
            r'^\w+ education$',
            r'^© \d{4}',
            r'^ac \d{4}',
            r'^operations\s+marketing\s+technology',  # dense nav string
        ]
        for pat in cruft_patterns:
            if re.match(pat, stripped):
                return True
        return False
    
    def _is_weak_title(self, line: str) -> bool:
        """Detect lines that are dates, boilerplate, or otherwise poor titles."""
        stripped = line.strip()
        weak_patterns = [
            r'^published\s+\w+\s+\d{1,2},?\s+\d{4}$',  # "Published May 22, 2026"
            r'^\w+\s+\d{1,2},?\s+\d{4}$',               # "May 22, 2026"
            r'^\d{1,2}/\d{1,2}/\d{4}$',                   # "5/22/2026"
            r'^\d{4}-\d{2}-\d{2}$',                       # "2026-05-22"
            r'^view online',                               # "View online | Signup"
            r'^\?{3,}$',                                   # "???"
            r'^skip to main content',                      # nav
            r'logo$',                                      # "Informa Tech Target Logo"
            r'^search$',                                   # standalone search
            r'^sign up$',
            r'^subscribe$',
            r'^\w+\s+dive$',                               # "CIO Dive", "Retail Dive"
            r'^by\s+\w+\s+\w+$',                           # "By John Smith"
            r'^\w+\s+\w+\'s\s+headshot$',                 # "Cara Salpini's headshot"
            r'^senior editor$',
            r'^art direction & design',
            r'^illustration',
            r'^interactive design & development',
            r'^[|\-/\\]+$',                                # just "|", "-", "/"
            r'^\W+$',                                      # only punctuation/symbols
        ]
        for pat in weak_patterns:
            if re.match(pat, stripped, re.IGNORECASE):
                return True
        return False
    
    def _clean_article_content(self, text: str) -> str:
        """Strip navigation, footers, ads, and other non-content boilerplate."""
        # HARD CUT: truncate at the first known footer/sidebar marker
        footer_markers = [
            r'purchase licensing rights',
            r'filed under:',
            r'get the free newsletter',
            r'subscribe to .*? for top news',
            r'most popular',
            r'library resources',
            r'company announcements',
            r'what we\'re reading',
            r'editors\' picks',
            r'latest in marketing',
            r'view all \| post a press release',
            r'view all \| promote an event',
            r'industry intel',
            r'related publications',
            r'this website is owned and operated by',
            r'privacy policy \| terms of use',
            r'cookie preferences / do not sell',
            r'© \d{4} .*? all rights reserved',
            r'retail dive news delivered to your inbox',
            r'get the free daily newsletter',
            r'daily dive newsletter example',
            r'^={4,}\s*$',
        ]
        earliest_pos = len(text)
        for marker in footer_markers:
            m = re.search(marker, text, re.IGNORECASE)
            if m:
                earliest_pos = min(earliest_pos, m.start())
        if earliest_pos < len(text):
            text = text[:earliest_pos].strip()
        
        # Strip contiguous blocks of nav/footer lines by removing known patterns
        lines = text.splitlines()
        cleaned = []
        for line in lines:
            stripped = line.strip()
            if self._is_cruft_line(stripped):
                continue
            cleaned.append(line)
        text = "\n".join(cleaned)
        
        # Aggressive regex block removals (multi-line)
        text = re.sub(r'(?i)\bMore From \w+\b.*?(?=\n\n|\Z)', '', text, flags=re.DOTALL)
        text = re.sub(r'(?i)\bKeep up with the story.*?\n\n', '', text, flags=re.DOTALL)
        text = re.sub(r'(?i)BROUGHT TO YOU BY.*?(?=\n\n|\Z)', '', text, flags=re.DOTALL)
        text = re.sub(r'(?i)\bAc \d{4} Cond.*?Ad Choices', '', text, flags=re.DOTALL)
        text = re.sub(r'(?i)\b© \d{4}.*?Ad Choices', '', text, flags=re.DOTALL)
        text = re.sub(r'(?i)\bWIRED is obsessed.*?(?=\n\n|\Z)', '', text, flags=re.DOTALL)
        text = re.sub(r'(?i)\bSubscribe\s*Newsletters\s*Livestreams.*?(?=\n\n|\Z)', '', text, flags=re.DOTALL)
        # Strip lines that are just photo credits / captions
        text = re.sub(r'(?im)^.*\s+headshot\s*$', '', text)
        text = re.sub(r'(?im)^A skeleton .*?\bRetail Dive\s*$', '', text)
        text = re.sub(r'(?im)^A giant skeleton .*?\bRetail Dive\s*$', '', text)
        text = re.sub(r'(?im)^Skeletons .*?\bRetail Dive\s*$', '', text)
        text = re.sub(r'(?im)^A group of skeletons .*?\bRetail Dive\s*$', '', text)
        text = re.sub(r'(?im)^.*\bNaomi Eide/Retail Dive\s*$', '', text)
        # Collapse excessive blank lines
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()
    
    def _fast_segment_by_separators(self, text: str) -> Optional[List[Dict[str, str]]]:
        """
        Fast non-LLM segmentation for pre-formatted articles with separator lines.
        Looks for '====' or '----' separator blocks.
        Merges metadata-only parts with their content-only neighbors.
        Returns articles list or None if no separators found.
        """
        if not re.search(r'\n[=-]{4,}\s*\n', text):
            logger.debug("No separator lines found; falling back to LLM segmentation")
            return None
        
        logger.info("Fast separator-based segmentation detected")
        parts = re.split(r'\n[=-]{4,}\s*\n', text)
        articles = []
        seen_titles: set[str] = set()
        pending_meta: Optional[Dict[str, str]] = None
        
        for part in parts:
            part = part.strip()
            if not part or len(part) < 10:
                continue
            
            lines = part.splitlines()
            
            # Join MIME continuation lines (e.g., TITLE: wrapped across lines)
            merged_lines: List[str] = []
            for line in lines:
                stripped = line.strip()
                if merged_lines and re.match(r'=\?[^?]+\?[BbQq]\?', stripped) and merged_lines[-1].strip().endswith('?='):
                    merged_lines[-1] = merged_lines[-1] + ' ' + stripped
                else:
                    merged_lines.append(line)
            lines = merged_lines
            
            has_title_header = False
            explicit_title = "Unknown"
            source = "Unknown"
            raw_lines: List[str] = []
            
            for line in lines:
                stripped = line.strip()
                if not stripped:
                    continue
                if self._is_cruft_line(stripped):
                    continue
                if stripped.upper().startswith("SOURCE:") or stripped.upper().startswith("URL:"):
                    source = stripped.split(":", 1)[1].strip() if ":" in stripped else source
                    continue
                if stripped.upper().startswith("TITLE:"):
                    has_title_header = True
                    explicit_title = self._decode_mime_header(stripped.split(":", 1)[1].strip())
                    continue
                raw_lines.append(self._decode_mime_header(stripped))
            
            # Determine title
            if has_title_header:
                title = explicit_title
            elif pending_meta and raw_lines:
                title = pending_meta.get("title", "Unknown")
                if source == "Unknown":
                    source = pending_meta.get("source", "Unknown")
                pending_meta = None
            else:
                title = "Unknown"
                for candidate in raw_lines:
                    if not self._is_weak_title(candidate):
                        title = candidate[:150]
                        break
                if title == "Unknown" and raw_lines:
                    title = raw_lines[0][:150]
            
            # Remove auto-detected title line from raw_lines
            if not has_title_header and title != "Unknown" and raw_lines:
                if raw_lines[0] == title or raw_lines[0].startswith(title):
                    raw_lines = raw_lines[1:]
            
            # Merge title continuations (e.g., "AI OF A" + "THOUSAND FACES")
            if title != "Unknown" and raw_lines:
                first = raw_lines[0].strip()
                if first.isupper() and len(first) <= 40 and not any(c in first for c in '.!?'):
                    title = f"{title} {first}"
                    raw_lines = raw_lines[1:]
            
            content = "\n".join(raw_lines).strip()
            content = self._clean_article_content(content)
            
            # If this part has a title but almost no content, treat it as metadata
            if title != "Unknown" and len(content) < 30:
                pending_meta = {"title": title, "source": source}
                continue
            
            if len(content) < 30:
                pending_meta = None
                continue
            
            if title in seen_titles:
                logger.debug(f"Skipping duplicate article: {title[:60]}")
                continue
            seen_titles.add(title)
            
            content = self._decode_mime_header(content)
            
            articles.append({
                "title": title,
                "source": source,
                "date": None,
                "content": content,
            })
            pending_meta = None
        
        logger.info(f"Fast segmentation extracted {len(articles)} unique articles")
        return articles if articles else None
    
    def segment_articles(self, text: str) -> List[Dict[str, str]]:
        """
        Segment concatenated text into individual articles.
        Tries fast separator-based parsing first, falls back to LLM.
        """
        logger.info(f"Segmenting articles from text ({len(text)} chars)")
        self._size_debug("segment_input", text)
        
        # Stage 1a: Try fast non-LLM segmentation
        fast_result = self._fast_segment_by_separators(text)
        if fast_result is not None:
            self._debug_stats["articles_segmented"] += len(fast_result)
            logger.info(f"Extracted {len(fast_result)} total articles via fast parser")
            return fast_result
        
        # Stage 1b: LLM-based segmentation fallback
        logger.info("Falling back to LLM-based segmentation")
        max_chunk = self.cfg.max_chunk_size
        articles = []
        
        chunks = self._chunk_text(text, max_chunk)
        logger.info(f"Split text into {len(chunks)} chunks for processing")
        
        chunk_limit = self.cfg.max_chunks_to_segment or len(chunks)
        chunks_to_process = chunks[:chunk_limit]
        if chunk_limit < len(chunks):
            logger.warning(f"Only processing {chunk_limit}/{len(chunks)} chunks due to max_chunks_to_segment limit")
        
        for i, chunk in enumerate(chunks_to_process):
            logger.info(f"Processing chunk {i+1}/{len(chunks_to_process)} (original {i+1}/{len(chunks)})...")
            t0 = time.perf_counter()
            chunk_articles = self._extract_articles_from_chunk(chunk)
            dt_ms = round((time.perf_counter() - t0) * 1000, 1)
            
            if chunk_articles:
                articles.extend(chunk_articles)
                logger.info(f"  Found {len(chunk_articles)} articles in chunk {i+1} ({dt_ms}ms)")
            else:
                logger.warning(f"  No articles extracted from chunk {i+1} ({dt_ms}ms)")
                if self.cfg.save_failed_raw_chunks:
                    debug_path = Path(f"debugging/failed_chunk_{i+1}_{datetime.now().strftime('%H%M%S')}.txt")
                    debug_path.write_text(chunk, encoding="utf-8")
                    logger.info(f"  Saved failed chunk to {debug_path}")
            
            # Respect max_articles_to_segment limit
            if self.cfg.max_articles_to_segment and len(articles) >= self.cfg.max_articles_to_segment:
                logger.info(f"Reached max_articles_to_segment limit ({self.cfg.max_articles_to_segment})")
                articles = articles[:self.cfg.max_articles_to_segment]
                break
        
        self._debug_stats["articles_segmented"] += len(articles)
        logger.info(f"Extracted {len(articles)} total articles from text")
        return articles
    
    def _chunk_text(self, text: str, max_size: int) -> List[str]:
        """
        Split text into chunks at natural boundaries (blank lines, headers).
        
        Args:
            text: Full text to chunk
            max_size: Maximum chunk size in characters
            
        Returns:
            List of text chunks
        """
        self._size_debug("chunk_input", text, self.cfg.chunk_size_warn_threshold)
        
        chunks = []
        current_chunk = []
        current_size = 0
        
        # Split by paragraphs (blank lines)
        paragraphs = re.split(r'\n\s*\n', text)
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
                
            para_size = len(para) + 2  # +2 for newlines
            
            # If single paragraph exceeds max, split it further
            if para_size > max_size:
                if current_chunk:
                    chunks.append('\n\n'.join(current_chunk))
                    current_chunk = []
                    current_size = 0
                # Split long paragraph into sentences
                sentences = re.split(r'(?<=[.!?])\s+', para)
                temp_chunk = []
                temp_size = 0
                for sent in sentences:
                    if temp_size + len(sent) > max_size and temp_chunk:
                        chunks.append(' '.join(temp_chunk))
                        temp_chunk = [sent]
                        temp_size = len(sent)
                    else:
                        temp_chunk.append(sent)
                        temp_size += len(sent) + 1
                if temp_chunk:
                    chunks.append(' '.join(temp_chunk))
            # Otherwise add to current chunk
            elif current_size + para_size > max_size and current_chunk:
                chunks.append('\n\n'.join(current_chunk))
                current_chunk = [para]
                current_size = para_size
            else:
                current_chunk.append(para)
                current_size += para_size
        
        if current_chunk:
            chunks.append('\n\n'.join(current_chunk))
        
        # Size audit
        for i, ch in enumerate(chunks):
            self._size_debug(f"chunk_{i+1}/{len(chunks)}", ch, self.cfg.chunk_size_warn_threshold)
            if len(ch) > max_size:
                logger.error(f"chunk_{i+1} STILL OVERSIZED: {len(ch)} > {max_size}")
                self._debug_stats["chunks_oversized"] += 1
        
        self._debug_stats["chunks_created"] += len(chunks)
        logger.info(f"Chunking complete: {len(chunks)} chunks from {len(text)} chars")
        return chunks
    
    def _extract_articles_from_chunk(self, chunk: str, max_retries: int = 2) -> List[Dict[str, str]]:
        """
        Use LLM to extract individual articles from a text chunk.
        Lightweight mode: just titles and content boundaries.
        """
        max_tok = self.cfg.segmentation_max_tokens
        
        system_prompt = (
            "Segment this text into distinct news articles. "
            "Return a JSON array of objects with only 'title' and 'content' fields. "
            "Skip ads, footers, and navigation. Keep content concise. "
            "If no articles found, return []."
        )
        
        user_prompt = f"Segment into articles:\n---\n{chunk}\n---\nReturn JSON array."
        
        last_error = None
        for attempt in range(max_retries + 1):
            t0 = time.perf_counter()
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    max_tokens=max_tok,
                    temperature=0.1
                )
                dt_ms = round((time.perf_counter() - t0) * 1000, 1)
                self._debug_stats["total_llm_time_ms"] += dt_ms
                if self.cfg.log_every_llm_call:
                    logger.info(f"Segmentation LLM call took {dt_ms}ms (tokens={max_tok})")
                
                json_match = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group(1)
                else:
                    json_str = response.strip()
                
                if not json_str.startswith('['):
                    array_match = re.search(r'(\[.*\])', json_str, re.DOTALL)
                    if array_match:
                        json_str = array_match.group(1)
                
                articles = json.loads(json_str)
                logger.debug(f"Extracted {len(articles)} articles from chunk")
                return articles
                
            except json.JSONDecodeError as e:
                last_error = f"JSON parse error: {e}"
                if attempt < max_retries:
                    logger.warning(f"JSON parse failed, retrying... (attempt {attempt + 1}/{max_retries + 1})")
                    continue
                logger.error(f"Failed to parse LLM response as JSON: {e}")
                return []
            except Exception as e:
                last_error = str(e)
                dt_ms = round((time.perf_counter() - t0) * 1000, 1)
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"Segmentation LLM call FAILED ({dt_ms}ms): {e}")
                if attempt < max_retries:
                    logger.warning(f"Retrying... (attempt {attempt + 2}/{max_retries + 1})")
                    continue
                logger.error(f"Error extracting articles after {max_retries + 1} attempts: {e}")
                return []
        
        return []
    
    def analyze_article(self, article: Dict[str, str], max_retries: int = 1) -> Optional[ProcessedArticle]:
        """
        Analyze a single article for stock market relevance.
        Simple mode: fewer fields, shorter output, faster inference.
        """
        title = article.get('title', 'Unknown')[:60]
        logger.info(f"Analyzing article: {title}...")
        
        content = article.get('content', '')
        original_len = len(content)
        self._size_debug(f"analyze_content[{title}]", content, self.cfg.max_article_content_length)
        
        if original_len > self.cfg.max_article_content_length:
            if self.cfg.truncate_oversized:
                content = content[:self.cfg.max_article_content_length] + "..."
                self._debug_stats["truncated_articles"] += 1
                logger.warning(f"Article '{title}' truncated: {original_len} -> {self.cfg.max_article_content_length}")
            else:
                logger.error(f"Article '{title}' oversized ({original_len}). Skipping.")
                self._debug_stats["articles_failed"] += 1
                return None
        
        max_tok = self.cfg.analysis_max_tokens
        
        if self.cfg.simple_analysis:
            system_prompt = (
                "You are a financial analyst. Read the article and return JSON with: "
                "companies_mentioned (list of {name, ticker, sentiment}), "
                "themes (list of keywords), sentiment (bullish/bearish/neutral), "
                "relevance_score (1-10), summary (1 sentence). "
                "Return ONLY JSON."
            )
            user_prompt = f"Article:\n{content}\n\nReturn JSON analysis."
        else:
            system_prompt = """You are a financial analyst specializing in extracting stock market insights from news articles.

Analyze the provided article and extract the following information as JSON:

{
  "companies_mentioned": [{"name": "", "ticker": "", "sentiment": "positive|negative|neutral"}],
  "themes": ["macro themes"],
  "macro_indicators": ["indicators"],
  "sentiment": "bullish|bearish|neutral",
  "relevance_score": 1-10,
  "summary": "2-3 sentence summary"
}

Return ONLY valid JSON."""
            user_prompt = f"""Title: {article.get('title', 'Unknown')}
Source: {article.get('source', 'Unknown')}
Date: {article.get('date', 'Unknown')}

Content:
{content}

Analyze this article for stock market insights."""

        last_error = None
        for attempt in range(max_retries + 1):
            t0 = time.perf_counter()
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    max_tokens=max_tok,
                    temperature=0.1
                )
                dt_ms = round((time.perf_counter() - t0) * 1000, 1)
                self._debug_stats["total_llm_time_ms"] += dt_ms
                
                if self.cfg.log_every_llm_call:
                    logger.info(f"LLM analyze call took {dt_ms}ms for '{title}' (tokens={max_tok})")
                
                json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group(1)
                else:
                    json_str = response.strip()
                
                if not json_str.startswith('{'):
                    obj_match = re.search(r'(\{.*\})', json_str, re.DOTALL)
                    if obj_match:
                        json_str = obj_match.group(1)
                
                analysis = json.loads(json_str)
                
                processed = ProcessedArticle(
                    title=article.get('title', 'Unknown'),
                    source=article.get('source', 'Unknown'),
                    date=article.get('date'),
                    content=content,
                    companies_mentioned=analysis.get('companies_mentioned', []),
                    themes=analysis.get('themes', []),
                    macro_indicators=analysis.get('macro_indicators', []),
                    sentiment=analysis.get('sentiment', 'neutral'),
                    relevance_score=analysis.get('relevance_score', 5),
                    summary=analysis.get('summary', ''),
                    raw_text_start=content[:200]
                )
                
                self._debug_stats["articles_analyzed"] += 1
                logger.debug(f"Successfully analyzed: {processed.title}")
                return processed
                
            except json.JSONDecodeError as e:
                last_error = f"JSON parse error: {e}"
                if attempt < max_retries:
                    logger.warning(f"JSON parse failed for '{title}', retrying...")
                    continue
                logger.error(f"Error analyzing article after retries: {e}")
                self._debug_stats["articles_failed"] += 1
                return None
            except Exception as e:
                last_error = str(e)
                dt_ms = round((time.perf_counter() - t0) * 1000, 1)
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"LLM call FAILED ({dt_ms}ms) for '{title}': {e}")
                if attempt < max_retries:
                    logger.warning(f"Retrying... (attempt {attempt + 2}/{max_retries + 1})")
                    continue
                logger.error(f"Error analyzing article after {max_retries + 1} attempts: {e}")
                self._debug_stats["articles_failed"] += 1
                return None
        
        return None
    
    def _save_stage(self, name: str, data: Any):
        """Save intermediate results for debugging/resume."""
        if not self.cfg.save_stages:
            return
        stage_dir = Path(self.cfg.stages_dir)
        stage_dir.mkdir(parents=True, exist_ok=True)
        path = stage_dir / f"{name}_{datetime.now().strftime('%H%M%S')}.jsonl"
        with open(path, 'w', encoding='utf-8') as f:
            if isinstance(data, list):
                for item in data:
                    f.write(json.dumps(item, default=str) + '\n')
            else:
                f.write(json.dumps(data, default=str) + '\n')
        logger.info(f"Saved stage '{name}' to {path}")
    
    def process_file(self, file_path: Path) -> List[ProcessedArticle]:
        """
        Process the entire articles.txt file in stages.
        
        Args:
            file_path: Path to articles.txt
            
        Returns:
            List of ProcessedArticle objects
        """
        logger.info(f"Processing file: {file_path}")
        
        if not self.llm_available:
            print(self.get_connection_help())
            logger.error("Ollama not available - cannot process articles")
            return []
        
        if not file_path.exists():
            logger.error(f"File not found: {file_path}")
            return []
        
        raw_text = file_path.read_text(encoding='utf-8')
        logger.info(f"Read {len(raw_text)} characters from file")
        self._size_debug("process_file_input", raw_text)
        
        # Stage 1: Segment
        logger.info("=" * 40)
        logger.info("STAGE 1: SEGMENTATION")
        logger.info("=" * 40)
        raw_articles = self.segment_articles(raw_text)
        self.raw_articles = raw_articles
        self._save_stage("01_segmented", raw_articles)
        
        if not raw_articles:
            logger.warning("No articles extracted from file")
            print("\nNo articles could be extracted.")
            self._log_debug_stats()
            return []
        
        # Stage 2: Analyze
        logger.info("=" * 40)
        logger.info("STAGE 2: ANALYSIS")
        logger.info("=" * 40)
        processed = []
        limit = self.cfg.max_articles_to_analyze or len(raw_articles)
        total = min(limit, len(raw_articles))
        logger.info(f"Will analyze {total} articles (limit={self.cfg.max_articles_to_analyze}, available={len(raw_articles)})")
        
        for i, article in enumerate(raw_articles[:total], 1):
            logger.info(f"Analyzing article {i}/{total}: {article.get('title', 'Unknown')[:50]}")
            result = self.analyze_article(article)
            if result:
                processed.append(result)
                self._save_stage("02_analyzed", asdict(result))
        
        self.articles = processed
        logger.info(f"Successfully processed {len(processed)}/{total} articles")
        self._log_debug_stats()
        return processed
    
    def save_results(self, output_dir: Path) -> Dict[str, Path]:
        """
        Save processed articles to output files.
        
        Args:
            output_dir: Directory to save results
            
        Returns:
            Dict of output file paths
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Saving results to: {output_dir}")
        
        output_files = {}
        
        # 1. Full processed articles (JSONL)
        jsonl_path = output_dir / "processed_articles.jsonl"
        with open(jsonl_path, 'w', encoding='utf-8') as f:
            for article in self.articles:
                f.write(json.dumps(asdict(article), default=str) + '\n')
        output_files['jsonl'] = jsonl_path
        logger.info(f"Saved {len(self.articles)} articles to {jsonl_path}")
        
        # 2. Stock mentions (CSV)
        stock_data = []
        for article in self.articles:
            for company in article.companies_mentioned:
                stock_data.append({
                    'ticker': company.get('ticker', 'N/A'),
                    'company_name': company.get('name', 'Unknown'),
                    'article_title': article.title,
                    'source': article.source,
                    'date': article.date or 'Unknown',
                    'sentiment': company.get('sentiment', 'neutral'),
                    'article_sentiment': article.sentiment,
                    'relevance_score': article.relevance_score,
                    'themes': ', '.join(article.themes),
                    'summary': article.summary
                })
        
        if stock_data:
            import csv
            stock_path = output_dir / "stock_mentions.csv"
            with open(stock_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=stock_data[0].keys())
                writer.writeheader()
                writer.writerows(stock_data)
            output_files['stock_csv'] = stock_path
            logger.info(f"Saved {len(stock_data)} stock mentions to {stock_path}")
        
        # 3. Theme analysis (CSV)
        from collections import defaultdict
        theme_stats = defaultdict(lambda: {'count': 0, 'sentiments': [], 'articles': []})
        
        for article in self.articles:
            for theme in article.themes:
                theme_stats[theme]['count'] += 1
                theme_stats[theme]['sentiments'].append(article.sentiment)
                theme_stats[theme]['articles'].append(article.title)
        
        theme_data = []
        for theme, stats in sorted(theme_stats.items(), key=lambda x: x[1]['count'], reverse=True):
            sentiments = stats['sentiments']
            bullish = sentiments.count('bullish')
            bearish = sentiments.count('bearish')
            neutral = sentiments.count('neutral')
            
            theme_data.append({
                'theme': theme,
                'article_count': stats['count'],
                'bullish_count': bullish,
                'bearish_count': bearish,
                'neutral_count': neutral,
                'dominant_sentiment': max(['bullish', 'bearish', 'neutral'], 
                                         key=lambda s: sentiments.count(s)),
                'sample_articles': '; '.join(stats['articles'][:3])
            })
        
        if theme_data:
            theme_path = output_dir / "theme_analysis.csv"
            with open(theme_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=theme_data[0].keys())
                writer.writeheader()
                writer.writerows(theme_data)
            output_files['theme_csv'] = theme_path
            logger.info(f"Saved {len(theme_data)} themes to {theme_path}")
        
        # 4. Human-readable summary (Markdown)
        summary_path = output_dir / "insights_summary.md"
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write("# Article Analysis Summary\n\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"Total Articles Analyzed: {len(self.articles)}\n\n")
            
            # Top themes
            f.write("## Top Themes\n\n")
            for theme in theme_data[:10]:
                emoji = "🟢" if theme['dominant_sentiment'] == 'bullish' else "🔴" if theme['dominant_sentiment'] == 'bearish' else "⚪"
                f.write(f"- {emoji} **{theme['theme']}**: {theme['article_count']} articles ")
                f.write(f"(Bullish: {theme['bullish_count']}, Bearish: {theme['bearish_count']}, Neutral: {theme['neutral_count']})\n")
            
            # Notable mentions
            f.write("\n## Notable Stock Mentions\n\n")
            for mention in sorted(stock_data, key=lambda x: x['relevance_score'], reverse=True)[:15]:
                if mention['ticker'] and mention['ticker'] != 'N/A':
                    f.write(f"- **{mention['ticker']}** ({mention['company_name']})\n")
                    f.write(f"  - Source: {mention['source']}\n")
                    f.write(f"  - Sentiment: {mention['sentiment']}\n")
                    f.write(f"  - Summary: {mention['summary'][:150]}...\n\n")
            
            # Key insights
            f.write("\n## Key Insights\n\n")
            high_relevance = [a for a in self.articles if a.relevance_score >= 8]
            for article in high_relevance[:10]:
                f.write(f"### {article.title}\n")
                f.write(f"- **Source**: {article.source}\n")
                f.write(f"- **Sentiment**: {article.sentiment}\n")
                f.write(f"- **Themes**: {', '.join(article.themes)}\n")
                f.write(f"- **Summary**: {article.summary}\n\n")
        
        output_files['summary'] = summary_path
        logger.info(f"Saved summary to {summary_path}")
        
        return output_files
    
    def generate_questions(self, questions_dir: Path) -> Dict[str, Path]:
        """
        Generate stock analysis questions from analyzed articles and save to questions folder.
        
        Args:
            questions_dir: Path to questions folder (e.g., Path("questions"))
            
        Returns:
            Dict of generated file paths
        """
        questions_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Generating questions from {len(self.articles)} articles")
        
        generated_files = {}
        
        # Collect themes and insights for question generation
        from collections import defaultdict
        theme_insights = defaultdict(list)
        
        for article in self.articles:
            for theme in article.themes:
                theme_insights[theme].append({
                    'title': article.title,
                    'summary': article.summary,
                    'sentiment': article.sentiment,
                    'companies': [c.get('name') for c in article.companies_mentioned if c.get('name')],
                    'source': article.source
                })
        
        if not theme_insights:
            logger.warning("No themes found to generate questions")
            return generated_files
        
        # Use LLM to generate questions based on themes
        system_prompt = """You are an expert financial analyst creating stock analysis questions based on news and market trends.

Given a theme and related article insights, generate stock analysis questions that would help evaluate how stocks perform under those conditions.

Each question should:
1. Be specific and actionable for stock evaluation
2. Focus on a single macro factor or trend
3. Be phrased as "How does this stock perform when..."
4. Include guidance on what to consider (sector, business model, etc.)

Return ONLY a JSON array of question objects:
[
  {
    "id": "unique_identifier_snake_case",
    "text": "How does this stock perform when [specific condition]? Consider [factors].",
    "category": "theme_category"
  }
]

Generate 1-2 questions per significant theme. Focus on investable themes with clear stock implications."""

        questions = []
        
        # Generate questions for top themes
        for theme, insights in sorted(theme_insights.items(), key=lambda x: len(x[1]), reverse=True)[:8]:
            if len(insights) < 2:  # Skip themes with too few articles
                continue
                
            logger.debug(f"Generating questions for theme: {theme}")
            
            # Prepare context for LLM
            context = f"Theme: {theme}\n\n"
            context += f"Mentioned in {len(insights)} articles.\n\n"
            context += "Key insights:\n"
            for i, insight in enumerate(insights[:3], 1):
                context += f"{i}. {insight['summary'][:200]}\n"
                if insight['companies']:
                    context += f"   Companies: {', '.join(insight['companies'][:3])}\n"
            
            user_prompt = f"{context}\n\nGenerate 1-2 stock analysis questions for this theme."
            
            try:
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    max_tokens=1024,
                    temperature=0.3
                )
                
                # Parse JSON response
                json_match = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group(1)
                else:
                    json_str = response.strip()
                
                theme_questions = json.loads(json_str)
                
                # Ensure unique IDs by adding theme prefix
                for q in theme_questions:
                    q['category'] = theme.lower().replace(' ', '_')
                    # Make sure ID is unique
                    if not q['id'].startswith(theme.lower().replace(' ', '_')[:10]):
                        q['id'] = f"{theme.lower().replace(' ', '_')[:10]}_{q['id']}"
                
                questions.extend(theme_questions)
                logger.debug(f"Generated {len(theme_questions)} questions for {theme}")
                
            except Exception as e:
                logger.error(f"Error generating questions for theme '{theme}': {e}")
                continue
        
        if not questions:
            logger.warning("No questions were generated")
            return generated_files
        
        logger.info(f"Generated {len(questions)} total questions")
        
        # 1. Save as JSON to questions folder
        json_path = questions_dir / "articles_generated.json"
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(questions, f, indent=2)
        generated_files['json'] = json_path
        logger.info(f"Saved questions to {json_path}")
        
        # 2. Generate/update questions.py
        questions_py_path = Path("questions.py")
        
        # Build the questions.py content
        py_content = '''"""
Macro questions for stock scoring.

This file was auto-generated from articles.txt analysis.
Generated: {timestamp}

Edit this file to add/modify questions. Each question needs:
- id: unique identifier (used in filenames/DB)
- text: the actual question text
- category: optional grouping (rates, inflation, growth, etc.)
"""
from __future__ import annotations
from models import Question


QUESTIONS: list[Question] = [
'''
        
        for q in questions:
            py_content += f'''    Question(
        id="{q['id']}",
        text="{q['text']}",
        category="{q['category']}",
    ),
'''
        
        py_content += ''']


def get_question_by_idx(idx: int) -> Question:
    """Get question by index."""
    if idx < 0 or idx >= len(QUESTIONS):
        raise IndexError(f"Question index {{idx}} out of range (0-{{len(QUESTIONS)-1}})")
    return QUESTIONS[idx]


def get_question_by_id(qid: str) -> Question:
    """Get question by ID."""
    for q in QUESTIONS:
        if q.id == qid:
            return q
    raise KeyError(f"Question ID '{{qid}}' not found")
'''
        
        py_content = py_content.format(timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        
        with open(questions_py_path, 'w', encoding='utf-8') as f:
            f.write(py_content)
        generated_files['questions_py'] = questions_py_path
        logger.info(f"Updated {questions_py_path}")
        
        # 3. Save human-readable summary
        summary_path = questions_dir / "articles_generated_summary.md"
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write("# Generated Stock Analysis Questions\n\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"Based on analysis of {len(self.articles)} articles.\n\n")
            f.write(f"Total Questions: {len(questions)}\n\n")
            
            f.write("## Questions by Category\n\n")
            current_category = None
            for q in sorted(questions, key=lambda x: x['category']):
                if q['category'] != current_category:
                    current_category = q['category']
                    f.write(f"\n### {current_category.replace('_', ' ').title()}\n\n")
                f.write(f"**{q['id']}**\n")
                f.write(f"- {q['text']}\n\n")
            
            f.write("\n---\n\n")
            f.write("These questions are now active in `questions.py` and can be used immediately ")
            f.write("with the Stock Scoring Engine (option 6 in main.py).\n")
        
        generated_files['summary'] = summary_path
        logger.info(f"Saved summary to {summary_path}")
        
        return generated_files

    # -----------------------------------------------------------------------
    # -----------------------------------------------------------------------
    # Fact extraction
    # -----------------------------------------------------------------------
    def extract_facts(self, article: Dict[str, str], max_retries: int = 1) -> List[str]:
        """
        Extract specific factual claims from an article that could affect stock ratings.
        Returns a list of fact strings. Ignores narrative fluff, opinions, and filler.
        """
        title = article.get('title', 'Unknown')[:60]
        content = article.get('content', '')
        
        if len(content) > 4000:
            content = content[:4000] + "..."
        
        system_prompt = (
            "List factual claims from this article that mention numbers, percentages, "
            "company names, product names, or sales trends. "
            "Ignore opinions and background stories. "
            "Format each fact as a bullet point starting with '- '. "
            "If no facts match, write 'NO FACTS'."
        )
        
        user_prompt = f"Article: {title}\n\n{content}\n\nFacts:"
        
        for attempt in range(max_retries + 1):
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    max_tokens=512,
                    temperature=0.1
                )
                
                facts = []
                for line in response.splitlines():
                    line = line.strip()
                    if line.startswith('- ') or line.startswith('• '):
                        fact = line[2:].strip()
                        if fact and fact.lower() != 'no facts':
                            facts.append(fact)
                    elif line.startswith('* '):
                        fact = line[2:].strip()
                        if fact and fact.lower() != 'no facts':
                            facts.append(fact)
                
                # Simple quality filter: keep facts that mention numbers, companies, or products
                strong_facts = []
                for f in facts:
                    has_number = bool(re.search(r'\d', f))
                    has_company = bool(re.search(r'\b(Amazon|Home Depot|Target|Walmart|Microsoft|Apple|Google|Meta|Tesla|Nike|Costco|Lowe\'s|McDonald\'s|Starbucks|JP Morgan|Goldman Sachs|Bank of America|Coca-Cola|Pepsi|Intel|AMD|Nvidia|Qualcomm|Boeing|Disney|Netflix|Spotify|Uber|Lyft|Airbnb|Salesforce|Oracle|IBM|HP|Dell|Cisco|Verizon|AT&T|T-Mobile|Comcast|General Electric|3M|Johnson & Johnson|Pfizer|Merck|Abbott|Medtronic|UnitedHealth|CVS|Walgreens|Ford|GM|Stellantis|Toyota|Honda|BMW|Mercedes|Volkswagen|Hyundai|Kia|Subaru|Mazda|Nissan|Volvo|Ferrari|Porsche|Bentley|Jaguar|Land Rover|Mini|Cadillac|Buick|GMC|Chevrolet|Chrysler|Dodge|Jeep|Ram|FIAT|Alfa Romeo|Maserati|Acura|Infiniti|Lexus|Genesis)\b', f, re.IGNORECASE))
                    has_product = bool(re.search(r'\b(iPhone|iPad|Mac|Windows|Xbox|PlayStation|Switch|Pixel|Galaxy|Surface|Azure|AWS|GCP|ChatGPT|Copilot|Instagram|WhatsApp|Facebook|YouTube|Android|iOS|Chrome|Gmail|Office 365|Teams|Slack|Zoom|Photoshop|Illustrator|Premiere|After Effects|Lightroom|InDesign|Acrobat|Creative Cloud|Figma|Sketch|Canva|Notion|Asana|Trello|Jira|Confluence|GitHub|GitLab|Bitbucket|Discord|Telegram|Signal|Snapchat|TikTok|Twitter|LinkedIn|Pinterest|Reddit|Tumblr|Twitch|Spotify|Apple Music|YouTube Music|Amazon Music|Netflix|Hulu|Disney\+|HBO Max|Peacock|Paramount\+|Apple TV\+|Amazon Prime Video|YouTube TV|Sling TV|Pluto TV|Tubi|Vudu|AMC\+|Shudder|Mubi|Criterion Channel)\b', f, re.IGNORECASE))
                    if has_number or has_company or has_product:
                        strong_facts.append(f)
                
                logger.info(f"Extracted {len(strong_facts)} facts from '{title}'")
                return strong_facts
                    
            except Exception as e:
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"Fact extraction failed for '{title}': {e}")
                return []
        
        return []
    def generate_question_dual_llm(self, fact: str, context: str = "") -> Optional[str]:
        """
        Generate a stock-analysis question from a single factual claim.
        
        Respects cfg.question_gen_mode:
          - "off": skip entirely
          - "single_llm": use only one endpoint (primary)
          - "dual_llm": use both endpoints + judge (default)
          - "post_process": stub for future batch mode
        """
        if self.cfg.skip_question_gen or self.cfg.question_gen_mode == "off":
            logger.debug("Question generation disabled by config")
            return None
        
        label = context[:50] if context else fact[:50]
        logger.info(f"Question generation ({self.cfg.question_gen_mode}) for fact: {label}")
        
        self._size_debug(f"question_gen_fact[{label}]", fact, 4000)
        
        base_prompt = (
            'Please create a single question, which begins with "Is" '
            "(assuming that the particular NYSE company is already named), "
            "to ask based on the following fact and to determine for each "
            "company on the NYSE whether it is bullish, bearish, or neutral:\n\n"
        )
        full_prompt = base_prompt + fact
        
        system_prompt = (
            "You are a financial analyst. Generate ONE stock-analysis question "
            "that begins with 'Is' and can be answered bullish, bearish, or neutral "
            "for any NYSE company. Output ONLY the question text."
        )
        
        payload = {
            "system": system_prompt,
            "prompt": full_prompt,
            "num_predict": 256,
            "temperature": 0.3,
            "stream": False,
        }
        
        questions: List[str] = []
        dt_ms = 0.0
        
        if self.cfg.question_gen_mode == "single_llm":
            t0 = time.perf_counter()
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": full_prompt}
                    ],
                    max_tokens=256,
                    temperature=0.3
                )
                dt_ms = round((time.perf_counter() - t0) * 1000, 1)
                self._debug_stats["total_llm_time_ms"] += dt_ms
                text = response.strip('"').strip("'").strip()
                # Extract only the question line if LLM prepended junk
                for line in text.splitlines():
                    line = line.strip()
                    if re.match(r'^(Is|Are|Does|Will|Can|Has|Have)\b', line, re.IGNORECASE):
                        text = line
                        break
                if text:
                    questions.append(text)
                    logger.info(f"Single-LLM generated in {dt_ms}ms: {text[:80]}...")
            except Exception as e:
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"Single-LLM question gen failed ({dt_ms}ms): {e}")
        else:
            t0 = time.perf_counter()
            try:
                router = get_router()
                results = router.query_all_endpoints(payload, timeout=(10, 120))
            except Exception as e:
                logger.error(f"Router parallel query failed: {e}")
                results = []
            
            router_dt_ms = round((time.perf_counter() - t0) * 1000, 1)
            logger.info(f"Parallel query round-trip: {router_dt_ms}ms")
            
            for idx, data, err in results:
                ep_url = router._endpoints[idx].url if idx < len(router._endpoints) else "unknown"
                if err or not data:
                    logger.warning(f"Endpoint {idx} ({ep_url}) failed: {err}")
                    continue
                text = (data.get("response") or "").strip()
                text = text.strip('"').strip("'").strip()
                for line in text.splitlines():
                    line = line.strip()
                    if re.match(r'^(Is|Are|Does|Will|Can|Has|Have)\b', line, re.IGNORECASE):
                        text = line
                        break
                if text:
                    questions.append(text)
                    logger.info(f"Endpoint {idx} ({ep_url}) generated: {text[:80]}...")
        
        if not questions:
            logger.warning("No questions generated from any endpoint")
            self._debug_stats["questions_failed"] += 1
            return None
        
        if len(questions) == 1:
            logger.info("Only one endpoint returned a question; using it")
            self._debug_stats["questions_generated"] += 1
            return questions[0]
        
        # Judge path
        winner = self._judge_questions(
            q1=questions[0],
            q2=questions[1],
            article_summary=context or fact[:200],
        )
        if winner:
            self._debug_stats["questions_generated"] += 1
        else:
            self._debug_stats["questions_failed"] += 1
        return winner

    def _judge_questions(self, q1: str, q2: str, article_summary: str) -> str:
        """Ask a single LLM to pick the better question."""
        judge_prompt = (
            "You are evaluating two stock-analysis questions generated from the same article.\n"
            "Pick the ONE that is more specific, actionable, and likely to produce clear "
            "bullish/bearish signals for NYSE companies.\n\n"
            f"Article context: {article_summary[:300]}\n\n"
            f"Question A: {q1}\n\n"
            f"Question B: {q2}\n\n"
            "Respond with ONLY the letter of the better question (A or B). "
            "Format: BETTER: A"
        )

        try:
            _post = self._get_llm_client()
            response = _post(
                messages=[{"role": "user", "content": judge_prompt}],
                max_tokens=64,
                temperature=0.0,
            )
            logger.debug(f"Judge response: {response}")
        except Exception as e:
            logger.error(f"Judge LLM call failed: {e}")
            response = ""

        # Parse judge response
        upper = response.upper()
        if "BETTER:" in upper:
            letter = upper.split("BETTER:")[1].strip()[:1]
            if letter == "A":
                logger.info("Judge picked Question A")
                return q1
            elif letter == "B":
                logger.info("Judge picked Question B")
                return q2

        # Fallback: pick the longer question (heuristic: more detail = better)
        logger.warning("Judge parsing failed; falling back to longer question")
        return q1 if len(q1) >= len(q2) else q2

    def save_databaser_ready(
        self,
        article: Dict[str, str],
        question: str,
        fact: str,
        output_dir: Path,
    ) -> Path:
        """Save fact + question pair for databaser ingestion."""
        output_dir.mkdir(parents=True, exist_ok=True)

        title = article.get('title', 'Untitled')
        safe_title = re.sub(r"[^\w\-]", "_", title)[:40]
        safe_fact = re.sub(r"[^\w\-]", "_", fact)[:40]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = output_dir / f"databaser_ready_{timestamp}_{safe_title}_{safe_fact}.txt"

        lines = [
            f"GENERATED QUESTION: {question}",
            f"SOURCE: {article.get('source', 'Unknown')}",
            f"DATE: {article.get('date', 'Unknown')}",
            f"TITLE: {title}",
            "",
            "--- FACT ---",
            "",
            fact,
        ]

        file_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info(f"Saved databaser-ready file: {file_path}")
        return file_path

def process_articles_file(file_path: Optional[Path] = None, output_dir: Optional[Path] = None, 
                          questions_dir: Optional[Path] = None, generate_questions: bool = True) -> Dict[str, Path]:
    """
    Convenience function to process articles.txt with default paths.
    
    Args:
        file_path: Path to articles.txt (default: articles/articles.txt)
        output_dir: Output directory for article analysis (default: articles/)
        questions_dir: Directory for generated questions (default: questions/)
        generate_questions: Whether to generate questions from articles (default: True)
        
    Returns:
        Dict of output file paths
    """
    if file_path is None:
        file_path = Path("articles/articles.txt")
    if output_dir is None:
        output_dir = Path("articles")
    if questions_dir is None:
        questions_dir = Path("questions")
    
    processor = ArticleProcessor()
    processor.process_file(file_path)
    
    results = processor.save_results(output_dir)
    
    if generate_questions and processor.articles:
        question_files = processor.generate_questions(questions_dir)
        results.update(question_files)
    
    return results


if __name__ == "__main__":
    # Test run
    print("Testing ArticleProcessor...")
    result = process_articles_file()
    print(f"\nResults saved to:")
    for name, path in result.items():
        print(f"  {name}: {path}")
