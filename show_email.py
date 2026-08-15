import json
from pathlib import Path
import sys

# Find file by pattern
pattern = sys.argv[1] if len(sys.argv) > 1 else "*"
files = list(Path('downloaded_emails').glob(f'{pattern}.json'))
if not files:
    print(f"No files matching: {pattern}")
    sys.exit(1)

f = sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[0]
data = json.loads(f.read_text(encoding='utf-8'))

print(f"Subject: {data.get('subject', 'Unknown')}")
print(f"Sender:  {data.get('sender', 'Unknown')}")
print(f"Date:    {data.get('date', 'Unknown')}")
print()

for i, seg in enumerate(data.get('segments', []), 1):
    headline = seg.get('headline', 'Untitled')
    links = seg.get('links', [])
    if not links and seg.get('link'):
        links = [{'text': seg.get('link_text', ''), 'url': seg.get('link', '')}]
    print(f"{i:3d} | {headline[:70]:<70} | {len(links)} link(s)")
    for li, lnk in enumerate(links, 1):
        txt = lnk.get('text', '')[:35]
        url = lnk.get('url', '')[:70]
        print(f"      [{li}] {txt} -> {url}...")
    print()
