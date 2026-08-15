import json
from pathlib import Path
from email_segmenter import extract_segments_from_html

for html_path in sorted(Path('downloaded_emails').glob('*.html'), key=lambda p: p.stat().st_mtime):
    json_path = html_path.with_suffix('.json')
    if not json_path.exists():
        continue
    data = json.loads(json_path.read_text(encoding='utf-8'))
    html = html_path.read_text(encoding='utf-8')
    segments = extract_segments_from_html(html, source=data.get('sender', ''))
    old_segments = data.get('segments', [])
    new_segments = []
    for seg in segments:
        d = seg.to_dict()
        # If the new extraction already marked this as full-text (e.g. Bloomberg auto-extract),
        # preserve it. Otherwise, restore user-captured text from the old segment if present.
        if d.get('has_full_text') and d.get('full_text'):
            pass  # keep auto-extracted full text
        else:
            for old in old_segments:
                if old.get('headline') == d['headline']:
                    d['has_full_text'] = old.get('has_full_text', False)
                    d['full_text'] = old.get('full_text', '')
                    break
            else:
                d['has_full_text'] = False
                d['full_text'] = ''
        new_segments.append(d)
    data['segments'] = new_segments
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    total_links = sum(len(s.get('links', [])) for s in new_segments)
    print(f"Re-segmented: {json_path.name} -> {len(new_segments)} segments, {total_links} total links")
