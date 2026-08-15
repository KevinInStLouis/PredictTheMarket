from pathlib import Path
from bs4 import BeautifulSoup

html = Path('downloaded_emails/0001_Fri,_29_May_2026_12_31_14_-0400_(EDT)_Retail_Dive__retail@divenewsletter.com__May_29_-_Old_Navy_fumbles___Destination_XL_rejects_take-private_offer.html').read_text(encoding='utf-8')
soup = BeautifulSoup(html, 'html.parser')

# Find the Old Navy h3
h3 = None
for h in soup.find_all('h3'):
    if 'Old Navy' in h.get_text(strip=True):
        h3 = h
        break

if h3:
    print('H3:', h3.get_text(strip=True))
    parent = h3.find_parent(['table', 'div', 'td'])
    print('PARENT:', parent.name if parent else None)
    if parent:
        for a in parent.find_all('a', href=True):
            txt = a.get_text(strip=True)
            if txt:
                print(f'  LINK: {txt[:50]} -> {a["href"][:80]}')
    print('SIBLINGS of h3:')
    for sib in h3.find_next_siblings():
        print(f'  {sib.name}: {sib.get_text(strip=True)[:80]}')
        for a in sib.find_all('a', href=True):
            print(f'    -> {a.get_text(strip=True)[:30]}: {a["href"][:80]}')
