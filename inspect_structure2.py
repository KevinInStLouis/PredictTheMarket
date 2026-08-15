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
    
    # Walk up to table row
    tr = h3.find_parent('tr')
    if tr:
        print('\nSIBLING TRs in same table:')
        for sib_tr in tr.find_next_siblings('tr'):
            txt = sib_tr.get_text(strip=True)
            if txt:
                print(f'  TR text: {txt[:100]}')
                for a in sib_tr.find_all('a', href=True):
                    print(f'    -> {a.get_text(strip=True)[:30]}: {a["href"][:80]}')
            # Only check next 3 sibling rows
            break
    
    # Walk up to table
    table = h3.find_parent('table')
    if table:
        print('\nNext table sibling:')
        next_table = table.find_next_sibling()
        if next_table:
            print(f'  {next_table.name}: {next_table.get_text(strip=True)[:100]}')
            for a in next_table.find_all('a', href=True):
                print(f'    -> {a.get_text(strip=True)[:30]}: {a["href"][:80]}')
