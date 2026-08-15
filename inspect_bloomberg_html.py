from pathlib import Path
from bs4 import BeautifulSoup

files = list(Path('downloaded_emails').glob('*Canada*surprise*recession.html'))
if not files:
    print("HTML file not found")
    exit(1)

f = files[0]
html = f.read_text(encoding='utf-8')
soup = BeautifulSoup(html, 'html.parser')

# Remove scripts/styles
for tag in soup(['script', 'style', 'noscript', 'meta', 'head']):
    tag.decompose()

# Look for article-like containers
body = soup.find('body')
if body:
    text = body.get_text(separator='\n', strip=True)
    # Write to file to avoid encoding issues
    out = Path('debugging/bloomberg_body_preview.txt')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text[:3000], encoding='utf-8')
    print(f"Body text length: {len(text)}")
    print(f"Preview saved to: {out}")

# Look for specific article containers
print("\n=== Looking for article containers ===")
found = []
for div in soup.find_all(['div', 'td', 'article']):
    cls = div.get('class', [])
    cls_str = ' '.join(cls) if isinstance(cls, list) else str(cls)
    if any(k in cls_str.lower() for k in ['article', 'story', 'content', 'body', 'text']):
        txt = div.get_text(separator='\n', strip=True)
        if len(txt) > 500:
            found.append((div.name, cls_str, txt))

for tag, cls, txt in found[:5]:
    print(f"Tag: {tag}, class: {cls}, length: {len(txt)}")
    print(txt[:300].replace('\n', ' '))
    print("---")
