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

stories = []
for a in soup.find_all('a', href=True):
    txt = a.get_text(strip=True)
    href = a['href']
    
    # Filter for headlines
    if len(txt) < 30 or any(x in txt.lower() for x in ['unsubscribe', 'learn more', 'advanced autonomy', 'presented by', 'boeing']):
        continue
    if 'breakingdefense.com' not in href.lower():
        continue
    
    headline = txt
    
    # Walk up to find the outer story row <tr>
    # a → td → tr → tbody → table → div → div → td → tr (outer)
    story_tr = None
    current = a
    while current and current.name != 'body':
        current = current.parent
        if current and current.name == 'tr':
            # Check if this tr contains both the headline and a <p>
            # We want the OUTERMOST tr that does
            story_tr = current
    
    if not story_tr:
        continue
    
    # Find snippet <p> within the outer story tr
    snippets = []
    for p in story_tr.find_all('p'):
        ptxt = p.get_text(strip=True)
        if len(ptxt) > 30 and ptxt != headline and not any(x in ptxt.lower() for x in ['breaking defense', 'po box', 'unsubscribe', 'new york']):
            snippets.append(ptxt)
    
    if not snippets:
        continue
    
    snippet = max(snippets, key=len)
    
    if not any(s['headline'] == headline for s in stories):
        stories.append({'headline': headline, 'href': href, 'snippet': snippet})

print(f"Found {len(stories)} stories\n")
for i, s in enumerate(stories, 1):
    print(f"{i}. {s['headline']}")
    print(f"   {s['snippet'][:120]}...")
    print()
