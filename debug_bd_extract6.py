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

# Find the OMB headline specifically
for a in soup.find_all('a', href=True):
    txt = a.get_text(strip=True)
    if 'OMB' in txt:
        print(f"Found OMB headline: {txt}")
        print(f"  href: {a['href'][:60]}")
        
        # Walk up to outer tr
        story_tr = None
        current = a
        while current and current.name != 'body':
            current = current.parent
            if current and current.name == 'tr':
                story_tr = current
        
        if story_tr:
            print(f"  Outer <tr> found, length: {len(story_tr.get_text(strip=True))}")
            all_p = story_tr.find_all('p')
            print(f"  <p> tags in outer tr: {len(all_p)}")
            for p in all_p:
                ptxt = p.get_text(strip=True)
                print(f"    p text ({len(ptxt)}): {ptxt[:80]}")
        break
else:
    print("OMB headline not found")
