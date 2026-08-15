import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig

raw = Path('demo_raw_with_separators.txt').read_text(encoding='utf-8')
proc = ArticleProcessor(config=ProcessingConfig())
articles = proc._fast_segment_by_separators(raw)

if not articles:
    print('No articles extracted')
    sys.exit(1)

art = articles[0]
print(f'Title: {art["title"]}')
print(f'Content length: {len(art["content"])} chars')
print(f'Content preview:\n{art["content"][:500]}...\n')

print('Extracting facts...')
facts = proc.extract_facts(art)
print(f'Extracted {len(facts)} facts:')
for i, f in enumerate(facts, 1):
    print(f'  {i}. {f}')

if facts:
    print('\nGenerating question for fact 1...')
    q = proc.generate_question_dual_llm(facts[0], context=art['title'])
    print(f'Question: {q}')
