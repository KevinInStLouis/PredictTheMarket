from pathlib import Path
from bs4 import BeautifulSoup

files = list(Path('downloaded_emails').glob('*Breaking_Defense*.html'))
if not files:
    print("HTML file not found")
    exit(1)

f = files[0]
html = f.read_text(encoding='utf-8')
soup = BeautifulSoup(html, 'html.parser')
for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
    tag.decompose()

for a in soup.find_all('a', href=True):
    txt = a.get_text(strip=True)
    if 'OMB' not in txt:
        continue
    
    headline = txt
    print(f"HEADLINE: {headline}")
    
    story_tr = None
    current = a
    while current and current.name != 'body':
        current = current.parent
        if current and current.name == 'tr':
            story_tr = current
    
    for p in story_tr.find_all('p'):
        ptxt = p.get_text(strip=True)
        print(f"  p text ({len(ptxt)} chars):")
        print(f"    {ptxt[:100]}")
        print(f"    len>30: {len(ptxt) > 30}")
        print(f"    ptxt!=headline: {ptxt != headline}")
        skip_words = ['breaking defense', 'po box', 'unsubscribe', 'new york']
        has_skip = any(x in ptxt.lower() for x in skip_words)
        print(f"    has_skip: {has_skip}")
        print(f"    WOULD PASS: {len(ptxt) > 30 and ptxt != headline and not has_skip}")
    break
