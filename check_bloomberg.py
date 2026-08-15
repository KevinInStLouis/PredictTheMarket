import json
from pathlib import Path

files = list(Path('downloaded_emails').glob('*Canada*surprise*recession.json'))
if not files:
    print("File not found")
    exit(1)

f = files[0]
data = json.loads(f.read_text(encoding='utf-8'))
print(f"Email: {data['subject']}")
print(f"Segments: {len(data['segments'])}\n")

for seg in data['segments']:
    print(f"Headline: {seg['headline']}")
    print(f"  has_full_text: {seg.get('has_full_text')}")
    print(f"  full_text length: {len(seg.get('full_text', ''))}")
    if seg.get('full_text'):
        print(f"  Preview: {seg['full_text'][:300]}...")
    print(f"  links: {len(seg.get('links', []))}")
    print()
