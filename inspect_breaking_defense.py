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

print("=== HEADINGS ===")
for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
    txt = h.get_text(strip=True)
    print(f"  <{h.name}> {txt[:100]}")

print("\n=== ALL LINKS WITH TEXT ===")
for a in soup.find_all('a', href=True):
    txt = a.get_text(strip=True)
    if txt and len(txt) > 10:
        print(f"  {txt[:60]} -> {a['href'][:80]}")

print("\n=== BODY TEXT PREVIEW ===")
body = soup.find('body')
if body:
    text = body.get_text(separator='\n', strip=True)
    print(text[:2000])
