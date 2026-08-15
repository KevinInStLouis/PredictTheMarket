"""
Test the new email download format: raw HTML + JSON metadata/links.
"""
from __future__ import annotations

import json
from pathlib import Path
from gmail_downloader import (
    PRESETS, connect_to_gmail, search_emails_from_senders,
    download_emails, save_hyperlinks_to_csv, HYPERLINKS_CSV,
)


def main():
    print("=" * 70)
    print("  TEST: New download format (HTML + JSON per email)")
    print("=" * 70)

    # Load credentials
    cfg = json.loads(Path("gmail_config.json").read_text(encoding="utf-8"))
    mail = connect_to_gmail(cfg["username"], cfg["password"])

    # Search deep-dive, limit 1
    ids = search_emails_from_senders(mail, PRESETS["deep-dive"], limit=1)
    if not ids:
        print("No emails found.")
        mail.logout()
        return 1

    print(f"\nDownloading {len(ids)} email(s)...\n")
    downloaded, hyperlinks = download_emails(mail, ids)

    if hyperlinks:
        save_hyperlinks_to_csv(hyperlinks, HYPERLINKS_CSV)

    mail.logout()

    # Show what was saved
    output_dir = Path("downloaded_emails")
    recent = sorted(output_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:5]

    print("\n" + "=" * 70)
    print("  FILES SAVED")
    print("=" * 70)
    for f in recent:
        size = f.stat().st_size
        size_str = f"{size / 1024:.1f} KB" if size < 1024 * 1024 else f"{size / (1024 * 1024):.1f} MB"
        print(f"  {f.name:<70} {size_str:>10}")

    # Show JSON content
    json_files = [f for f in recent if f.suffix == ".json"]
    if json_files:
        print("\n" + "=" * 70)
        print("  JSON METADATA")
        print("=" * 70)
        data = json.loads(json_files[0].read_text(encoding="utf-8"))
        print(f"  Sender:   {data['sender']}")
        print(f"  Subject:  {data['subject']}")
        print(f"  Date:     {data['date']}")
        print(f"  Links:    {len(data['links'])} URLs")
        print(f"  Profile:  {data['profile']}")
        print("\n  First 5 links:")
        for url in data['links'][:5]:
            print(f"    - {url[:100]}")

    # Show HTML preview
    html_files = [f for f in recent if f.suffix == ".html"]
    if html_files:
        print("\n" + "=" * 70)
        print("  HTML PREVIEW (first 20 lines)")
        print("=" * 70)
        html = html_files[0].read_text(encoding="utf-8")
        for i, line in enumerate(html.splitlines()[:20], 1):
            print(f"  {i:>2}| {line[:100]}")

    return 0


if __name__ == "__main__":
    exit(main())
