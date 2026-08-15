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

body = soup.find('body')
if not body:
    print("No body")
    exit(1)

# Find wrapper heading
wrapper = None
for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'div']):
    txt = h.get_text(strip=True).lower()
    if "what you need to know" in txt or "what you'll need to know" in txt:
        wrapper = h
        print(f"Found wrapper: {h.name} -> '{h.get_text(strip=True)}'")
        break
else:
    print("Wrapper NOT FOUND")

# Find "Read in browser" link
read_in_browser = None
for a in soup.find_all('a'):
    t = a.get_text(strip=True).lower()
    if 'read in browser' in t or 'view in browser' in t:
        read_in_browser = a
        print(f"Found read_in_browser: '{a.get_text(strip=True)}'")
        break
else:
    print("Read in browser NOT FOUND")

if not read_in_browser or not wrapper:
    print("Missing landmarks")
    exit(1)

# Check if read_in_browser is inside a <p>
rib_parent_p = read_in_browser.find_parent('p')
print(f"read_in_browser parent <p>: {rib_parent_p is not None}")
if rib_parent_p:
    print(f"  parent p text: {rib_parent_p.get_text(strip=True)[:80]}")

# Check all <p> tags
all_ps = soup.find_all('p')
print(f"\nTotal <p> tags: {len(all_ps)}")
started = False
for i, p in enumerate(all_ps):
    txt = p.get_text(strip=True)
    if read_in_browser in p.descendants:
        print(f"  p[{i}] CONTAINS read_in_browser: {txt[:60]}")
        started = True
        continue
    if p == rib_parent_p:
        print(f"  p[{i}] IS rib_parent_p: {txt[:60]}")
        started = True
        continue
    if wrapper in p.descendants:
        print(f"  p[{i}] CONTAINS wrapper: {txt[:60]}")
        break
    if started and len(txt) > 20:
        print(f"  p[{i}] ARTICLE: {txt[:80]}")
