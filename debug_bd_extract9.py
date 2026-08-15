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
    
    story_tr = None
    current = a
    while current and current.name != 'body':
        current = current.parent
        if current and current.name == 'tr':
            story_tr = current
    
    for p in story_tr.find_all('p'):
        ptxt = p.get_text(strip=True)
        skip_words = ['breaking defense', 'po box', 'unsubscribe', 'new york']
        for sw in skip_words:
            if sw in ptxt.lower():
                print(f"SKIP WORD FOUND: '{sw}'")
                print(f"  In text: {ptxt}")
        print(f"FULL PTXT ({len(ptxt)}): {ptxt}")
    break
