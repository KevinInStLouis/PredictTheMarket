import json
from pathlib import Path

files = list(Path('downloaded_emails').glob('*Canada*surprise*recession*.json'))
if not files:
    print("File not found")
    exit(1)

f = files[0]
data = json.loads(f.read_text(encoding='utf-8'))
print(f"Email: {data['subject']}")
print(f"Segments: {len(data['segments'])}\n")
for seg in data['segments']:
    links = seg.get('links', [])
    print(f"Headline: {seg['headline']}")
    print(f"  Links: {len(links)}")
    for l in links:
        print(f"    - {l.get('text','')[:35]} -> {l.get('url','')[:70]}...")
    print()
