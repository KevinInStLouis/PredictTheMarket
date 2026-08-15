import sys
from pathlib import Path
sys.path.insert(0, str(Path('.').absolute()))
from modules.article_processor import ArticleProcessor, ProcessingConfig

proc = ArticleProcessor(config=ProcessingConfig())

text = Path('articles/articles.txt').read_text(encoding='utf-8')

# Find the WIRED section
start = text.find('URL: https://www.wired.com/ai-issue/')
end = text.find('============================================================\nTITLE: Oct. 28 - The perpetual presence', start)
segment = text[start:end]

print('=== RAW TEXT FROM FILE ===')
print(segment[:3000])
print('\n=== END RAW ===\n')

articles = proc._fast_segment_by_separators(segment)
if not articles:
    print('No articles extracted')
else:
    for i, a in enumerate(articles, 1):
        print(f'--- Extracted Article {i} ---')
        print(f'Title: {a["title"]}')
        print(f'Source: {a["source"]}')
        print(f'Content length: {len(a["content"])} chars')
        print(f'Content preview (first 800 chars):')
        print(a['content'][:800])
        print()
