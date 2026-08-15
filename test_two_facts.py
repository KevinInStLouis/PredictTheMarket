import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig

raw = Path('demo_raw_with_separators.txt').read_text(encoding='utf-8')
proc = ArticleProcessor(config=ProcessingConfig())
articles = proc._fast_segment_by_separators(raw)
art = articles[0]

facts = proc.extract_facts(art)
print(f'Article: {art["title"]}')
print(f'Extracted {len(facts)} facts:\n')
for i, f in enumerate(facts, 1):
    print(f'  {i}. {f}')

print('\n' + '='*60)
for i, f in enumerate(facts[:3], 1):
    q = proc.generate_question_dual_llm(f, context=art['title'])
    print(f'\nFact {i}: {f}')
    print(f'Question: {q}')
    print()
