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

# Strategy: find all <tr> rows that contain both a headline <a> and a snippet <p>
stories = []
for tr in soup.find_all('tr'):
    links = [a for a in tr.find_all('a', href=True) 
             if len(a.get_text(strip=True)) > 30 
             and not any(x in a.get_text(strip=True).lower() for x in ['unsubscribe', 'learn more'])]
    paragraphs = [p for p in tr.find_all(['p', 'td']) 
                  if len(p.get_text(strip=True)) > 20
                  and not any(x in p.get_text(strip=True).lower() for x in ['breaking defense', 'po box', 'unsubscribe'])]
    
    if links and paragraphs:
        headline = links[0].get_text(strip=True)
        href = links[0]['href']
        # Get the longest paragraph as snippet
        snippet = max((p.get_text(strip=True) for p in paragraphs), key=len)
        # Avoid duplicates
        if not any(s['headline'] == headline for s in stories):
            stories.append({'headline': headline, 'href': href, 'snippet': snippet})

print(f"Found {len(stories)} stories\n")
for i, s in enumerate(stories, 1):
    print(f"{i}. {s['headline']}")
    print(f"   {s['snippet'][:120]}...")
    print()
