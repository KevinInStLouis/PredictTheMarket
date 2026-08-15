"""
News Analyzer — Seven-dimension impact analysis for (news, stock) pairs.

Fast rule-based heuristics by default, with optional LLM enrichment via
your Ollama/Kimi setup for the harder judgment calls (surprise, materiality, horizon).

This module feeds the Question Workshop by identifying which stocks are most
affected by current news and what kind of questions should be asked about them.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Sequence, Callable, Awaitable
from datetime import datetime

# ═══════════════════════════════════════════════════════════════════
#  ENUMS  –  all seven analytical dimensions
# ═══════════════════════════════════════════════════════════════════

class ShockType(Enum):
    PERMANENT_VALUATION = "permanent_valuation"      # e.g. FDA approval, new product line
    TEMPORARY_SENTIMENT = "temporary_sentiment"        # e.g. CEO tweet, short-seller report
    VOLATILITY_SHOCK    = "volatility_shock"           # e.g. earnings surprise, index re-balance
    MEAN_REVERSION      = "mean_reversion"            # e.g. flash crash, liquidity hiccup
    UNKNOWN             = "unknown"

class Channel(Enum):
    REVENUE_GROWTH      = "revenue_growth"
    COST_STRUCTURE      = "cost_structure"
    MARGIN_EXPANSION    = "margin_expansion"
    REGULATORY          = "regulatory"
    COMPETITIVE         = "competitive"
    CAPITAL_STRUCTURE   = "capital_structure"
    TALENT_IP           = "talent_ip"
    SUPPLY_CHAIN        = "supply_chain"
    MACRO_SENSITIVITY   = "macro_sensitivity"
    SENTIMENT_ONLY      = "sentiment_only"
    UNKNOWN             = "unknown"

class Exposure(Enum):
    DIRECT              = "direct"          # Named in headline, primary business line hit
    INDIRECT            = "indirect"        # Supplier, customer, or peer affected
    SENTIMENT_ONLY      = "sentiment_only"  # Same sector, no operational link
    NONE                = "none"

class Materiality(Enum):
    TRANSFORMATIVE      = "transformative"  # Multi-year cash-flow trajectory changes
    MATERIAL            = "material"        # 1–3 quarter earnings impact > 10%
    MODERATE            = "moderate"        # 5–10% earnings swing
    IMMATERIAL          = "immaterial"      # < 5%, or non-P&L
    UNKNOWN             = "unknown"

class SurpriseLevel(Enum):
    FULLY_KNOWN         = "fully_known"     # Consensus already priced, old news
    PARTIALLY_EXPECTED  = "partially_expected"  # Rumored, whisper numbers
    GENUINE_SURPRISE    = "genuine_surprise"    # Black-swan, no prior coverage
    UNKNOWN             = "unknown"

class ImpactDirection(Enum):
    POSITIVE            = "positive"
    NEGATIVE            = "negative"
    MIXED               = "mixed"
    AMBIGUOUS           = "ambiguous"
    NEUTRAL             = "neutral"

class Horizon(Enum):
    INTRADAY            = "intraday"        # < 1 trading session
    SHORT_TERM          = "short_term"      # 1–5 sessions
    MEDIUM_TERM         = "medium_term"    # 1–12 weeks
    LONG_TERM           = "long_term"      # 6+ months
    STRUCTURAL          = "structural"     # Multi-year regime change

# ═══════════════════════════════════════════════════════════════════
#  DATA CLASSES
# ═══════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class NewsItem:
    headline: str
    summary: str = ""
    source: str = ""
    timestamp: datetime | None = None
    tags: list[str] = field(default_factory=list)
    sentiment_score: float | None = None   # -1.0 … 1.0  (pre-computed if available)

@dataclass(frozen=True)
class Stock:
    ticker: str
    sector: str
    industry: str = ""
    market_cap_tier: str = "mid"   # micro / small / mid / large / mega
    beta: float = 1.0
    business_description: str = ""

@dataclass
class NewsAnalysis:
    ticker: str
    news_headline: str

    # The seven questions
    shock_type: ShockType
    channel: Channel
    exposure: Exposure
    materiality: Materiality
    surprise: SurpriseLevel
    direction: ImpactDirection
    horizon: Horizon

    # Numeric helpers for downstream ranking
    relevance_score: float = 0.0          # 0.0 – 1.0  (sector match)
    confidence: float = 0.5              # 0.0 – 1.0  (how sure we are of this read)
    expected_move_pct: float = 0.0        # estimated one-day move
    reasoning: str = ""

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "news_headline": self.news_headline,
            "shock_type": self.shock_type.value,
            "channel": self.channel.value,
            "exposure": self.exposure.value,
            "materiality": self.materiality.value,
            "surprise": self.surprise.value,
            "direction": self.direction.value,
            "horizon": self.horizon.value,
            "relevance_score": self.relevance_score,
            "confidence": self.confidence,
            "expected_move_pct": self.expected_move_pct,
            "reasoning": self.reasoning,
        }


# ═══════════════════════════════════════════════════════════════════
#  RULE-BASED HEURISTIC ENGINE
# ═══════════════════════════════════════════════════════════════════

# Keyword → classification maps
_SHOCK_KEYWORDS: dict[ShockType, list[str]] = {
    ShockType.PERMANENT_VALUATION: [
        "merger", "acquisition", "spin-off", "fda approval", "patent grant",
        "new contract", "breakthrough", "transformation", "restructuring",
        "divestiture", "strategic partnership", "licensing deal",
    ],
    ShockType.TEMPORARY_SENTIMENT: [
        "tweet", "social media", "analyst downgrade", "analyst upgrade",
        "short seller", "rumor", "speculation", "meme", "viral",
    ],
    ShockType.VOLATILITY_SHOCK: [
        "earnings miss", "earnings beat", "guidance cut", "guidance raise",
        "restatement", "ceo departure", "cfo departure", "investigation",
    ],
    ShockType.MEAN_REVERSION: [
        "flash crash", "circuit breaker", "liquidity", "fat finger",
        "arb", "arbitrage", "index rebalance", "etf flow",
    ],
}

_CHANNEL_KEYWORDS: dict[Channel, list[str]] = {
    Channel.REVENUE_GROWTH:     ["sales", "revenue", "demand", "order", "contract win", "backlog"],
    Channel.COST_STRUCTURE:     ["layoff", "cost cut", "efficiency", "automation", "restructuring"],
    Channel.MARGIN_EXPANSION:   ["pricing power", "margin", "profitability", "scale"],
    Channel.REGULATORY:         ["fda", "fcc", "sec", "antitrust", "tariff", "sanction", "law"],
    Channel.COMPETITIVE:        ["market share", "competitor", "pricing war", "disruption"],
    Channel.CAPITAL_STRUCTURE:  ["debt", "buyback", "dividend", "issuance", "refinancing", "default"],
    Channel.TALENT_IP:          ["patent", "executive", "ceo", "cto", "talent", "ip"],
    Channel.SUPPLY_CHAIN:       ["supplier", "chip shortage", "logistics", "shipping", "port"],
    Channel.MACRO_SENSITIVITY:  ["interest rate", "inflation", "fx", "commodity", "oil price"],
}

_HORIZON_KEYWORDS: dict[Horizon, list[str]] = {
    Horizon.INTRADAY:     ["halt", "trading suspension", "after hours", "pre-market"],
    Horizon.SHORT_TERM:   ["earnings", "guidance", "monthly sales", "same-store"],
    Horizon.MEDIUM_TERM:  ["quarterly", "product launch", "fda decision", "trial data"],
    Horizon.LONG_TERM:    ["annual", "strategic", "5-year", "2027", "2028", "2030"],
    Horizon.STRUCTURAL:   ["secular", "paradigm shift", "climate", "demographic", "ai revolution"],
}


def _score_by_keywords(text: str, keyword_map: dict[Enum, list[str]]) -> Enum | None:
    text_l = text.lower()
    best, best_score = None, 0
    for enum_val, kws in keyword_map.items():
        score = sum(1 for kw in kws if kw in text_l)
        if score > best_score:
            best, best_score = enum_val, score
    return best


def _classify_shock_type(news: NewsItem) -> ShockType:
    combined = f"{news.headline} {news.summary}"
    hit = _score_by_keywords(combined, _SHOCK_KEYWORDS)
    return hit or ShockType.UNKNOWN


def _classify_channel(news: NewsItem, stock: Stock) -> Channel:
    combined = f"{news.headline} {news.summary}"
    hit = _score_by_keywords(combined, _CHANNEL_KEYWORDS)
    if hit:
        return hit
    # Fallback: if stock is named directly but no channel found → sentiment_only
    if stock.ticker.lower() in combined.lower():
        return Channel.SENTIMENT_ONLY
    return Channel.UNKNOWN


def _classify_exposure(news: NewsItem, stock: Stock) -> Exposure:
    text = f"{news.headline} {news.summary}".lower()
    ticker = stock.ticker.lower()

    # Direct: ticker or company name appears
    if ticker in text or stock.business_description[:20].lower() in text:
        return Exposure.DIRECT

    # Indirect: industry or supply-chain language + sector match
    indirect_markers = ["supplier", "customer of", "partner", "peer", "rival", "competitor"]
    if any(m in text for m in indirect_markers) and stock.sector.lower() in text:
        return Exposure.INDIRECT

    # Sentiment-only: sector mentioned but no direct link
    if stock.sector.lower() in text:
        return Exposure.SENTIMENT_ONLY

    return Exposure.NONE


def _classify_materiality(news: NewsItem, stock: Stock) -> Materiality:
    text = f"{news.headline} {news.summary}".lower()

    # Transformative markers
    if any(w in text for w in ["merger", "acquisition", "bankruptcy", "breakthrough", "revolutionary"]):
        return Materiality.TRANSFORMATIVE

    # Material markers
    if any(w in text for w in ["earnings", "guidance", "fda", "contract", "settlement", "fine", "layoff"]):
        # Scale by market cap: micro-caps swing harder
        if stock.market_cap_tier in ("micro", "small"):
            return Materiality.MATERIAL
        return Materiality.MODERATE

    # Immaterial
    if any(w in text for w in ["donation", "sponsorship", "pr", "marketing", "esg report"]):
        return Materiality.IMMATERIAL

    return Materiality.UNKNOWN


def _classify_surprise(news: NewsItem) -> SurpriseLevel:
    text = f"{news.headline} {news.summary}".lower()

    if any(w in text for w in ["unexpectedly", "shock", "surprise", "bombshell", "black swan", "no one saw"]):
        return SurpriseLevel.GENUINE_SURPRISE

    if any(w in text for w in ["rumored", "whisper", "expected to", "analysts forecast", "consensus"]):
        return SurpriseLevel.PARTIALLY_EXPECTED

    if any(w in text for w in ["confirms", "reiterates", "as previously announced", "follows"]):
        return SurpriseLevel.FULLY_KNOWN

    return SurpriseLevel.UNKNOWN


def _classify_direction(news: NewsItem, stock: Stock) -> ImpactDirection:
    text = f"{news.headline} {news.summary}".lower()
    sentiment = news.sentiment_score

    # Use numeric sentiment if available
    if sentiment is not None:
        if abs(sentiment) < 0.15:
            return ImpactDirection.NEUTRAL
        if sentiment > 0.3:
            return ImpactDirection.POSITIVE
        if sentiment < -0.3:
            return ImpactDirection.NEGATIVE

    # Lexical direction
    pos = ["beat", "surge", "jump", "rally", "strong", "growth", "upgrade", "approve", "win", "gain"]
    neg = ["miss", "drop", "fall", "cut", "weak", "layoff", "downgrade", "investigation", "loss", "decline"]
    p_score = sum(1 for w in pos if w in text)
    n_score = sum(1 for w in neg if w in text)

    if p_score > 0 and n_score > 0:
        return ImpactDirection.MIXED
    if p_score > n_score:
        return ImpactDirection.POSITIVE
    if n_score > p_score:
        return ImpactDirection.NEGATIVE

    return ImpactDirection.AMBIGUOUS


def _classify_horizon(news: NewsItem) -> Horizon:
    combined = f"{news.headline} {news.summary}"
    hit = _score_by_keywords(combined, _HORIZON_KEYWORDS)
    return hit or Horizon.SHORT_TERM   # Default: most news is short-term tradable


def _compute_expected_move(materiality: Materiality, exposure: Exposure,
                           surprise: SurpriseLevel, stock: Stock) -> float:
    """Rough heuristic for expected one-day % move."""
    base = 0.008 * stock.beta  # 0.8% * beta

    # Materiality multiplier
    mult = {
        Materiality.TRANSFORMATIVE: 4.0,
        Materiality.MATERIAL: 2.5,
        Materiality.MODERATE: 1.5,
        Materiality.IMMATERIAL: 0.5,
        Materiality.UNKNOWN: 1.0,
    }[materiality]

    # Exposure multiplier
    exp_mult = {
        Exposure.DIRECT: 1.5,
        Exposure.INDIRECT: 0.8,
        Exposure.SENTIMENT_ONLY: 0.3,
        Exposure.NONE: 0.0,
    }[exposure]

    # Surprise multiplier
    surp_mult = {
        SurpriseLevel.GENUINE_SURPRISE: 1.8,
        SurpriseLevel.PARTIALLY_EXPECTED: 1.0,
        SurpriseLevel.FULLY_KNOWN: 0.4,
        SurpriseLevel.UNKNOWN: 1.0,
    }[surprise]

    return round(base * mult * exp_mult * surp_mult, 4)


def _build_reasoning(analysis: NewsAnalysis) -> str:
    return (
        f"Shock={analysis.shock_type.value}, "
        f"Channel={analysis.channel.value}, "
        f"Exposure={analysis.exposure.value}, "
        f"Materiality={analysis.materiality.value}, "
        f"Surprise={analysis.surprise.value}, "
        f"Direction={analysis.direction.value}, "
        f"Horizon={analysis.horizon.value}, "
        f"ExpectedMove={analysis.expected_move_pct*100:.2f}%"
    )


# ═══════════════════════════════════════════════════════════════════
#  MAIN ENTRY POINT
# ═══════════════════════════════════════════════════════════════════

def analyze(news: NewsItem, stock: Stock, relevance: float = 0.0) -> NewsAnalysis:
    """
    Run the full seven-question heuristic analysis on one (news, stock) pair.
    `relevance` should come from your existing sector-matching step.
    """
    shock = _classify_shock_type(news)
    channel = _classify_channel(news, stock)
    exposure = _classify_exposure(news, stock)
    materiality = _classify_materiality(news, stock)
    surprise = _classify_surprise(news)
    direction = _classify_direction(news, stock)
    horizon = _classify_horizon(news)

    # If exposure is NONE, zero out materiality and direction
    if exposure == Exposure.NONE:
        materiality = Materiality.IMMATERIAL
        direction = ImpactDirection.NEUTRAL
        expected_move = 0.0
    else:
        expected_move = _compute_expected_move(materiality, exposure, surprise, stock)

    # Confidence is a function of how many fields we could resolve
    resolved = sum([
        shock != ShockType.UNKNOWN,
        channel != Channel.UNKNOWN,
        exposure != Exposure.NONE,
        materiality != Materiality.UNKNOWN,
        surprise != SurpriseLevel.UNKNOWN,
        direction not in (ImpactDirection.AMBIGUOUS, ImpactDirection.NEUTRAL),
        horizon != Horizon.SHORT_TERM,   # default is less confident
    ])
    confidence = round(resolved / 7.0, 3)

    analysis = NewsAnalysis(
        ticker=stock.ticker,
        news_headline=news.headline,
        shock_type=shock,
        channel=channel,
        exposure=exposure,
        materiality=materiality,
        surprise=surprise,
        direction=direction,
        horizon=horizon,
        relevance_score=relevance,
        confidence=confidence,
        expected_move_pct=expected_move,
        reasoning="",
    )
    analysis.reasoning = _build_reasoning(analysis)
    return analysis


def analyze_batch(news_list: Sequence[NewsItem],
                  stock_list: Sequence[Stock],
                  relevance_fn: Callable[[NewsItem, Stock], float] | None = None) -> list[NewsAnalysis]:
    """
    Analyze every news × stock pair.
    Optionally pass your existing `relevance_fn` from `impact_scorer.py`.
    """
    results: list[NewsAnalysis] = []
    for news in news_list:
        for stock in stock_list:
            rel = relevance_fn(news, stock) if relevance_fn else 0.0
            if rel < 0.10:          # skip irrelevant pairs
                continue
            result = analyze(news, stock, relevance=rel)
            results.append(result)
    # Sort by expected absolute impact
    results.sort(key=lambda x: abs(x.expected_move_pct) * x.confidence, reverse=True)
    return results


# ═══════════════════════════════════════════════════════════════════
#  LLM ENRICHMENT (optional – calls your local Ollama/Kimi)
# ═══════════════════════════════════════════════════════════════════

LLM_PROMPT_TEMPLATE = """You are a senior equity analyst. Given the news and the company profile below, answer the seven questions in strict JSON.

News Headline: {headline}
News Summary: {summary}
Stock Ticker: {ticker}
Sector: {sector}
Industry: {industry}
Business: {business}

Answer ONLY with this JSON schema:
{{
  "shock_type": "permanent_valuation|temporary_sentiment|volatility_shock|mean_reversion|unknown",
  "channel": "revenue_growth|cost_structure|margin_expansion|regulatory|competitive|capital_structure|talent_ip|supply_chain|macro_sensitivity|sentiment_only|unknown",
  "exposure": "direct|indirect|sentiment_only|none",
  "materiality": "transformative|material|moderate|immaterial|unknown",
  "surprise": "fully_known|partially_expected|genuine_surprise|unknown",
  "direction": "positive|negative|mixed|ambiguous|neutral",
  "horizon": "intraday|short_term|medium_term|long_term|structural",
  "confidence": 0.0 to 1.0,
  "reasoning": "one sentence"
}}
"""

async def analyze_with_llm(news: NewsItem, stock: Stock,
                          llm_call: Callable[[str], Awaitable[str]]) -> NewsAnalysis:
    """
    Use your local LLM for the full seven-question analysis.
    `llm_call` is an async function that takes a prompt string and returns the raw response.
    """
    prompt = LLM_PROMPT_TEMPLATE.format(
        headline=news.headline,
        summary=news.summary,
        ticker=stock.ticker,
        sector=stock.sector,
        industry=stock.industry,
        business=stock.business_description[:200],
    )

    raw = await llm_call(prompt)

    # Try to extract JSON
    try:
        # Find JSON block
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0]
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0]
        data = json.loads(raw.strip())

        return NewsAnalysis(
            ticker=stock.ticker,
            news_headline=news.headline,
            shock_type=ShockType(data.get("shock_type", "unknown")),
            channel=Channel(data.get("channel", "unknown")),
            exposure=Exposure(data.get("exposure", "none")),
            materiality=Materiality(data.get("materiality", "unknown")),
            surprise=SurpriseLevel(data.get("surprise", "unknown")),
            direction=ImpactDirection(data.get("direction", "ambiguous")),
            horizon=Horizon(data.get("horizon", "short_term")),
            confidence=float(data.get("confidence", 0.5)),
            expected_move_pct=0.0,  # compute separately or trust LLM if provided
            reasoning=data.get("reasoning", "LLM analysis"),
        )
    except Exception as e:
        # Fallback to heuristic on LLM failure
        print(f"[WARN] LLM parse failed for {stock.ticker}: {e}")
        return analyze(news, stock, relevance=0.5)


# ═══════════════════════════════════════════════════════════════════
#  PIPELINE OUTPUT HELPERS
# ═══════════════════════════════════════════════════════════════════

def to_csv_rows(analyses: Sequence[NewsAnalysis]) -> list[dict]:
    """Flatten for CSV / DataFrame export."""
    return [a.to_dict() for a in analyses]


def filter_tradeable(analyses: Sequence[NewsAnalysis],
                     min_confidence: float = 0.4,
                     min_expected_move: float = 0.005,
                     directions: set[ImpactDirection] | None = None) -> list[NewsAnalysis]:
    """Return only analyses that meet your trading threshold."""
    dirs = directions or {ImpactDirection.POSITIVE, ImpactDirection.NEGATIVE}
    return [
        a for a in analyses
        if a.confidence >= min_confidence
        and abs(a.expected_move_pct) >= min_expected_move
        and a.direction in dirs
        and a.exposure != Exposure.NONE
    ]


def suggest_questions_from_analysis(analysis: NewsAnalysis) -> list[str]:
    """
    Generate scoring-engine style questions from a NewsAnalysis.
    Returns a list of 'Is [company] ... ?' strings ready for the Question Workshop.
    """
    questions: list[str] = []
    t = analysis.ticker
    d = analysis.direction.value
    c = analysis.channel.value.replace("_", " ")
    h = analysis.horizon.value.replace("_", " ")
    s = analysis.shock_type.value.replace("_", " ")
    m = analysis.materiality.value

    # Only suggest for direct/indirect exposure with meaningful direction
    if analysis.exposure in (Exposure.NONE, Exposure.SENTIMENT_ONLY):
        return questions
    if analysis.direction in (ImpactDirection.AMBIGUOUS, ImpactDirection.NEUTRAL, ImpactDirection.MIXED):
        return questions

    polarity = "bullish" if d == "positive" else "bearish"

    # Channel-specific question
    questions.append(
        f"Is {t} positioned to benefit from {c}-driven {polarity} momentum over a {h} horizon?"
    )

    # Materiality question for higher-impact events
    if m in ("transformative", "material"):
        questions.append(
            f"Does the recent {s} development represent a {m} {polarity} catalyst for {t}?"
        )

    # Horizon-specific question
    if analysis.horizon in (Horizon.INTRADAY, Horizon.SHORT_TERM):
        questions.append(
            f"Is {t} likely to experience {polarity} price pressure in the immediate short term?"
        )
    elif analysis.horizon in (Horizon.LONG_TERM, Horizon.STRUCTURAL):
        questions.append(
            f"Is {t} structurally {polarity} positioned for the long term due to recent developments?"
        )

    return questions


# ═══════════════════════════════════════════════════════════════════
#  CLI / STANDALONE ENTRY
# ═══════════════════════════════════════════════════════════════════

def _load_nyse_stocks() -> list[Stock]:
    """Best-effort load of NYSE tickers as Stock objects."""
    try:
        from company_loader import load_companies
        from config import COMPANIES_PATH
        companies = load_companies(COMPANIES_PATH)
        # Map to Stock objects with minimal metadata
        return [
            Stock(
                ticker=c.ticker,
                sector="unknown",
                industry="",
                market_cap_tier="mid",
                beta=1.0,
                business_description=c.name,
            )
            for c in companies
        ]
    except Exception as e:
        print(f"[WARN] Could not load NYSE list: {e}")
        return []


def run_cli() -> None:
    """Interactive CLI for the news analyzer."""
    print("=" * 60)
    print("  News Analyzer — 7-Dimension Impact Scan")
    print("=" * 60)
    print()
    print("Enter a news headline (and optional summary).")
    print("The analyzer will scan against the NYSE universe and show")
    print("the most affected tickers with suggested questions.")
    print()

    headline = input("Headline: ").strip()
    if not headline:
        print("No headline provided. Exiting.")
        return

    summary = input("Summary (optional): ").strip()

    news = NewsItem(headline=headline, summary=summary)
    stocks = _load_nyse_stocks()

    if not stocks:
        print("No stock universe loaded. Cannot analyze.")
        return

    print(f"\nScanning {len(stocks)} stocks...")
    results = analyze_batch([news], stocks)

    # Show top 20 with direct/indirect exposure
    filtered = [r for r in results if r.exposure != Exposure.NONE][:20]
    if not filtered:
        print("No direct or indirect exposure found across the universe.")
        return

    print(f"\nTop affected tickers:")
    print("-" * 60)
    for r in filtered[:10]:
        move = r.expected_move_pct * 100
        dir_arrow = "▲" if r.direction == ImpactDirection.POSITIVE else "▼" if r.direction == ImpactDirection.NEGATIVE else "◆"
        print(f"  {r.ticker:<6} {dir_arrow} {move:>5.2f}%  {r.exposure.value:<14} {r.materiality.value:<12} {r.confidence:.2f}")

    # Suggest questions for the top hit
    top = filtered[0]
    suggested = suggest_questions_from_analysis(top)
    if suggested:
        print(f"\nSuggested questions for {top.ticker}:")
        for q in suggested:
            print(f"  • {q}")

    # Export option
    print()
    save = input("Export full results to news_analysis.json? [y/N]: ").strip().lower()
    if save == "y":
        import json as _json
        out_path = f"results/news_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        Path("results").mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            _json.dump(to_csv_rows(filtered), f, indent=2)
        print(f"Saved to {out_path}")


if __name__ == "__main__":
    from pathlib import Path
    run_cli()
