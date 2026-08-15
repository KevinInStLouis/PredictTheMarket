"""
email_segmenter.py

Parse newsletter-style emails (Bloomberg, Dive, etc.) into structured story
segments: headline, snippet, link, and category.

Usage:
    from email_segmenter import extract_segments_from_html, save_segments

    segments = extract_segments_from_html(html_string, source="Bloomberg")
    save_segments(segments, "results/email_segments.json")
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

try:
    from bs4 import BeautifulSoup, NavigableString
    _BS4_OK = True
except ImportError:
    _BS4_OK = False


@dataclass
class StorySegment:
    """One story segment extracted from a newsletter."""
    headline: str
    snippet: str
    link: str
    link_text: str
    source: str = ""
    category: str = ""          # e.g. "markets", "politics", "world"
    image_alt: str = ""
    raw_html: str = ""          # optional: keep the block HTML
    links: list = field(default_factory=list)   # ALL links found in the block
    has_full_text: bool = False
    full_text: str = ""

    def to_dict(self) -> dict:
        return {
            "headline": self.headline,
            "snippet": self.snippet,
            "link": self.link,
            "link_text": self.link_text,
            "links": self.links,
            "source": self.source,
            "category": self.category,
            "image_alt": self.image_alt,
            "has_full_text": self.has_full_text,
            "full_text": self.full_text,
        }

    @property
    def is_tracking_link(self) -> bool:
        """True if the link is a known tracking redirect."""
        domain = urlparse(self.link).netloc.lower()
        return any(d in domain for d in [
            "links.message.bloomberg.com",
            "click.divenewsletter.com",
            "tracking.variety.com",
        ])


def _clean_text(text: str) -> str:
    """Collapse whitespace and strip."""
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _is_meaningful_headline(text: str) -> bool:
    """Filter out section headers that aren't story headlines."""
    text = text.strip().lower()
    if not text or len(text) < 10:
        return False
    skip_phrases = [
        "what you need to know",
        "what you'll need to know",
        "for your commute",
        "more from",
        "sponsored",
        "advertisement",
        "unsubscribe",
        "privacy policy",
        "view in browser",
        "read in browser",
        "daily variety",
        "variety podcast",
    ]
    if any(p in text for p in skip_phrases):
        return False
    # Skip pure dates like "June 22, 2026"
    if re.match(r"^[a-z]+ \d{1,2},? \d{4}$", text):
        return False
    return True


def _find_story_links(block, headline: str = "") -> list[dict]:
    """
    Find ALL meaningful links in a story block.
    Returns list of {"text": str, "url": str} dicts.

    We keep:
      - CTA links (Read more, Watch, etc.)
      - Headline links (text matches or is contained in the headline)
    We skip:
      - Inline body links (short phrases that are neither CTA nor headline)
      - Image-only links, social links, etc.
    """
    if not block:
        return []

    found = []
    seen_urls = set()
    hl_lower = headline.lower()

    def _add(text: str, href: str):
        if not href or href in seen_urls:
            return
        if not href.startswith('http') or href.startswith('mailto:'):
            return
        # Skip pure tracking pixels / images
        if href.endswith('.gif') or href.endswith('.png') or href.endswith('.jpg'):
            return
        seen_urls.add(href)
        found.append({"text": text, "url": href})

    # Pass 1: CTA links
    for a in block.find_all('a', href=True):
        text = a.get_text(strip=True)
        t_lower = text.lower()
        if any(p in t_lower for p in ['read more', 'watch the video', 'listen', 'view', 'full story', 'continue reading']):
            _add(text, a['href'])

    # Pass 2: headline links (text is the headline or contains it)
    for a in block.find_all('a', href=True):
        text = a.get_text(strip=True)
        t_lower = text.lower()
        if len(text) < 10:
            continue
        if text.lower().startswith('http'):
            continue
        # If text matches headline closely
        if t_lower in hl_lower or hl_lower in t_lower or _similar(t_lower, hl_lower):
            _add(text, a['href'])

    # Pass 3: if still nothing, grab the first substantial non-inline link
    if not found:
        for a in block.find_all('a', href=True):
            href = a['href']
            text = a.get_text(strip=True)
            if len(text) > 20 and not text.lower().startswith('http'):
                _add(text, href)
                break

    return found


def _similar(a: str, b: str) -> bool:
    """Quick heuristic: are two strings similar enough to be the same headline?"""
    # Simple containment check with punctuation stripped
    import re
    def _norm(s):
        return re.sub(r'[^a-z0-9]', '', s)
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return False
    # If one is 70%+ contained in the other
    if len(na) > len(nb):
        na, nb = nb, na
    # shorter in longer?
    if na in nb:
        return True
    return False


def _extract_block_text(block, max_chars: int = 600) -> str:
    """Extract clean paragraph text from a story block."""
    if not block:
        return ""

    paragraphs = []
    for elem in block.descendants:
        if isinstance(elem, NavigableString):
            continue
        if elem.name in ('p', 'div', 'span', 'td'):
            text = elem.get_text(separator=' ', strip=True)
            # Skip navigation / boilerplate
            if text.lower().startswith(('read more', 'watch the', 'listen', 'view in browser')):
                continue
            if len(text) > 15:
                paragraphs.append(text)

    combined = ' '.join(paragraphs)
    # Truncate intelligently
    if len(combined) > max_chars:
        combined = combined[:max_chars].rsplit(' ', 1)[0] + '...'
    return _clean_text(combined)


def _get_image_alt(block) -> str:
    """Find the first meaningful image alt text in the block."""
    if not block:
        return ""
    for img in block.find_all('img', alt=True):
        alt = img['alt'].strip()
        if alt and len(alt) > 10:
            return alt
    return ""


def _extract_bloomberg_article(html: str) -> tuple[str, str]:
    """
    Bloomberg emails contain the main article in full between
    'Read in browser' and 'What You Need to Know Today'.
    Returns (headline, article_text) or ('', '') if not found.
    """
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
        tag.decompose()

    body = soup.find('body')
    if not body:
        return "", ""

    # Find wrapper heading
    wrapper = None
    for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'div']):
        txt = h.get_text(strip=True).lower()
        if "what you need to know" in txt or "what you'll need to know" in txt:
            wrapper = h
            break

    # Find "Read in browser" link
    read_in_browser = None
    for a in soup.find_all('a'):
        t = a.get_text(strip=True).lower()
        if 'read in browser' in t or 'view in browser' in t:
            read_in_browser = a
            break

    if not read_in_browser or not wrapper:
        return "", ""

    # Collect all <p> tags between the two landmarks (document order)
    article_parts = []
    started = False
    for elem in body.find_all():
        if elem == read_in_browser:
            started = True
            continue
        if elem == wrapper:
            break
        if started and elem.name == 'p':
            txt = elem.get_text(separator=' ', strip=True)
            if len(txt) > 20 and not any(x in txt.lower() for x in [
                'unsubscribe', 'privacy policy', 'view in browser',
                'read in browser', 'evening briefing', 'morning briefing',
                'terms of service', 'cookie policy'
            ]):
                article_parts.append(txt)

    article_text = '\n\n'.join(article_parts)
    if not article_text:
        return "", ""

    # Derive headline from first paragraph (truncate if too long)
    headline = article_parts[0] if article_parts else "Bloomberg Article"
    if len(headline) > 120:
        headline = headline[:120].rsplit(' ', 1)[0] + "..."

    return headline, article_text


def _extract_variety_stories(html: str, source: str = "") -> list[StorySegment]:
    """
    Variety emails should not be link-harvested.
    Extract story headlines + body text and mark them for NER databasing.
    """
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
        tag.decompose()

    segments: list[StorySegment] = []
    seen: set[str] = set()

    for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
        headline = h.get_text(strip=True)
        if not _is_meaningful_headline(headline):
            continue
        if headline.lower() in seen:
            continue
        seen.add(headline.lower())

        block = h.find_parent(['table', 'div', 'td'])
        if not block:
            block = h.find_parent()

        # Narrow enormous blocks
        block_text = block.get_text(separator=' ', strip=True) if block else ""
        if len(block_text) > 3000:
            narrower = h.find_parent(['td', 'div'])
            if narrower and len(narrower.get_text(separator=' ', strip=True)) > 100:
                block = narrower

        full_text = _extract_block_text(block, max_chars=2000)
        # Remove headline repetition
        if full_text.lower().startswith(headline.lower()):
            full_text = full_text[len(headline):].strip()

        if not full_text:
            full_text = headline

        segments.append(StorySegment(
            headline=headline,
            snippet=full_text[:300],
            link="",
            link_text="",
            links=[],
            source=source,
            category="ner",
            has_full_text=True,
            full_text=full_text,
        ))

    return segments


def _extract_breaking_defense_stories(html: str) -> list[StorySegment]:
    """
    Breaking Defense emails use table-based layouts without <h1>-<h6> headings.
    Each story is a nested table row containing a headline <a> and a snippet <p>.
    """
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
        tag.decompose()

    segments = []
    seen = set()

    for a in soup.find_all('a', href=True):
        txt = a.get_text(strip=True)
        href = a['href']

        if len(txt) < 30:
            continue
        if any(x in txt.lower() for x in ['unsubscribe', 'learn more', 'advanced autonomy', 'presented by', 'boeing']):
            continue
        if 'breakingdefense.com' not in href.lower():
            continue

        headline = txt
        if headline.lower() in seen:
            continue
        seen.add(headline.lower())

        # Walk up to the outermost <tr> before <body>
        story_tr = None
        current = a
        while current and current.name != 'body':
            current = current.parent
            if current and current.name == 'tr':
                story_tr = current

        if not story_tr:
            continue

        snippets = []
        for p in story_tr.find_all('p'):
            ptxt = p.get_text(separator=' ', strip=True)
            is_footer = (
                ptxt.lower().startswith('breaking defense') and 'po box' in ptxt.lower()
            ) or 'unsubscribe' in ptxt.lower()
            if len(ptxt) > 30 and ptxt != headline and not is_footer:
                snippets.append(ptxt)

        snippet = max(snippets, key=len) if snippets else ""

        segments.append(StorySegment(
            headline=headline,
            snippet=snippet,
            link=href,
            link_text=headline,
            links=[{"text": headline, "url": href}],
            source="breakingdefense.com",
            category="geopolitics",
        ))

    return segments


def extract_segments_from_html(html: str, source: str = "") -> List[StorySegment]:
    """
    Extract story segments from newsletter HTML.

    Strategy:
      1. Parse HTML and remove scripts/styles.
      2. Find all headings (h1-h6).
      3. For each meaningful heading, look at its parent/container
         and extract body text + a primary link.
      4. Return segments sorted by document order.
    """
    if not _BS4_OK:
        raise ImportError("BeautifulSoup is required for email segmentation")

    soup = BeautifulSoup(html, 'html.parser')

    # Remove non-content tags
    for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
        tag.decompose()

    segments: List[StorySegment] = []
    seen_headlines: set[str] = set()

    # ── Bloomberg special case: main article is in the email body ──
    # Do NOT harvest links; save article text immediately as captured.
    if "bloomberg" in source.lower():
        bb_headline, bb_text = _extract_bloomberg_article(html)
        if bb_text:
            segments.append(StorySegment(
                headline=bb_headline or "Bloomberg Article",
                snippet=bb_text[:300],
                link="",
                link_text="",
                links=[],
                source=source,
                category="macro",
                has_full_text=True,
                full_text=bb_text,
            ))
            seen_headlines.add((bb_headline or "").lower())
        # Skip general link harvesting for Bloomberg emails
        return segments

    # ── Variety special case: save for NER databasing, no link harvesting ──
    if "variety" in source.lower():
        variety_segments = _extract_variety_stories(html, source)
        if variety_segments:
            return variety_segments

    # ── Breaking Defense special case: table-based layout, no headings ──
    if "breakingdefense" in source.lower():
        bd_segments = _extract_breaking_defense_stories(html)
        if bd_segments:
            return bd_segments

    headings = soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])

    for h in headings:
        headline = h.get_text(strip=True)
        if not _is_meaningful_headline(headline):
            continue
        if headline.lower() in seen_headlines:
            continue
        seen_headlines.add(headline.lower())

        # Determine the story block.
        # Strategy: walk up to a reasonable container, then collect
        # siblings until the next heading.
        block = h.find_parent(['table', 'div', 'td'])
        if not block:
            block = h.find_parent()

        # If the block is enormous, narrow down to the cell/row containing the heading
        block_text = block.get_text(separator=' ', strip=True) if block else ""
        if len(block_text) > 3000:
            narrower = h.find_parent(['td', 'div'])
            if narrower and len(narrower.get_text(separator=' ', strip=True)) > 100:
                block = narrower

        snippet = _extract_block_text(block)
        # Remove headline repetition from snippet
        if snippet.lower().startswith(headline.lower()):
            snippet = snippet[len(headline):].strip()

        all_links = _find_story_links(block, headline=headline)
        # Primary link = first one for backward compatibility
        primary = all_links[0] if all_links else {}
        link = primary.get("url", "")
        link_text = primary.get("text", "")

        image_alt = _get_image_alt(block)

        # Guess category from headline keywords
        category = ""
        hl_lower = headline.lower()
        if any(w in hl_lower for w in ['war', 'drone', 'nato', 'russia', 'ukraine', 'iran', 'israel', 'gaza']):
            category = "geopolitics"
        elif any(w in hl_lower for w in ['recession', 'gdp', 'inflation', 'fed', 'rate', 'tariff', 'trade']):
            category = "macro"
        elif any(w in hl_lower for w in ['stock', 'market', 'rally', 'bond', 'trading', 'goldman', 'citadel']):
            category = "markets"
        elif any(w in hl_lower for w in ['fda', 'drug', 'health', 'hospital', 'ebola']):
            category = "healthcare"
        elif any(w in hl_lower for w in ['world cup', 'sports', 'olympic']):
            category = "sports"

        segments.append(StorySegment(
            headline=headline,
            snippet=snippet,
            link=link,
            link_text=link_text,
            links=all_links,
            source=source,
            category=category,
            image_alt=image_alt,
        ))

    return segments


def save_segments(segments: List[StorySegment], path: Path | str) -> Path:
    """Save segments to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "extracted_at": __import__('datetime').datetime.now().isoformat(),
        "count": len(segments),
        "segments": [s.to_dict() for s in segments],
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_segments(path: Path | str = "results/email_segments.json") -> List[StorySegment]:
    """Load segments from a JSON file."""
    path = Path(path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [StorySegment(**item) for item in data.get("segments", [])]


# ------------------------------------------------------------------
# Standalone test / CLI
# ------------------------------------------------------------------

def main():
    import sys
    html_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("debugging/last_deep_dive_raw.html")
    if not html_path.exists():
        print(f"HTML file not found: {html_path}")
        print("Usage: python email_segmenter.py <path/to/email.html>")
        return

    html = html_path.read_text(encoding="utf-8")
    segments = extract_segments_from_html(html, source=html_path.stem)

    print(f"\nExtracted {len(segments)} story segment(s):\n")
    for i, seg in enumerate(segments, 1):
        print(f"--- Segment {i} ---")
        print(f"Headline: {seg.headline}")
        print(f"Category: {seg.category}")
        print(f"Snippet:  {seg.snippet[:120]}...")
        print(f"Link:     {seg.link[:80]}...")
        print(f"Links:    {len(seg.links)} found")
        print(f"Alt:      {seg.image_alt[:80]}")
        print()

    out = save_segments(segments, "results/email_segments.json")
    print(f"Saved to: {out}")


if __name__ == "__main__":
    main()
