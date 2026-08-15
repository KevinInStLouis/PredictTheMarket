"""
Demo: download exactly one Gmail and show every step of the process.
"""
from __future__ import annotations

import json
import imaplib
import email
from pathlib import Path
from datetime import datetime

# Re-use the pipeline from gmail_downloader
from gmail_downloader import (
    IMAP_SERVER,
    IMAP_PORT,
    OUTPUT_DIR,
    HYPERLINKS_CSV,
    connect_to_gmail,
    get_email_body,
    save_email,
    extract_hyperlinks,
    save_hyperlinks_to_csv,
    logger,
)


def main():
    print("=" * 70)
    print("  DEMO: Download exactly 1 Gmail — full pipeline walkthrough")
    print("=" * 70)

    # ------------------------------------------------------------------
    # 1. Load saved credentials
    # ------------------------------------------------------------------
    config_path = Path("gmail_config.json")
    if not config_path.exists():
        print("ERROR: No gmail_config.json found. Run gmail_downloader.py interactively first.")
        return 1

    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    username = cfg["username"]
    password = cfg["password"]
    print(f"\n[1] Loaded credentials for: {username}")

    # ------------------------------------------------------------------
    # 2. Connect to Gmail IMAP
    # ------------------------------------------------------------------
    print(f"[2] Connecting to {IMAP_SERVER}:{IMAP_PORT} via SSL...")
    mail = connect_to_gmail(username, password)
    print("    -> Login successful")

    # ------------------------------------------------------------------
    # 3. Select inbox and search for the most recent email
    # ------------------------------------------------------------------
    print("[3] Selecting inbox and searching for the most recent email...")
    mail.select("inbox")
    status, messages = mail.search(None, "ALL")

    if status != "OK" or not messages[0]:
        print("    -> No emails found in inbox.")
        return 1

    all_ids = messages[0].split()
    email_id = all_ids[-1]  # most recent
    print(f"    -> Found {len(all_ids)} total emails; picking ID {email_id.decode()} (most recent)")

    # ------------------------------------------------------------------
    # 4. Fetch raw RFC822 bytes
    # ------------------------------------------------------------------
    print("[4] Fetching raw RFC822 bytes from server...")
    status, msg_data = mail.fetch(email_id, "(RFC822)")
    raw_email = msg_data[0][1]
    print(f"    -> Downloaded {len(raw_email)} raw bytes")

    # ------------------------------------------------------------------
    # 5. Parse into EmailMessage object
    # ------------------------------------------------------------------
    print("[5] Parsing raw bytes into EmailMessage...")
    msg = email.message_from_bytes(raw_email)
    sender = msg.get("From", "Unknown")
    subject = msg.get("Subject", "No Subject")
    date = msg.get("Date", datetime.now().isoformat())
    print(f"    -> From:    {sender}")
    print(f"    -> Subject: {subject}")
    print(f"    -> Date:    {date}")

    # ------------------------------------------------------------------
    # 6. Extract body (plain + HTML heuristic)
    # ------------------------------------------------------------------
    print("[6] Walking MIME parts to extract body content...")
    body, raw_content = get_email_body(msg, sender=sender)
    print(f"    -> Final body length: {len(body)} chars")
    print(f"    -> Raw content length (for link extraction): {len(raw_content)} chars")

    # ------------------------------------------------------------------
    # 7. Save to downloaded_emails/
    # ------------------------------------------------------------------
    print("[7] Saving formatted email to downloaded_emails/...")
    filepath = save_email(sender, subject, date, body, index=1)
    print(f"    -> Saved to: {filepath}")

    # ------------------------------------------------------------------
    # 8. Extract hyperlinks
    # ------------------------------------------------------------------
    print("[8] Extracting hyperlinks from raw content...")
    links = extract_hyperlinks(raw_content)
    print(f"    -> Found {len(links)} hyperlink(s)")
    for i, url in enumerate(links[:5], 1):
        print(f"       {i}. {url[:80]}")
    if len(links) > 5:
        print(f"       ... and {len(links) - 5} more")

    # ------------------------------------------------------------------
    # 9. Append to gmail_hyperlinks.csv
    # ------------------------------------------------------------------
    if links:
        print("[9] Appending hyperlinks to gmail_hyperlinks.csv...")
        hyperlinks = [
            (url, sender, subject, date, filepath.name)
            for url in links
        ]
        save_hyperlinks_to_csv(hyperlinks, HYPERLINKS_CSV)
        print(f"    -> CSV updated: {HYPERLINKS_CSV}")
    else:
        print("[9] No hyperlinks to save.")

    # ------------------------------------------------------------------
    # 10. Logout
    # ------------------------------------------------------------------
    print("[10] Logging out...")
    mail.logout()
    print("    -> Done.")

    # ------------------------------------------------------------------
    # 11. Display the saved file
    # ------------------------------------------------------------------
    print("\n" + "=" * 70)
    print("  SAVED FILE CONTENTS")
    print("=" * 70)
    print()
    print(filepath.read_text(encoding="utf-8"))
    print("=" * 70)

    return 0


if __name__ == "__main__":
    exit(main())
