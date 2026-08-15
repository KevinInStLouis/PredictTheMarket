import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig
import json, re

raw = Path('demo_raw_with_separators.txt').read_text(encoding='utf-8')
proc = ArticleProcessor(config=ProcessingConfig())
articles = proc._fast_segment_by_separators(raw)
art = articles[0]

# Direct fact extraction call
content = art['content']
if len(content) > 6000:
    content = content[:6000] + "..."

system_prompt = (
    "You are a financial fact extractor. Read the article and list ONLY the specific "
    "factual claims that could help determine whether a stock is bullish, bearish, or neutral. "
    "Ignore narrative fluff, author opinions, and background context. "
    "Focus on: hard numbers, revenue/growth data, market trends, product launches, "
    "regulatory changes, and consumer behavior shifts. "
    "Return a JSON array of strings. Each string is one fact. "
    "If no stock-relevant facts exist, return []."
)

user_prompt = f"Article: {art['title']}\n\n{content}\n\nExtract stock-relevant facts as JSON array."

_post = proc._get_llm_client()
response = _post(
    messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ],
    max_tokens=512,
    temperature=0.1
)

print('=== RAW RESPONSE ===')
print(response)
print('=== END RESPONSE ===')

json_match = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', response, re.DOTALL)
if json_match:
    json_str = json_match.group(1)
else:
    json_str = response.strip()

print('\n=== EXTRACTED JSON STRING ===')
print(json_str)
print('=== END JSON STRING ===')

try:
    facts = json.loads(json_str)
    print(f'\nParsed {len(facts)} facts:')
    for f in facts:
        print(f'  - {f}')
except Exception as e:
    print(f'\nParse error: {e}')
