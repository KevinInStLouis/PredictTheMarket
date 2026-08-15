"""
Generate macro questions from news articles using LLM.

Takes economic news/reports and generates relevant stock-scoring questions.
"""
from __future__ import annotations
import json
import re
from typing import List

import config
from article_loader import Article
from llm_client import _post  # We'll use the raw post function


SYSTEM_PROMPT_GENERATE = """You are a financial analyst creating stock-scoring questions from economic news.

Given an economic article, generate 3-8 specific questions that would help evaluate how different stocks might respond to the described economic conditions.

Each question should:
1. Be specific and actionable (not vague)
2. Focus on directional impact (How does X affect Y?)
3. Cover different aspects mentioned in the article
4. Be phrased to yield an Up/Down/Unclear verdict for individual stocks

Output format - return ONLY a JSON array:
[
  {
    "id": "brief_identifier",
    "text": "Full question text here?",
    "category": "relevant_category"
  }
]

Guidelines for IDs: Use lowercase with underscores (e.g., "fed_rate_hike", "oil_surge", "recession_risk")
Guidelines for Categories: Use broad themes ("monetary_policy", "fiscal_policy", "inflation", "commodities", "geopolitics", "recession", "currency", "regulation")
Guidelines for Text: Make questions specific to the article content. Reference specific numbers, events, or conditions mentioned."""


SYSTEM_PROMPT_GENERATE_WITH_TEMPLATE = """You are a financial analyst creating stock-scoring questions from economic news.

Given an economic article, generate {count} specific questions that would help evaluate how different stocks might respond to the described economic conditions.

Question templates you can adapt:
- "How does this stock perform when [event/condition from article]?"
- "What is the sensitivity of this stock to [factor mentioned]?"
- "How resilient is this stock against [risk discussed]?"
- "How exposed is this stock to [trend/policy] described?"

Each question should yield an Up/Down/Unclear verdict when applied to individual stocks.

Output format - return ONLY a JSON array:
[
  {
    "id": "brief_identifier",
    "text": "Full question text here?",
    "category": "relevant_category"
  }
]"""


def parse_questions_from_response(response_text: str) -> List[dict]:
    """Extract JSON questions from LLM response."""
    # Try to find JSON array in response
    text = response_text.strip()
    
    # Remove markdown code blocks if present
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()
    
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
        elif isinstance(data, dict) and "questions" in data:
            return data["questions"]
    except json.JSONDecodeError:
        pass
    
    # Fallback: try to extract JSON with regex
    json_match = re.search(r"\[.*?\]", text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(0))
        except json.JSONDecodeError:
            pass
    
    # Last resort: manual parsing of lines
    questions = []
    lines = text.split("\n")
    current = {}
    
    for line in lines:
        line = line.strip()
        if "id" in line.lower() and ':' in line:
            if current.get("text"):
                questions.append(current)
            current = {"id": line.split(":")[-1].strip().strip('"').strip(",")}
        elif "text" in line.lower() and ':' in line:
            current["text"] = line.split(":", 1)[-1].strip().strip('"').strip(",")
        elif "category" in line.lower() and ':' in line:
            current["category"] = line.split(":")[-1].strip().strip('"').strip(",")
    
    if current.get("text"):
        questions.append(current)
    
    return questions


def generate_questions_from_article(
    article: Article,
    num_questions: int = 5,
    model: str = None,
) -> List[dict]:
    """
    Generate questions from an article using LLM.
    
    Args:
        article: The Article to analyze
        num_questions: Target number of questions (LLM may return slightly different)
        model: LLM model to use
    
    Returns:
        List of question dicts with id, text, category
    """
    user_prompt = f"""Analyze this economic article and generate {num_questions} stock-scoring questions.

ARTICLE:
{article.to_prompt(max_chars=6000)}

Generate questions that capture the key economic implications for individual stocks."""

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT_GENERATE_WITH_TEMPLATE.format(count=num_questions)},
        {"role": "user", "content": user_prompt},
    ]
    
    try:
        response = _post(
            messages=messages,
            max_tokens=2048,
            temperature=0.3,  # Slightly creative but mostly consistent
        )
        
        questions = parse_questions_from_response(response)
        
        # Validate and clean up
        valid_questions = []
        for i, q in enumerate(questions):
            if not q.get("text"):
                continue
            
            # Ensure ID exists
            if not q.get("id"):
                q["id"] = f"q{i+1}"
            
            # Ensure category exists
            if not q.get("category"):
                q["category"] = "macro"
            
            # Clean up ID
            q["id"] = re.sub(r"[^a-z0-9_-]", "_", q["id"].lower())
            q["id"] = re.sub(r"_+", "_", q["id"]).strip("_")
            
            valid_questions.append(q)
        
        return valid_questions
        
    except Exception as e:
        print(f"Error generating questions: {e}")
        return []


def generate_questions_batch(
    articles: List[Article],
    num_questions_per_article: int = 5,
    deduplicate: bool = True,
) -> List[dict]:
    """
    Generate questions from multiple articles.
    
    Args:
        articles: List of Article objects
        num_questions_per_article: Questions to generate per article
        deduplicate: Remove similar questions
    
    Returns:
        Combined list of unique questions
    """
    all_questions = []
    seen_texts = set()
    
    for article in articles:
        print(f"Processing: {article.title[:50]}...")
        questions = generate_questions_from_article(article, num_questions_per_article)
        
        for q in questions:
            text_normalized = q["text"].lower().strip()
            
            if deduplicate:
                # Simple dedup: check if similar text exists
                is_dup = False
                for seen in seen_texts:
                    # If 80%+ similar, consider duplicate
                    if similarity(text_normalized, seen) > 0.8:
                        is_dup = True
                        break
                
                if is_dup:
                    continue
                
                seen_texts.add(text_normalized)
            
            all_questions.append(q)
    
    return all_questions


def similarity(a: str, b: str) -> float:
    """Simple similarity metric (0-1)."""
    # Jaccard similarity on words
    words_a = set(a.split())
    words_b = set(b.split())
    
    if not words_a or not words_b:
        return 0.0
    
    intersection = words_a & words_b
    union = words_a | words_b
    
    return len(intersection) / len(union)


def generate_from_text(text: str, title: str = "Untitled", num_questions: int = 5) -> List[dict]:
    """Convenience function to generate from raw text."""
    article = Article(title=title, content=text, source="user_input")
    return generate_questions_from_article(article, num_questions)
