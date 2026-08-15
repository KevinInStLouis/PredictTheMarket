import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig

proc = ArticleProcessor(config=ProcessingConfig())
raw_text = Path('demo_part_33.txt').read_text(encoding='utf-8')
article = {
    'title': 'Ryder earnings',
    'source': 'Unknown',
    'date': None,
    'content': proc._clean_article_content(raw_text),
}

print(f"Content length after cleaning: {len(article['content'])} chars")

facts = proc.extract_facts(article)
print(f"Extracted {len(facts)} facts:")
for i, f in enumerate(facts, 1):
    print(f"  {i}. {f}")

if facts:
    for i, f in enumerate(facts[:3], 1):
        q = proc.generate_question_dual_llm(f, context='Ryder earnings')
        print(f"\n  Q{i}: {q}")
