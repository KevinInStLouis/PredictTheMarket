"""
Inspect the raw HTML structure of the most recent Deep Dive email
so we can build a proper segment extractor.
"""
from __future__ import annotations

import json
import imaplib
import email
from pathlib import Path
from bs4 import BeautifulSoup

from gmail_downloader import (
    PRESETS, connect_to_gmail, search_emails_from_senders, download_emails,
    get_email_body, html_to_text
)


def main():
    config_path = Path("gmail_config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    mail = connect_to_gmail(cfg["username"], cfg["password"])
    ids = search_emails_from_senders(mail, PRESETS["deep-dive"], limit=1)

    if not ids:
        print("No deep-dive emails found.")
        return

    status, msg_data = mail.fetch(ids[0], "(RFC822)")
    raw = msg_data[0][1]
    msg = email.message_from_bytes(raw)

    # Walk parts and save the HTML
    html_parts = []
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            decoded = part.get_payload(decode=True)
            if decoded:
                html_parts.append(decoded.decode('utf-8', errors='ignore'))

    if not html_parts:
        print("No HTML parts found.")
        mail.logout()
        return

    html = html_parts[0]
    debug_path = Path("debugging/last_deep_dive_raw.html")
    debug_path.parent.mkdir(parents=True, exist_ok=True)
    debug_path.write_text(html, encoding="utf-8")
    print(f"Saved raw HTML to: {debug_path}")
    print(f"HTML size: {len(html)} chars")

    # Analyze structure with BeautifulSoup
    soup = BeautifulSoup(html, 'html.parser')

    # Remove script/style
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()

    print("\n--- STRUCTURE ANALYSIS ---")

    # Look for common newsletter story containers
    # Bloomberg often uses tables or divs with specific classes
    headings = soup.find_all(['h1', 'h2', 'h3', 'h4'])
    print(f"Headings found: {len(headings)}")
    for i, h in enumerate(headings[:10]):
        text = h.get_text(strip=True)
        if text:
            print(f"  H{i+1}: {text[:80]}")

    # Look for links with "Read more" or similar
    read_more_links = []
    for a in soup.find_all('a', href=True):
        text = a.get_text(strip=True)
        if text and any(phrase in text.lower() for phrase in ['read more', 'watch', 'listen', 'view']):
            read_more_links.append((text, a['href']))
    print(f"\n'Read more' style links: {len(read_more_links)}")
    for text, href in read_more_links[:10]:
        print(f"  '{text}' -> {href[:80]}...")

    # Look for image alt texts (often story descriptions)
    images = soup.find_all('img', alt=True)
    print(f"\nImages with alt text: {len(images)}")
    for img in images[:5]:
        print(f"  ALT: {img['alt'][:80]}")

    # Look for paragraph blocks near headings
    print("\n--- SAMPLE STORY BLOCKS ---")
    for h in headings[:5]:
        text = h.get_text(strip=True)
        if not text or len(text) < 10:
            continue
        # Get next few siblings or parent's text
        parent = h.find_parent()
        block_text = parent.get_text(separator='\n', strip=True) if parent else ""
        lines = [l for l in block_text.splitlines() if l.strip()]
        if len(lines) >= 2:
            print(f"\nHEADLINE: {text}")
            for line in lines[1:4]:
                print(f"  BODY: {line[:100]}")
            # Find nearest link
            link = parent.find('a', href=True) if parent else None
            if link:
                print(f"  LINK: {link.get_text(strip=True)} -> {link['href'][:80]}...")

    mail.logout()


if __name__ == "__main__":
    main()
