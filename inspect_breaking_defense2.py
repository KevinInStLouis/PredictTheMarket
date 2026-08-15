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

# Find EDITOR'S CHOICE section
editor_choice = None
for elem in soup.find_all(['div', 'p', 'td', 'span', 'strong', 'b']):
    txt = elem.get_text(strip=True).lower()
    if "editor's choice" in txt or "editor�s choice" in txt:
        editor_choice = elem
        print(f"Found EDITOR'S CHOICE: {elem.name} -> '{elem.get_text(strip=True)}'")
        break

if not editor_choice:
    print("EDITOR'S CHOICE not found")
    exit(1)

# Look at siblings/children after EDITOR'S CHOICE
print("\n=== Elements after EDITOR'S CHOICE ===")
for elem in editor_choice.find_all_next():
    txt = elem.get_text(strip=True)
    if len(txt) > 100:
        print(f"<{elem.name}> len={len(txt)}: {txt[:120]}")
    elif len(txt) > 20:
        print(f"<{elem.name}> len={len(txt)}: {txt}")
    # Stop at footer
    if 'unsubscribe' in txt.lower() and len(txt) < 50:
        print(f"(stopping at footer: {txt})")
        break
