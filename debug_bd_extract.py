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

# Find all substantial <a> tags that look like headlines
# Filter out the ad, footer, etc.
headlines = []
for a in soup.find_all('a', href=True):
    txt = a.get_text(strip=True)
    href = a['href']
    if len(txt) > 30 and not any(x in txt.lower() for x in ['unsubscribe', 'learn more', 'advanced autonomy', 'presented by']):
        # Check if it's a tracking link (Breaking Defense uses info.breakingdefense.com)
        if 'breakingdefense.com' in href.lower():
            headlines.append(a)

print(f"Found {len(headlines)} headline links\n")

for i, a in enumerate(headlines, 1):
    headline = a.get_text(strip=True)
    href = a['href']
    print(f"{i}. HEADLINE: {headline}")
    print(f"   URL: {href[:80]}...")
    
    # Find the nearest <p> tag after this <a> in document order
    snippet = ""
    for elem in a.find_all_next(['p', 'div', 'td']):
        txt = elem.get_text(strip=True)
        if txt and txt != headline and len(txt) > 20 and not any(x in txt.lower() for x in ['breaking defense', 'po box', 'unsubscribe', 'new york']):
            # Make sure it's not another headline
            if len(txt) < 300 and not txt.startswith('EXCLUSIVE') and not txt.startswith('ICYMI'):
                snippet = txt
                break
            elif len(txt) >= 300:
                snippet = txt[:300]
                break
    
    print(f"   SNIPPET: {snippet[:120]}..." if snippet else "   SNIPPET: (none found)")
    print()
