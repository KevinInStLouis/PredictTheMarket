import json
from pathlib import Path

f = Path('downloaded_emails/0001_Fri,_29_May_2026_12_31_14_-0400_(EDT)_Retail_Dive__retail@divenewsletter.com__May_29_-_Old_Navy_fumbles___Destination_XL_rejects_take-private_offer.json')
data = json.loads(f.read_text(encoding='utf-8'))
for seg in data['segments'][:8]:
    print(f"Headline: {seg['headline']}")
    print(f"  Links: {len(seg.get('links', []))}")
    for l in seg.get('links', []):
        print(f"    - {l.get('text','')[:30]} -> {l.get('url','')[:70]}...")
    print()
