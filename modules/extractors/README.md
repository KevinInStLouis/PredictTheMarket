# Extractors Module

Extract clean article text from HTML using multiple strategies.

## Components

### ExtractorChain

Tries multiple extractors in order until one succeeds.

```python
from modules.extractors import ExtractorChain

chain = ExtractorChain(min_text_length=500)
result = chain.extract(html, url="https://example.com/article")

if result:
    print(result.text)                    # Clean article text
    print(result.title)                   # Article title
    print(chain.last_extractor_used)      # Which extractor worked
```

## Available Extractors

| Extractor | Priority | Best For | Install |
|-----------|----------|----------|---------|
| `TrafilaturaExtractor` | 10 (first) | News articles | `pip install trafilatura` |
| `NewspaperExtractor` | 20 | Alternative news | `pip install newspaper3k` |
| `ReadabilityExtractor` | 30 | General web pages | `pip install readability-lxml` |
| `FallbackExtractor` | 100 (last) | Simple HTML stripping | Always available |

Priority order: Lower number = tried first.

## Extractor Results

```python
ExtractorResult(
    text="Article content...",           # Extracted text
    title="Article Title",               # Optional title
    author="John Doe",                   # Optional author
    publish_date="2024-01-15",           # Optional date
    extractor_name="trafilatura",        # Which extractor succeeded
    confidence=0.95,                     # Quality score (0-1)
)
```

## Adding Custom Extractors

Create a new file:

```python
# modules/extractors/my_extractor.py
from .base import BaseExtractor, ExtractorResult

class MyExtractor(BaseExtractor):
    NAME = "my_extractor"
    PRIORITY = 15  # Between trafilatura (10) and newspaper (20)
    
    def can_extract(self, html: str, url: str) -> bool:
        # Check if this extractor should attempt
        return "specific-site.com" in url
    
    def extract(self, html: str, url: str) -> Optional[ExtractorResult]:
        # Perform extraction
        text = do_my_extraction(html)
        
        if len(text) > 500:
            return ExtractorResult(
                text=text,
                title="Title",
                extractor_name=self.NAME,
                confidence=0.8,
            )
        return None
```

The `ExtractorChain` will automatically discover and use it.

## Installation

Minimum installation:
```bash
pip install trafilatura
```

Full installation:
```bash
pip install trafilatura newspaper3k readability-lxml
```
