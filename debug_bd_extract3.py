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

# Find EDITOR'S CHOICE marker
editor_choice = None
for elem in soup.find_all(['div', 'p', 'td', 'span', 'strong', 'b', 'h1', 'h2', 'h3']):
    txt = elem.get_text(strip=True).lower()
    if "editor's choice" in txt or "editor�s choice" in txt:
        editor_choice = elem
        print(f"Found EDITOR'S CHOICE: {elem.name}")
        break

stories = []
for tr in soup.find_all('tr'):
    # Only process rows after EDITOR'S CHOICE
    if editor_choice:
        # Check if this tr comes after editor_choice in document order
        pos = tr.compare_document_position(editor_choice)
        if pos & 4:  # editor_choice precedes tr
            pass  # ok, tr is after editor_choice
        else:
            continue  # skip, tr is before editor_choice
    
    # Find headline link in this row
    links = [a for a in tr.find_all('a', href=True) 
             if len(a.get_text(strip=True)) > 30 
             and not any(x in a.get_text(strip=True).lower() for x in ['unsubscribe', 'learn more'])]
    if not links:
        continue
    
    headline = links[0].get_text(strip=True)
    href = links[0]['href']
    
    # Find snippet: look for <p> tags with substantial text that is NOT the headline
    snippets = []
    for p in tr.find_all('p'):
        txt = p.get_text(strip=True)
        if len(txt) > 30 and txt != headline and not any(x in txt.lower() for x in ['breaking defense', 'po box', 'unsubscribe', 'new york']):
            snippets.append(txt)
    
    if not snippets:
        continue
    
    snippet = max(snippets, key=len)
    
    # Avoid duplicates
    if not any(s['headline'] == headline for s in stories):
        stories.append({'headline': headline, 'href': href, 'snippet': snippet})

print(f"\nFound {len(stories)} stories\n")
for i, s in enumerate(stories, 1):
    print(f"{i}. {s['headline']}")
    print(f"   {s['snippet'][:120]}...")
    print()
