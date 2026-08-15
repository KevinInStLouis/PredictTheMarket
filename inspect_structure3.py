from pathlib import Path
from bs4 import BeautifulSoup

html = Path('downloaded_emails/0001_Fri,_29_May_2026_12_31_14_-0400_(EDT)_Retail_Dive__retail@divenewsletter.com__May_29_-_Old_Navy_fumbles___Destination_XL_rejects_take-private_offer.html').read_text(encoding='utf-8')
soup = BeautifulSoup(html, 'html.parser')

# Search for any "Read more" links
print('All "Read more" / "Read More" links in email:')
for a in soup.find_all('a', href=True):
    txt = a.get_text(strip=True)
    if 'read more' in txt.lower() or 'read in' in txt.lower() or 'continue' in txt.lower():
        print(f'  TEXT: {txt}')
        print(f'  HREF: {a["href"][:100]}')
        print()

# Also look at the Bloomberg email which might have a different structure
print('\n--- Bloomberg email ---')
html2 = Path('downloaded_emails/0009_Fri,_29_May_2026_22_20_59_+0000__Bloomberg___noreply@news.bloomberg.com__Canada_s_surprise_recession.html').read_text(encoding='utf-8')
soup2 = BeautifulSoup(html2, 'html.parser')

# Find a story with headline and see if it has a Read more link
for h in soup2.find_all(['h1','h2','h3']):
    headline = h.get_text(strip=True)
    if len(headline) > 20 and 'Bloomberg' not in headline and 'newsletter' not in headline.lower():
        print(f'\nHeadline: {headline}')
        parent = h.find_parent(['table', 'div', 'td'])
        if parent:
            for a in parent.find_all('a', href=True):
                txt = a.get_text(strip=True)
                if txt:
                    print(f'  LINK: {txt[:50]} -> {a["href"][:80]}')
        # Check next siblings for read more
        for sib in h.find_all_next():
            if sib.name in ['h1','h2','h3']:
                break
            if sib.name == 'a' and sib.has_attr('href'):
                txt = sib.get_text(strip=True)
                if 'read' in txt.lower() or 'more' in txt.lower():
                    print(f'  NEXT READ MORE: {txt} -> {sib["href"][:80]}')
                    break
        break
