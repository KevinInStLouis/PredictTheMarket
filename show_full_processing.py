import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig

raw = Path('demo_raw_full.txt').read_text(encoding='utf-8')
proc = ArticleProcessor(config=ProcessingConfig())
articles = proc._fast_segment_by_separators(raw)

with open('demo_processed_full.txt', 'w', encoding='utf-8') as out:
    if not articles:
        out.write('NO ARTICLES EXTRACTED\n')
    else:
        for i, a in enumerate(articles, 1):
            out.write(f'=== EXTRACTED ARTICLE {i} ===\n')
            out.write(f'TITLE: {a["title"]}\n')
            out.write(f'SOURCE: {a["source"]}\n')
            out.write(f'CONTENT LENGTH: {len(a["content"])} chars\n')
            out.write(f'CONTENT:\n{a["content"]}\n')
            out.write('\n' + '='*60 + '\n\n')

print('Wrote demo_processed_full.txt')
