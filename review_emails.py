"""
Interactive review: download the 10 most recent Deep Dive emails and
show them one at a time exactly as the gmail downloader sees them.
"""
from __future__ import annotations

import json
import imaplib
import email
from pathlib import Path
from bs4 import BeautifulSoup

from gmail_downloader import (
    PRESETS, connect_to_gmail, search_emails_from_senders,
    get_email_body, extract_hyperlinks, decode_header_value,
    _profile_for_sender, save_email_package,
)


def analyze_html_structure(html: str) -> dict:
    """Quick structural analysis of newsletter HTML."""
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()

    headings = [h.get_text(strip=True) for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']) if h.get_text(strip=True)]
    images = len(soup.find_all('img'))
    tables = len(soup.find_all('table'))
    links = len(soup.find_all('a', href=True))
    divs = len(soup.find_all('div'))

    # Look for story-ish blocks
    story_markers = ['read more', 'watch', 'listen', 'view', 'full story']
    action_links = []
    for a in soup.find_all('a', href=True):
        text = a.get_text(strip=True).lower()
        if any(m in text for m in story_markers):
            action_links.append((text, a['href'][:100]))

    return {
        "headings": headings,
        "heading_count": len(headings),
        "images": images,
        "tables": tables,
        "links": links,
        "divs": divs,
        "action_links": action_links,
    }


def main():
    print("=" * 70)
    print("  INTERACTIVE REVIEW: 10 most recent Deep Dive emails")
    print("=" * 70)
    print()
    print("For each email I will show:")
    print("  1. Decoded headers (From, Subject, Date)")
    print("  2. Sender profile (what the downloader WOULD save)")
    print("  3. HTML structure stats")
    print("  4. Extracted links preview")
    print()
    print("Press Enter after each email to continue.")
    print("=" * 70)

    cfg = json.loads(Path("gmail_config.json").read_text(encoding="utf-8"))
    mail = connect_to_gmail(cfg["username"], cfg["password"])

    ids = search_emails_from_senders(mail, PRESETS["deep-dive"], limit=10)
    if not ids:
        print("No emails found.")
        mail.logout()
        return 1

    print(f"\nFound {len(ids)} emails. Reviewing one at a time...\n")

    for idx, email_id in enumerate(ids, 1):
        status, msg_data = mail.fetch(email_id, "(RFC822)")
        if status != "OK":
            print(f"[{idx}] Failed to fetch email {email_id}")
            continue

        raw_email = msg_data[0][1]
        msg = email.message_from_bytes(raw_email)

        sender = msg.get("From", "Unknown")
        subject_raw = msg.get("Subject", "No Subject")
        subject = decode_header_value(subject_raw)
        date = msg.get("Date", "Unknown")
        profile = _profile_for_sender(sender)

        _, raw_content, html_content = get_email_body(msg, sender=sender)
        links = extract_hyperlinks(raw_content)

        print()
        print("=" * 70)
        print(f"  EMAIL {idx} / {len(ids)}")
        print("=" * 70)
        print(f"  ID:       {email_id.decode() if isinstance(email_id, bytes) else email_id}")
        print(f"  From:     {sender}")
        print(f"  Subject:  {subject}")
        print(f"  Date:     {date}")
        print()
        print("  DOWNLOADER PROFILE:")
        for k, v in profile.items():
            print(f"    {k:<20} {'YES' if v else 'no'}")
        print()
        print(f"  HTML body size: {len(html_content)} chars")
        print(f"  Links found:    {len(links)}")

        if html_content:
            structure = analyze_html_structure(html_content)
            print()
            print(f"  STRUCTURE:")
            print(f"    Headings: {structure['heading_count']}")
            if structure['headings']:
                for h in structure['headings'][:6]:
                    print(f"      • {h[:70]}")
                if len(structure['headings']) > 6:
                    print(f"      ... and {len(structure['headings']) - 6} more")
            print(f"    Images:   {structure['images']}")
            print(f"    Tables:   {structure['tables']}")
            print(f"    Divs:     {structure['divs']}")

            if structure['action_links']:
                print()
                print(f"  ACTION LINKS ({len(structure['action_links'])}):")
                for text, href in structure['action_links'][:5]:
                    print(f"    '{text[:40]}' -> {href[:80]}...")

        print()
        print("  EXTRACTED URLS (first 10):")
        for i, url in enumerate(links[:10], 1):
            print(f"    {i:>2}. {url[:90]}")
        if len(links) > 10:
            print(f"        ... and {len(links) - 10} more")

        print()
        print("-" * 70)
        # Interactive pause removed for batch review mode

    mail.logout()
    print("\nDone.")
    return 0


if __name__ == "__main__":
    exit(main())
