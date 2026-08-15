from pathlib import Path
from bs4 import BeautifulSoup

files = list(Path('downloaded_emails').glob('*Canada*surprise*recession.html'))
if not files:
    print("HTML file not found")
    exit(1)

f = files[0]
html = f.read_text(encoding='utf-8')
soup = BeautifulSoup(html, 'html.parser')
for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
    tag.decompose()

# Find elements between Read in browser and What You Need to Know
read_in_browser = None
for a in soup.find_all('a'):
    t = a.get_text(strip=True).lower()
    if 'read in browser' in t or 'view in browser' in t:
        read_in_browser = a
        break

wrapper = None
for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'div']):
    txt = h.get_text(strip=True).lower()
    if "what you need to know" in txt or "what you'll need to know" in txt:
        wrapper = h
        break

if read_in_browser and wrapper:
    # Get all top-level elements in body, or walk siblings
    started = False
    for elem in soup.find('body').descendants:
        if not hasattr(elem, 'name'):
            continue
        if elem == read_in_browser:
            started = True
            continue
        if elem == wrapper:
            break
        if started and elem.name in ('p', 'div'):
            txt = elem.get_text(separator=' ', strip=True)
            if len(txt) > 10:
                print(f"<{elem.name}> len={len(txt)}: {txt[:120]}")
