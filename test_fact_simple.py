import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig

raw = Path('demo_raw_with_separators.txt').read_text(encoding='utf-8')
proc = ArticleProcessor(config=ProcessingConfig())
articles = proc._fast_segment_by_separators(raw)
art = articles[0]

content = art['content']
if len(content) > 3000:
    content = content[:3000] + "..."

system = (
    "List factual claims from this article that mention numbers, percentages, "
    "company names, product names, or sales trends. "
    "Ignore opinions and background stories. "
    "Format each fact as a bullet point starting with '- '. "
    "If no facts match, write 'NO FACTS'."
)

user = f"Article: {art['title']}\n\n{content}\n\nFacts:"

_post = proc._get_llm_client()
response = _post(
    messages=[
        {"role": "system", "content": system},
        {"role": "user", "content": user}
    ],
    max_tokens=512,
    temperature=0.1
)

print('=== RAW RESPONSE ===')
print(response)
print('=== END ===')

facts = []
for line in response.splitlines():
    line = line.strip()
    if line.startswith('- ') or line.startswith('• '):
        facts.append(line[2:].strip())
    elif line.startswith('* '):
        facts.append(line[2:].strip())

print(f'\nExtracted {len(facts)} facts:')
for f in facts:
    print(f'  - {f}')
