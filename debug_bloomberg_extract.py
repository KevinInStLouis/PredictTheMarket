from pathlib import Path
from email_segmenter import extract_segments_from_html

files = list(Path('downloaded_emails').glob('*Canada*surprise*recession.html'))
if not files:
    print("HTML file not found")
    exit(1)

f = files[0]
html = f.read_text(encoding='utf-8')
segments = extract_segments_from_html(html, source="Bloomberg <noreply@news.bloomberg.com>")
print(f"Segments found: {len(segments)}")
for seg in segments:
    print(f"  Headline: {seg.headline}")
    print(f"  has_full_text: {seg.has_full_text}")
    print(f"  full_text length: {len(seg.full_text)}")
    print()
