import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig

proc = ArticleProcessor(config=ProcessingConfig())

files = [
    ('UPS job cuts', 'demo_part_13.txt'),
    ('Google WSUS hack', 'demo_part_21.txt'),
    ('Amazon layoffs', 'demo_part_27.txt'),
    ('Ryder earnings', 'demo_part_33.txt'),
]

for name, filepath in files:
    print(f"\n{'='*70}")
    print(f"ARTICLE: {name}")
    print(f"{'='*70}")
    
    raw_text = Path(filepath).read_text(encoding='utf-8')
    # Create a fake article dict since these are already content blocks
    article = {
        'title': name,
        'source': 'Unknown',
        'date': None,
        'content': raw_text,
    }
    
    # Clean the content the same way the processor would
    article['content'] = proc._clean_article_content(raw_text)
    print(f"Content length after cleaning: {len(article['content'])} chars")
    
    facts = proc.extract_facts(article)
    print(f"Extracted {len(facts)} facts:")
    for i, f in enumerate(facts, 1):
        print(f"  {i}. {f}")
    
    if facts:
        for i, f in enumerate(facts[:3], 1):
            q = proc.generate_question_dual_llm(f, context=name)
            print(f"\n  Q{i}: {q}")
