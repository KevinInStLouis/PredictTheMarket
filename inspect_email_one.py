"""
Deep inspection of Email 1 (Daily Variety) to understand what should be saved.
"""
from __future__ import annotations

import json
import imaplib
import email
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString

from gmail_downloader import (
    PRESETS, connect_to_gmail, search_emails_from_senders,
    get_email_body, extract_hyperlinks, decode_header_value,
)


def extract_story_blocks(soup: BeautifulSoup) -> list[dict]:
    """Try to extract story blocks from Variety newsletter HTML."""
    stories = []
    
    # Variety emails seem to use tables with headlines and image+text+link combos
    # Look for links that contain substantial text and are not navigation
    for a in soup.find_all('a', href=True):
        text = a.get_text(strip=True)
        href = a['href']
        
        # Skip navigation/boilerplate
        if not text or len(text) < 20:
            continue
        t_lower = text.lower()
        if any(skip in t_lower for skip in ['view on web', 'view in browser', 'unsubscribe', 'privacy policy', 'manage preferences', 'advertisement']):
            continue
        
        # Find nearest heading or bold text as headline
        headline = ""
        parent = a.find_parent(['td', 'div', 'table'])
        if parent:
            # Look for a heading or bold element before this link
            for elem in parent.find_all_previous(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'b', 'strong']):
                h_text = elem.get_text(strip=True)
                if h_text and len(h_text) > 5 and h_text not in [s['headline'] for s in stories]:
                    headline = h_text
                    break
        
        if not headline:
            headline = text[:60] + "..." if len(text) > 60 else text
        
        # Check if this is a new story
        if not any(s['link'] == href for s in stories):
            stories.append({
                'headline': headline,
                'snippet': text[:200],
                'link': href,
            })
    
    return stories


def main():
    print("=" * 70)
    print("  DEEP INSPECTION: Email 1 (Daily Variety)")
    print("=" * 70)

    cfg = json.loads(Path("gmail_config.json").read_text(encoding="utf-8"))
    mail = connect_to_gmail(cfg["username"], cfg["password"])
    
    ids = search_emails_from_senders(mail, PRESETS["deep-dive"], limit=10)
    email_id = ids[0]  # First email
    
    status, msg_data = mail.fetch(email_id, "(RFC822)")
    raw_email = msg_data[0][1]
    msg = email.message_from_bytes(raw_email)
    
    sender = msg.get("From", "Unknown")
    subject = decode_header_value(msg.get("Subject", "No Subject"))
    date = msg.get("Date", "Unknown")
    
    _, raw_content, html_content = get_email_body(msg, sender=sender)
    links = extract_hyperlinks(raw_content)
    
    print(f"\nFROM:     {sender}")
    print(f"SUBJECT:  {subject}")
    print(f"DATE:     {date}")
    print(f"HTML:     {len(html_content)} chars")
    print(f"LINKS:    {len(links)} total")
    
    # Parse HTML
    soup = BeautifulSoup(html_content, 'html.parser')
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()
    
    # Show ALL headings
    print("\n" + "=" * 70)
    print("  ALL HEADINGS IN EMAIL")
    print("=" * 70)
    for i, h in enumerate(soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']), 1):
        text = h.get_text(strip=True)
        if text:
            print(f"  {i:>2}. {text[:80]}")
    
    # Show ALL images with alt text
    print("\n" + "=" * 70)
    print("  IMAGES WITH ALT TEXT")
    print("=" * 70)
    for i, img in enumerate(soup.find_all('img', alt=True), 1):
        alt = img['alt'].strip()
        if alt and len(alt) > 5:
            print(f"  {i:>2}. {alt[:80]}")
    
    # Show significant links (not just tracking pixels)
    print("\n" + "=" * 70)
    print("  SIGNIFICANT LINKS (text > 15 chars)")
    print("=" * 70)
    seen = set()
    count = 0
    for a in soup.find_all('a', href=True):
        text = a.get_text(strip=True)
        href = a['href']
        if len(text) > 15 and href not in seen:
            seen.add(href)
            count += 1
            print(f"\n  [{count}] {text[:60]}")
            print(f"      -> {href[:100]}...")
    
    # Try story extraction
    print("\n" + "=" * 70)
    print("  ATTEMPTED STORY EXTRACTION")
    print("=" * 70)
    stories = extract_story_blocks(soup)
    if stories:
        for i, story in enumerate(stories[:10], 1):
            print(f"\n  Story {i}:")
            print(f"    Headline: {story['headline'][:70]}")
            print(f"    Snippet:  {story['snippet'][:100]}...")
            print(f"    Link:     {story['link'][:80]}...")
    else:
        print("  No stories extracted with current heuristic.")
    
    # Show raw HTML preview (first 50 lines)
    print("\n" + "=" * 70)
    print("  RAW HTML PREVIEW (first 40 lines)")
    print("=" * 70)
    for i, line in enumerate(html_content.splitlines()[:40], 1):
        print(f"  {i:>3}| {line[:120]}")
    
    mail.logout()


if __name__ == "__main__":
    main()
