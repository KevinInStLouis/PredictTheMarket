from pathlib import Path
from bs4 import BeautifulSoup, NavigableString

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

# Strategy: Bloomberg main article is usually in a table/div near the top,
# after "Read in browser" and before "What You Need to Know Today"
# Let's find the main article by looking for the first substantial text block
# that isn't a header/footer

body = soup.find('body')
if not body:
    print("No body found")
    exit(1)

# Find the "What You Need to Know" heading
wrapper = None
for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'div']):
    txt = h.get_text(strip=True).lower()
    if "what you need to know" in txt or "what you'll need to know" in txt:
        wrapper = h
        print(f"Found wrapper heading: {h.name} -> '{h.get_text(strip=True)}'")
        break

# Find "Read in browser" link
read_in_browser = None
for a in soup.find_all('a'):
    if 'read in browser' in a.get_text(strip=True).lower() or 'view in browser' in a.get_text(strip=True).lower():
        read_in_browser = a
        print(f"Found 'Read in browser' link: {a.get_text(strip=True)}")
        break

# The main article should be between read_in_browser and wrapper
if read_in_browser and wrapper:
    print("\n=== Extracting text between 'Read in browser' and wrapper ===")
    # Collect all elements between these two
    article_parts = []
    started = False
    for elem in body.descendants:
        if not hasattr(elem, 'name'):
            continue
        if elem == read_in_browser or read_in_browser in elem.parents:
            started = True
            continue
        if elem == wrapper or wrapper in elem.parents:
            break
        if started and elem.name in ('p', 'div', 'td', 'span'):
            txt = elem.get_text(strip=True)
            if len(txt) > 20 and not any(x in txt.lower() for x in ['unsubscribe', 'privacy policy', 'view in browser']):
                article_parts.append(txt)
    
    article = '\n\n'.join(article_parts)
    print(f"Extracted length: {len(article)}")
    print(article[:1500])
else:
    print("Could not find boundaries")
    # Fallback: just show all paragraphs with substantial text
    print("\n=== All substantial paragraphs ===")
    for p in soup.find_all('p'):
        txt = p.get_text(strip=True)
        if len(txt) > 50:
            print(f"[{len(txt)}] {txt[:100]}")
