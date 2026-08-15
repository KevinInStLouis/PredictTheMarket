with open('modules/article_processor.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find extract_facts and replace the prompt + parsing logic
start = content.find('    def extract_facts(self, article: Dict[str, str], max_retries: int = 1) -> List[str]:')
# Find the end of the method (next method at same indentation level or less)
lines = content.splitlines()
start_line = None
for i, line in enumerate(lines):
    if '    def extract_facts(self, article: Dict[str, str], max_retries: int = 1) -> List[str]:' in line:
        start_line = i
        break

if start_line is None:
    print('extract_facts not found')
    exit(1)

# Find end of method
end_line = None
for i in range(start_line + 1, len(lines)):
    if lines[i].startswith('    def ') and not lines[i].startswith('     '):
        end_line = i
        break

if end_line is None:
    end_line = len(lines)

old_method = '\n'.join(lines[start_line:end_line])

new_method = '''    def extract_facts(self, article: Dict[str, str], max_retries: int = 1) -> List[str]:
        """
        Extract specific factual claims from an article that could affect stock ratings.
        Returns a list of fact strings. Ignores narrative fluff, opinions, and filler.
        """
        title = article.get('title', 'Unknown')[:60]
        content = article.get('content', '')
        
        if len(content) > 4000:
            content = content[:4000] + "..."
        
        system_prompt = (
            "List factual claims from this article that mention numbers, percentages, "
            "company names, product names, or sales trends. "
            "Ignore opinions and background stories. "
            "Format each fact as a bullet point starting with '- '. "
            "If no facts match, write 'NO FACTS'."
        )
        
        user_prompt = f"Article: {title}\\n\\n{content}\\n\\nFacts:"
        
        for attempt in range(max_retries + 1):
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    max_tokens=512,
                    temperature=0.1
                )
                
                facts = []
                for line in response.splitlines():
                    line = line.strip()
                    if line.startswith('- ') or line.startswith('• '):
                        fact = line[2:].strip()
                        if fact and fact.lower() != 'no facts':
                            facts.append(fact)
                    elif line.startswith('* '):
                        fact = line[2:].strip()
                        if fact and fact.lower() != 'no facts':
                            facts.append(fact)
                
                # Simple quality filter: keep facts that mention numbers, companies, or products
                strong_facts = []
                for f in facts:
                    has_number = bool(re.search(r'\\d', f))
                    has_company = bool(re.search(r'\\b(Amazon|Home Depot|Target|Walmart|Microsoft|Apple|Google|Meta|Tesla|Nike|Costco|Lowe\\'s|McDonald\\'s|Starbucks|JP Morgan|Goldman Sachs|Bank of America|Coca-Cola|Pepsi|Intel|AMD|Nvidia|Qualcomm|Boeing|Disney|Netflix|Spotify|Uber|Lyft|Airbnb|Salesforce|Oracle|IBM|HP|Dell|Cisco|Verizon|AT&T|T-Mobile|Comcast|General Electric|3M|Johnson & Johnson|Pfizer|Merck|Abbott|Medtronic|UnitedHealth|CVS|Walgreens|Ford|GM|Stellantis|Toyota|Honda|BMW|Mercedes|Volkswagen|Hyundai|Kia|Subaru|Mazda|Nissan|Volvo|Ferrari|Porsche|Bentley|Jaguar|Land Rover|Mini|Cadillac|Buick|GMC|Chevrolet|Chrysler|Dodge|Jeep|Ram|FIAT|Alfa Romeo|Maserati|Acura|Infiniti|Lexus|Genesis)\\b', f, re.IGNORECASE))
                    has_product = bool(re.search(r'\\b(iPhone|iPad|Mac|Windows|Xbox|PlayStation|Switch|Pixel|Galaxy|Surface|Azure|AWS|GCP|ChatGPT|Copilot|Instagram|WhatsApp|Facebook|YouTube|Android|iOS|Chrome|Gmail|Office 365|Teams|Slack|Zoom|Photoshop|Illustrator|Premiere|After Effects|Lightroom|InDesign|Acrobat|Creative Cloud|Figma|Sketch|Canva|Notion|Asana|Trello|Jira|Confluence|GitHub|GitLab|Bitbucket|Discord|Telegram|Signal|Snapchat|TikTok|Twitter|LinkedIn|Pinterest|Reddit|Tumblr|Twitch|Spotify|Apple Music|YouTube Music|Amazon Music|Netflix|Hulu|Disney\\+|HBO Max|Peacock|Paramount\\+|Apple TV\\+|Amazon Prime Video|YouTube TV|Sling TV|Pluto TV|Tubi|Vudu|AMC\\+|Shudder|Mubi|Criterion Channel)\\b', f, re.IGNORECASE))
                    if has_number or has_company or has_product:
                        strong_facts.append(f)
                
                logger.info(f"Extracted {len(strong_facts)} facts from '{title}'")
                return strong_facts
                    
            except Exception as e:
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"Fact extraction failed for '{title}': {e}")
                return []
        
        return []'''

content = content.replace(old_method, new_method)
with open('modules/article_processor.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Updated extract_facts')
