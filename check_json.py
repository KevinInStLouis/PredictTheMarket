import json
from pathlib import Path
import sys

files = sorted(Path("downloaded_emails").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
if not files:
    print("No JSON files found.")
    sys.exit(1)

with open(files[0], "r", encoding="utf-8") as f:
    data = json.load(f)

print("Subject:", data["subject"])
print("Segments:", len(data.get("segments", [])))
for i, seg in enumerate(data.get("segments", [])[:5], 1):
    print()
    print(f"  {i}. {seg['headline']}")
    print(f"     [{seg.get('category', '?')}] {seg['snippet'][:100]}...")
    print(f"     link: {seg['link'][:60]}...")
    print(f"     has_full_text: {seg.get('has_full_text', False)}")
