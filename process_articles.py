"""
Process Articles for Stock Market Analysis

Standalone script to process articles.txt using LLM-powered analysis.

Usage:
    python process_articles.py
    python process_articles.py --file path/to/articles.txt --output path/to/output

Output Files:
    - processed_articles.jsonl: Full structured data for each article
    - stock_mentions.csv: Stock tickers mentioned with sentiment
    - theme_analysis.csv: Theme breakdown with sentiment distribution
    - insights_summary.md: Human-readable summary
"""
from __future__ import annotations

import sys
import argparse
from pathlib import Path

# Ensure modules are importable
sys.path.insert(0, str(Path(__file__).parent))

from modules.article_processor import ArticleProcessor, ProcessingConfig
from core.logger import get_logger

try:
    from dashboard import StatusWindow, file_summary
    _DASHBOARD_OK = True
except Exception:
    _DASHBOARD_OK = False

logger = get_logger("process_articles")


def main():
    parser = argparse.ArgumentParser(
        description="Process articles.txt for stock market analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python process_articles.py
  python process_articles.py --file articles/articles.txt --output articles/
  python process_articles.py --verbose
        """
    )
    
    parser.add_argument(
        "--file", "-f",
        type=Path,
        default=Path("articles/articles.txt"),
        help="Path to articles.txt (default: articles/articles.txt)"
    )
    
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=Path("articles"),
        help="Output directory (default: articles/)"
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output"
    )
    
    parser.add_argument(
        "--skip-question-gen",
        action="store_true",
        help="Skip dual-LLM question generation and databaser file prep"
    )
    
    parser.add_argument(
        "--question-mode",
        choices=["off", "single_llm", "dual_llm", "post_process"],
        default="single_llm",
        help="Question generation strategy (default: single_llm)"
    )
    
    parser.add_argument(
        "--max-articles",
        type=int,
        default=0,
        help="Limit number of articles to analyze (0 = unlimited)"
    )
    
    parser.add_argument(
        "--max-chunk-size",
        type=int,
        default=10000,
        help="Max chars per chunk sent to LLM for segmentation"
    )
    
    parser.add_argument(
        "--max-chunks",
        type=int,
        default=0,
        help="Limit chunks to segment (0 = unlimited)"
    )
    
    parser.add_argument(
        "--simple",
        action="store_true",
        help="Simple analysis mode: shorter prompts, fewer tokens, faster"
    )
    
    parser.add_argument(
        "--analysis-tokens",
        type=int,
        default=512,
        help="Max tokens for analysis LLM calls (default: 512)"
    )
    
    parser.add_argument(
        "--segment-tokens",
        type=int,
        default=1024,
        help="Max tokens for segmentation LLM calls (default: 1024)"
    )
    
    parser.add_argument(
        "--test",
        action="store_true",
        help="Test mode: process only first 3 articles with extra debug"
    )
    
    args = parser.parse_args()

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------
    dash = None
    if _DASHBOARD_OK:
        try:
            dash = StatusWindow("Article Processor")
            dash.set_field("Source", file_summary(args.file))
            dash.set_field("Destination", file_summary(args.output))
            dash.set_status("Mode", "test" if args.test else "full")
            dash.set_status("Question gen", "off" if args.skip_question_gen else args.question_mode)
            dash.log("Article Processor started.")
        except Exception as e:
            logger.warning(f"Dashboard failed: {e}")

    print("=" * 60)
    print("Article Processor for Stock Market Analysis")
    print("=" * 60)
    print()

    # Validate input file
    if not args.file.exists():
        print(f"ERROR: Input file not found: {args.file}")
        print("Make sure articles.txt exists in the articles/ directory")
        if dash:
            dash.log(f"ERROR: Input file not found: {args.file}")
            dash.wait_for_close()
        sys.exit(1)

    print(f"Input file: {args.file}")
    print(f"Output directory: {args.output}")
    if dash:
        dash.log(f"Input: {args.file}")
        dash.log(f"Output: {args.output}")
    print()
    
    if dash:
        dash.log("Building config...")

    # Build config from CLI args
    cfg = ProcessingConfig(
        max_chunk_size=args.max_chunk_size,
        max_chunks_to_segment=1 if args.test else args.max_chunks,
        max_articles_to_analyze=3 if args.test else args.max_articles,
        segmentation_max_tokens=args.segment_tokens,
        analysis_max_tokens=args.analysis_tokens,
        simple_analysis=args.simple or True,
        question_gen_mode=args.question_mode,
        skip_question_gen=args.skip_question_gen,
        enable_size_debugging=True,
        log_every_llm_call=True,
        save_failed_raw_chunks=True,
        save_stages=True,
    )
    
    print("Config:")
    for k, v in vars(cfg).items():
        print(f"  {k}: {v}")
    print()
    
    # Initialize processor
    print("Initializing processor...")
    if dash:
        dash.log("Initializing processor...")
    processor = ArticleProcessor(config=cfg)
    
    # Process articles
    print("Starting article processing...")
    print("(This may take several minutes depending on file size)")
    if dash:
        dash.log("Starting article processing...")
    print()
    
    try:
        articles = processor.process_file(args.file)

        if not articles:
            print("WARNING: No articles were successfully processed")
            if dash:
                dash.log("WARNING: No articles were successfully processed")
                dash.wait_for_close()
            sys.exit(1)
        
        print(f"\nSuccessfully analyzed {len(articles)} articles")
        if dash:
            dash.log(f"Successfully analyzed {len(articles)} articles")
        print()
        
        # Question generation stage (fact-based)
        if not args.skip_question_gen and hasattr(processor, 'raw_articles') and processor.raw_articles:
            if dash:
                dash.log("Entering question generation stage...")
            mode_label = cfg.question_gen_mode
            print(f"Extracting facts and generating questions ({mode_label})...")
            generated = 0
            limit = cfg.max_articles_to_analyze or len(processor.raw_articles)
            for raw_article in processor.raw_articles[:limit]:
                title = raw_article.get('title', 'Unknown')[:50]
                facts = processor.extract_facts(raw_article)
                if not facts:
                    print(f"  [FAIL] No facts extracted for: {title}")
                    continue
                print(f"  [FACTS] {len(facts)} from: {title}")
                for fact in facts:
                    question = processor.generate_question_dual_llm(fact, context=title)
                    if question:
                        processor.save_databaser_ready(raw_article, question, fact, args.output)
                        generated += 1
                        print(f"    [OK] {question[:70]}{'...' if len(question) > 70 else ''}")
                    else:
                        print(f"    [FAIL] Question failed for fact: {fact[:50]}")
            print(f"\nGenerated {generated} question(s). Databaser-ready files saved to {args.output}")
            if dash:
                dash.log(f"Generated {generated} question(s).")
            print()
        
        # Save results
        print("Saving results...")
        if dash:
            dash.log("Saving results...")
        output_files = processor.save_results(args.output)
        
        if dash:
            for name, path in output_files.items():
                dash.log(f"Output: {path}")

        print()
        print("=" * 60)
        print("Processing Complete!")
        print("=" * 60)
        print()
        print("Debug stats:")
        for k, v in processor._debug_stats.items():
            print(f"  {k}: {v}")
        print()
        print("Output files:")
        for name, path in output_files.items():
            print(f"  • {path}")
        print()
        print("Summary:")
        
        high_relevance = sum(1 for a in articles if a.relevance_score >= 8)
        all_tickers = set()
        for a in articles:
            for c in a.companies_mentioned:
                if c.get('ticker') and c['ticker'] != 'N/A':
                    all_tickers.add(c['ticker'])
        
        all_themes = set()
        for a in articles:
            all_themes.update(a.themes)
        
        print(f"  - Articles processed: {len(articles)}")
        print(f"  - High relevance articles (8+): {high_relevance}")
        print(f"  - Unique stock tickers mentioned: {len(all_tickers)}")
        print(f"  - Themes identified: {len(all_themes)}")
        print()
        
        if all_themes:
            print("Top themes:")
            from collections import Counter
            theme_counts = Counter()
            for a in articles:
                theme_counts.update(a.themes)
            for theme, count in theme_counts.most_common(5):
                print(f"    - {theme}: {count} articles")
        print()
        
    except KeyboardInterrupt:
        print("\n\nProcessing interrupted by user")
        if dash:
            dash.log("Processing interrupted by user.")
            dash.wait_for_close()
        sys.exit(1)
    except Exception as e:
        print(f"\nERROR: {e}")
        logger.exception("Processing failed")
        if dash:
            dash.log(f"ERROR: {e}")
            dash.wait_for_close()
        sys.exit(1)

    if dash and not dash.is_closed():
        dash.log("\nClose this window when done reviewing.")
        dash.wait_for_close()


if __name__ == "__main__":
    main()
