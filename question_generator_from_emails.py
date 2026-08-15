"""
Generate stock analysis questions from downloaded emails.

Analyzes email content to identify trending financial topics,
then generates relevant questions for the stock scoring engine.

Usage:
    python question_generator_from_emails.py
    python question_generator_from_emails.py --preview
    python question_generator_from_emails.py --save
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from datetime import datetime
from collections import Counter
from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional

# Paths
EMAILS_DIR = Path("downloaded_emails")
QUESTIONS_FILE = Path("questions.py")
RESULTS_DIR = Path("results")

# Topic detection patterns
TOPIC_PATTERNS = {
    "tariffs": {
        "keywords": ["tariff", "tariffs", "trade war", "import duty", "customs duty"],
        "question": "How does this stock perform if new tariffs are imposed on imports?",
        "category": "trade"
    },
    "interest_rates": {
        "keywords": ["interest rate", "fed rate", "federal reserve", "rate hike", "rate cut", "borrowing cost"],
        "question": "How sensitive is this stock to rising interest rates?",
        "category": "rates"
    },
    "inflation": {
        "keywords": ["inflation", "cpi", "consumer price", "purchasing power", "price increase"],
        "question": "How well does this stock hedge against inflation?",
        "category": "inflation"
    },
    "recession": {
        "keywords": ["recession", "economic downturn", "gdp decline", "contraction", "slowdown"],
        "question": "How defensive is this stock during an economic recession?",
        "category": "growth"
    },
    "ai_tech": {
        "keywords": ["artificial intelligence", "ai", "machine learning", "automation", "generative ai"],
        "question": "How much does this stock benefit from AI adoption?",
        "category": "technology"
    },
    "supply_chain": {
        "keywords": ["supply chain", "logistics", "shipping", "shortage", "inventory", "procurement"],
        "question": "How exposed is this stock to supply chain disruptions?",
        "category": "operations"
    },
    "cybersecurity": {
        "keywords": ["cybersecurity", "data breach", "ransomware", "hacking", "security"],
        "question": "How does this stock perform when cybersecurity threats increase?",
        "category": "security"
    },
    "layoffs": {
        "keywords": ["layoff", "job cut", "workforce reduction", "hiring freeze", "restructuring"],
        "question": "How does this stock perform when companies announce layoffs?",
        "category": "labor"
    },
    "cloud_computing": {
        "keywords": ["cloud", "aws", "azure", "saas", "software as a service"],
        "question": "How much does this stock benefit from cloud computing growth?",
        "category": "technology"
    },
    "retail_sales": {
        "keywords": ["retail sales", "consumer spending", "holiday sales", "black friday", "shopping"],
        "question": "How correlated is this stock with strong retail sales?",
        "category": "consumer"
    },
    "energy_prices": {
        "keywords": ["oil price", "gas price", "energy cost", "crude oil", "fuel"],
        "question": "How sensitive is this stock to rising energy prices?",
        "category": "commodities"
    },
    "regulation": {
        "keywords": ["regulation", "compliance", "sec", "fda", "antitrust", "fine"],
        "question": "How exposed is this stock to increased regulation?",
        "category": "policy"
    },
    "mergers_acquisitions": {
        "keywords": ["merger", "acquisition", "buyout", "takeover", "deal"],
        "question": "How does this stock perform during M&A activity in its sector?",
        "category": "corporate"
    },
    "earnings_beat": {
        "keywords": ["earnings beat", "profit beat", "revenue beat", "exceeds expectations"],
        "question": "Does this stock tend to outperform on strong earnings?",
        "category": "earnings"
    },
}


@dataclass
class EmailTopic:
    """Topic found in an email."""
    topic_id: str
    topic_name: str
    email_id: str
    sender: str
    subject: str
    confidence: int  # Number of keyword matches


@dataclass  
class GeneratedQuestion:
    """A generated question."""
    id: str
    text: str
    category: str
    source_topic: str
    frequency: int  # How many emails mentioned this


def parse_email(filepath: Path) -> Dict[str, str]:
    """Parse email file to extract headers and body."""
    content = filepath.read_text(encoding='utf-8', errors='ignore')
    
    result = {
        'email_id': filepath.stem,
        'from': '',
        'subject': '',
        'date': '',
        'body': content,
        'sender_domain': ''
    }
    
    lines = content.split('\n')
    body_start = 0
    
    for i, line in enumerate(lines):
        if line.startswith('From:'):
            result['from'] = line[5:].strip()
        elif line.startswith('Subject:'):
            result['subject'] = line[8:].strip()
        elif line.startswith('Date:'):
            result['date'] = line[5:].strip()
        elif line.startswith('=' * 30):
            body_start = i + 1
            break
    
    if body_start > 0:
        result['body'] = '\n'.join(lines[body_start:])
    
    return result


def extract_topics_from_email(email_data: Dict[str, str]) -> List[EmailTopic]:
    """Extract topics from a single email."""
    # Combine subject and body
    full_text = f"{email_data['subject']} {email_data['body']}".lower()
    
    topics_found = []
    
    for topic_id, topic_info in TOPIC_PATTERNS.items():
        matches = 0
        for keyword in topic_info['keywords']:
            if keyword.lower() in full_text:
                matches += full_text.count(keyword.lower())
        
        if matches > 0:
            topics_found.append(EmailTopic(
                topic_id=topic_id,
                topic_name=topic_id.replace('_', ' ').title(),
                email_id=email_data['email_id'],
                sender=email_data['from'],
                subject=email_data['subject'],
                confidence=matches
            ))
    
    return topics_found


def generate_questions(topic_counter: Counter) -> List[GeneratedQuestion]:
    """Generate questions based on topic frequency."""
    questions = []
    
    for topic_id, count in topic_counter.most_common():
        if topic_id not in TOPIC_PATTERNS:
            continue
        
        topic_info = TOPIC_PATTERNS[topic_id]
        
        # Only generate if topic appears in at least 3 emails
        if count < 3:
            continue
        
        question = GeneratedQuestion(
            id=f"auto_{topic_id}",
            text=topic_info['question'],
            category=topic_info['category'],
            source_topic=topic_id,
            frequency=count
        )
        questions.append(question)
    
    return questions


def analyze_emails(max_emails: Optional[int] = None) -> Tuple[List[EmailTopic], Counter]:
    """Analyze all emails and extract topics."""
    if not EMAILS_DIR.exists():
        print(f"ERROR: Email directory not found: {EMAILS_DIR}")
        return [], Counter()
    
    email_files = sorted(EMAILS_DIR.glob("*.txt"))
    
    if max_emails:
        email_files = email_files[:max_emails]
    
    print(f"Analyzing {len(email_files)} emails...")
    print("-" * 60)
    
    all_topics = []
    
    for i, filepath in enumerate(email_files, 1):
        try:
            email_data = parse_email(filepath)
            topics = extract_topics_from_email(email_data)
            all_topics.extend(topics)
            
            if topics:
                topic_names = ', '.join(t.topic_id for t in topics[:3])
                print(f"[{i:4d}] {filepath.stem[:40]:40s} | {topic_names}")
            else:
                print(f"[{i:4d}] {filepath.stem[:40]:40s} | (no topics)")
                
        except Exception as e:
            print(f"[{i:4d}] {filepath.stem[:40]:40s} | ERROR: {e}")
    
    # Count topic frequencies
    topic_counter = Counter(t.topic_id for t in all_topics)
    
    return all_topics, topic_counter


def generate_questions_py_content(questions: List[GeneratedQuestion]) -> str:
    """Generate the content for questions.py file."""
    
    lines = [
        '"""',
        'Macro questions for stock scoring.',
        '',
        'Generated from email analysis on ' + datetime.now().strftime('%Y-%m-%d'),
        '',
        'Edit this file to add/modify questions. Each question needs:',
        '- id: unique identifier (used in filenames/DB)',
        '- text: the actual question text',
        '- category: optional grouping (rates, inflation, growth, etc.)',
        '"""',
        'from __future__ import annotations',
        'from models import Question',
        '',
        '',
        '# Auto-generated questions from email analysis',
        'AUTO_QUESTIONS: list[Question] = [',
    ]
    
    for q in questions:
        lines.append(f'    Question(')
        lines.append(f'        id="{q.id}",')
        lines.append(f'        text="{q.text}",')
        lines.append(f'        category="{q.category}",')
        lines.append(f'    ),')
    
    lines.extend([
        ']',
        '',
        '',
        '# Original manual questions',
        'BASE_QUESTIONS: list[Question] = [',
        '    Question(',
        '        id="rates_up",',
        '        text="How does this stock perform when interest rates rise significantly?",',
        '        category="rates",',
        '    ),',
        '    Question(',
        '        id="rates_down",',
        '        text="How does this stock perform when interest rates fall significantly?",',
        '        category="rates",',
        '    ),',
        '    Question(',
        '        id="inflation_up",',
        '        text="How does this stock perform during high inflation periods?",',
        '        category="inflation",',
        '    ),',
        '    Question(',
        '        id="recession",',
        '        text="How does this stock perform during economic recessions?",',
        '        category="growth",',
        '    ),',
        '    Question(',
        '        id="strong_growth",',
        '        text="How does this stock perform during strong economic expansions?",',
        '        category="growth",',
        '    ),',
        '    Question(',
        '        id="dollar_strong",',
        '        text="How does this stock perform when the US dollar strengthens significantly?",',
        '        category="fx",',
        '    ),',
        '    Question(',
        '        id="oil_shock",',
        '        text="How does this stock perform during oil price shocks?",',
        '        category="commodities",',
        '    ),',
        '    Question(',
        '        id="credit_crunch",',
        '        text="How does this stock perform during credit crunches or liquidity crises?",',
        '        category="financial_stress",',
        '    ),',
        ']',
        '',
        '',
        '# Combined questions (auto + base)',
        'QUESTIONS: list[Question] = BASE_QUESTIONS + AUTO_QUESTIONS',
        '',
        '',
        'def get_question_by_idx(idx: int) -> Question:',
        '    """Get question by index."""',
        '    if idx < 0 or idx >= len(QUESTIONS):',
        '        raise IndexError(f"Question index {idx} out of range (0-{len(QUESTIONS)-1})")',
        '    return QUESTIONS[idx]',
        '',
        '',
        'def get_question_by_id(qid: str) -> Question:',
        '    """Get question by ID."""',
        '    for q in QUESTIONS:',
        '        if q.id == qid:',
        '            return q',
        '    raise KeyError(f"Question ID \'{qid}\' not found")',
    ])
    
    return '\n'.join(lines)


def preview_questions(questions: List[GeneratedQuestion]):
    """Print preview of generated questions."""
    print("\n" + "=" * 70)
    print("  GENERATED QUESTIONS PREVIEW")
    print("=" * 70)
    
    if not questions:
        print("\n  No questions generated (topics not frequent enough)")
        return
    
    for i, q in enumerate(questions, 1):
        print(f"\n  [{i}] ID: {q.id}")
        print(f"      Text: {q.text}")
        print(f"      Category: {q.category}")
        print(f"      Based on: {q.frequency} emails mentioning '{q.source_topic}'")
    
    print("\n" + "=" * 70)


def save_analysis_report(all_topics: List[EmailTopic], topic_counter: Counter, 
                        questions: List[GeneratedQuestion]):
    """Save detailed analysis report."""
    RESULTS_DIR.mkdir(exist_ok=True)
    
    report = {
        'generated_at': datetime.now().isoformat(),
        'total_emails_analyzed': len(set(t.email_id for t in all_topics)),
        'topics_found': len(topic_counter),
        'topic_frequency': dict(topic_counter.most_common()),
        'generated_questions': [
            {
                'id': q.id,
                'text': q.text,
                'category': q.category,
                'frequency': q.frequency
            }
            for q in questions
        ]
    }
    
    report_path = RESULTS_DIR / "question_generation_report.json"
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2)
    
    print(f"\n  Report saved: {report_path}")


def main():
    ap = argparse.ArgumentParser(description="Generate stock questions from emails")
    ap.add_argument('--preview', action='store_true', help='Preview without saving')
    ap.add_argument('--save', action='store_true', help='Save to questions.py')
    ap.add_argument('--max-emails', type=int, help='Limit emails to analyze')
    args = ap.parse_args()
    
    print("=" * 70)
    print("  QUESTION GENERATOR FROM EMAILS")
    print("=" * 70)
    print()
    
    # Analyze emails
    all_topics, topic_counter = analyze_emails(max_emails=args.max_emails)
    
    if not topic_counter:
        print("\n  No topics found in emails.")
        return
    
    # Show topic summary
    print("\n" + "-" * 70)
    print("TOPIC FREQUENCY:")
    print("-" * 70)
    for topic, count in topic_counter.most_common(15):
        print(f"  {topic:25s}: {count:3d} mentions")
    
    # Generate questions
    questions = generate_questions(topic_counter)
    
    # Preview
    preview_questions(questions)
    
    # Save report
    save_analysis_report(all_topics, topic_counter, questions)
    
    # Save to questions.py if requested
    if args.save and questions:
        backup_path = QUESTIONS_FILE.with_suffix('.py.backup')
        if QUESTIONS_FILE.exists():
            QUESTIONS_FILE.rename(backup_path)
            print(f"  Backup created: {backup_path}")
        
        content = generate_questions_py_content(questions)
        QUESTIONS_FILE.write_text(content, encoding='utf-8')
        print(f"  ✓ Saved to: {QUESTIONS_FILE}")
        print(f"  Total questions now: {8 + len(questions)} (8 base + {len(questions)} auto)")
    
    elif not args.save:
        print("\n  Run with --save to update questions.py")


if __name__ == "__main__":
    main()
