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

# Find landmarks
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

print(f"read_in_browser tag: {read_in_browser.name}")
print(f"read_in_browser parent: {read_in_browser.parent.name if read_in_browser.parent else None}")
print(f"read_in_browser grandparent: {read_in_browser.parent.parent.name if read_in_browser.parent and read_in_browser.parent.parent else None}")
print()

# Try a simpler approach: find all elements in document order and collect text
# between the two landmarks
started = False
article_parts = []
for elem in soup.find('body').find_all():
    if elem == read_in_browser:
        started = True
        continue
    if elem == wrapper:
        break
    if started and elem.name == 'p':
        txt = elem.get_text(separator=' ', strip=True)
        if len(txt) > 20:
            article_parts.append(txt)

print(f"Article parts found: {len(article_parts)}")
for part in article_parts[:5]:
    print(f"  [{len(part)}] {part[:100]}")
