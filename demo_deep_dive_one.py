"""
Demo: download the most recent Deep Dive email and show the result.
"""
from __future__ import annotations

import json
import imaplib
import email
from pathlib import Path
from datetime import datetime

from gmail_downloader import (
    IMAP_SERVER,
    IMAP_PORT,
    PRESETS,
    connect_to_gmail,
    search_emails_from_senders,
    download_emails,
    save_hyperlinks_to_csv,
    HYPERLINKS_CSV,
)


def main():
    print("=" * 70)
    print("  DEMO: Download the most recent Deep Dive email")
    print("=" * 70)

    preset_name = "deep-dive"
    senders = PRESETS[preset_name]
    print(f"\nPreset: {preset_name}")
    print(f"Senders: {senders}")

    # Load credentials
    config_path = Path("gmail_config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    username = cfg["username"]
    password = cfg["password"]

    # Connect
    print(f"\nConnecting to {IMAP_SERVER}...")
    mail = connect_to_gmail(username, password)

    # Search
    print(f"\nSearching for emails from {len(senders)} sender(s)...")
    email_ids = search_emails_from_senders(mail, senders, limit=1)

    if not email_ids:
        print("No Deep Dive emails found.")
        mail.logout()
        return 1

    print(f"Found {len(email_ids)} email(s). Downloading the most recent...")

    # Download just this one
    downloaded_count, hyperlinks = download_emails(mail, email_ids)

    if hyperlinks:
        save_hyperlinks_to_csv(hyperlinks, HYPERLINKS_CSV)

    # Find the file we just saved
    output_dir = Path("downloaded_emails")
    files = sorted(output_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        print("No file was saved.")
        mail.logout()
        return 1

    latest = files[0]

    print(f"\nSaved to: {latest.name}")
    print(f"File size: {latest.stat().st_size} bytes")
    print(f"Hyperlinks extracted: {len(hyperlinks)}")

    mail.logout()

    # Show contents
    print("\n" + "=" * 70)
    print("  SAVED FILE")
    print("=" * 70)
    text = latest.read_text(encoding="utf-8")
    # Print first 150 lines
    for i, line in enumerate(text.splitlines()[:150], 1):
        print(f"{i:>4}| {line}")
    remaining = len(text.splitlines()) - 150
    if remaining > 0:
        print(f"\n... ({remaining} more lines)")
    print("=" * 70)

    return 0


if __name__ == "__main__":
    exit(main())
