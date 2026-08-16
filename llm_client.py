"""
LLM client for stock scoring and question generation.
"""
from __future__ import annotations
import os
import re
from typing import Tuple, List, Dict, Any, Optional

import config
from models import Company, Question
from llm_router import get_router


# Regex to extract verdict from LLM response
VERDICT_PATTERN = re.compile(r"\b(Up|Down|Unclear)\b", re.IGNORECASE)


def _build_payload(
    messages: List[Dict[str, str]],
    max_tokens: int = 512,
    temperature: float = 0.0,
    stop: Optional[List[str]] = None,
    model: str = None,
) -> Dict[str, Any]:
    """Convert OpenAI-style messages into an Ollama generate payload."""
    system_text = ""
    prompt_text = ""
    for m in messages:
        role = m.get("role", "")
        content = m.get("content", "")
        if role == "system":
            system_text = content
        elif role == "user":
            prompt_text = content
        elif role == "assistant":
            prompt_text += f"\n\nAssistant: {content}\n\nUser: "

    payload: Dict[str, Any] = {
        "system": system_text,
        "prompt": prompt_text,
        "num_predict": max_tokens,
        "temperature": temperature,
        "stream": False,
    }

    if stop:
        payload["stop"] = stop

    if model:
        payload["model"] = model
    else:
        payload["model"] = os.getenv("OLLAMA_MODEL", config.OLLAMA_MODEL)

    return payload


def _post(
    messages: List[Dict[str, str]],
    max_tokens: int = 512,
    temperature: float = 0.0,
    stop: Optional[List[str]] = None,
    model: str = None,
) -> str:
    """
    Raw POST to LLM API via round-robin router.

    Args:
        messages: List of message dicts with 'role' and 'content'
        max_tokens: Max tokens to generate
        temperature: Sampling temperature
        stop: Optional stop sequences
        model: Model override (default from config)

    Returns:
        Raw response text

    Raises:
        RuntimeError if all endpoints fail
    """
    payload = _build_payload(messages, max_tokens, temperature, stop, model)
    router = get_router()
    data = router.post_requests(payload, timeout=(10, 600))
    return (data.get("response") or "").strip()


def _post_to_endpoint(
    endpoint_idx: int,
    messages: List[Dict[str, str]],
    max_tokens: int = 512,
    temperature: float = 0.0,
    stop: Optional[List[str]] = None,
    model: str = None,
) -> str:
    """
    Raw POST to a specific endpoint index from config.TEXT_ENDPOINTS.
    Used when you want to pin a particular question type to a particular box.
    """
    import requests

    if endpoint_idx < 0 or endpoint_idx >= len(config.TEXT_ENDPOINTS):
        raise ValueError(f"Invalid endpoint index {endpoint_idx}; configured endpoints: {len(config.TEXT_ENDPOINTS)}")

    endpoint = config.TEXT_ENDPOINTS[endpoint_idx]
    url = endpoint["url"].rstrip("/") + "/api/generate"
    payload = _build_payload(messages, max_tokens, temperature, stop, model)
    payload["model"] = endpoint.get("model", payload.get("model"))

    response = requests.post(url, json=payload, timeout=(10, 600))
    response.raise_for_status()
    data = response.json()
    return (data.get("response") or "").strip()


# =============================================================================
# Stock Scoring Functions
# =============================================================================

SYSTEM_PROMPT_SCORE = """You are a financial analyst evaluating how a stock responds to macroeconomic conditions.

Analyze the company based on its business model, industry, revenue sources, cost structure, and capital structure.

Respond in this exact format:

VERDICT: [Up/Down/Unclear]
REASONING: [Your concise explanation in 2-4 sentences]

The verdict must be exactly one word: Up, Down, or Unclear.
The reasoning should explain the key mechanisms (revenue impact, cost impact, valuation multiple impact, or credit demand)."""


def normalize_verdict(text: str) -> str:
    """Extract Up/Down/Unclear from text."""
    match = VERDICT_PATTERN.search(text or "")
    if not match:
        return "Unclear"
    word = match.group(1).lower()
    return "Up" if word == "up" else ("Down" if word == "down" else "Unclear")


def verdict_to_delta(verdict: str) -> int:
    """Convert verdict to numeric score."""
    v = verdict.lower()
    if v == "up":
        return 1
    elif v == "down":
        return -1
    return 0


def extract_reasoning(text: str) -> str:
    """Extract reasoning section from LLM response."""
    # Look for REASONING: prefix
    if "REASONING:" in text:
        parts = text.split("REASONING:", 1)
        if len(parts) > 1:
            return parts[1].strip()

    # Fallback: return everything after VERDICT line
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.strip().startswith("VERDICT:"):
            remaining = "\n".join(lines[i+1:])
            return remaining.replace("REASONING:", "").strip()

    return text.strip()


def ask_llm(question: Question, company: Company) -> Tuple[str, str]:
    """
    Ask LLM to evaluate a company against a question.

    Returns:
        (verdict, reasoning) where verdict is "Up"/"Down"/"Unclear"
    """
    user_prompt = f"""Company: {company.ticker}
Company Name: {company.name}

Question: {question.text}

Provide your VERDICT and REASONING."""

    try:
        content = _post(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_SCORE},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=config.MAX_TOKENS,
            temperature=config.TEMPERATURE,
        )

        verdict = normalize_verdict(content)
        reasoning = extract_reasoning(content)

        return verdict, reasoning

    except Exception as e:
        return "Unclear", f"LLM request failed: {e}"


# =============================================================================
# Universal Question Generation
# =============================================================================

SYSTEM_PROMPT_UNIVERSAL_QUESTIONS = """You generate stock-scoring questions from news articles.

CRITICAL CONTEXT:
- The question you write will be asked about EVERY stock on the NYSE.
- The company named in the article is ALMOST CERTAINLY NOT the company the question is about.
- Most NYSE companies have no direct connection to the article.
- Your job is to write a question that tests whether a generic NYSE company is bullish, bearish, or neutral BECAUSE OF the news in the article.

Rules for EVERY question:
1. Begin with the word "Is" (capital I, lowercase s).
2. The NYSE company has already been named elsewhere. Refer to it only as "the company" or "this company".
3. Ask whether the NEWS EVENT affects the GENERIC NYSE COMPANY through sales, revenue, costs, demand, operations, or supply chain — not whether the article's subject itself is affected.
4. Do NOT assume the company is in a specific industry or sells a specific product mentioned in the article.
5. Include the article date in the question.
6. The answer must indicate whether the company is bullish, bearish, or neutral.

DO NOT ask about regulators, politicians, countries, deals, markets, or events in general. The subject of the question must be the company.

Good examples:
- "Is the company likely to benefit from the EU approving the Paramount-Warner Bros. merger on June 29, 2026?" (tests impact on any NYSE company)
- "Is the company likely to see increased sales or demand because of the heatwave on June 29, 2026?" (does not assume the company sells AC or runs theaters)
- "Is the company's supply chain or operations likely to be harmed by the heatwave on June 29, 2026?" (focuses on economic impact, not product mix)

Bad examples:
- "Is the company likely to benefit from being nominated for multiple awards on June 29, 2026?" (wrong: assumes the company is the nominee)
- "Is the company an outdoor movie theater operator that could benefit from a heatwave on June 29, 2026?" (wrong: assumes a specific business model)
- "Is the company likely to benefit from increased demand for air conditioning during the heatwave on June 29, 2026?" (wrong: assumes the company sells AC units)
- "Is the EU likely to approve the Paramount-Warner Bros. merger?" (wrong subject: the EU)
- "Is the deal expected to close in 2026?" (wrong subject: the deal)

Return ONLY the questions, one per line, with no numbering or bullets."""


def generate_universal_questions(headline: str, article_text: str, n: int = 3, date: str = None) -> list[str]:
    """
    Ask the LLM to generate universal yes/no scoring questions from an article.
    Questions are applicable to any NYSE company, not ticker-specific.
    Each question begins with "Is" and assumes the company has already been named.
    """
    # Use only the date portion (e.g. "29 Jun 2026") so the LLM does not get
    # confused by the time/timezone part of an RFC-2822 date string.
    date_only = date.split()[0:3]
    date_clean = " ".join(date_only) if date_only else (date or "Unknown")

    prompt = f"""Article date: {date_clean}
Article headline: {headline}

Article text:
{article_text[:2000]}

Based on the article above, write {n} question(s).

REMEMBER:
- Begin with "Is".
- The NYSE company has already been named. Refer to it as "the company".
- The company IN THE ARTICLE is NOT the company the question is about. The question will be asked about every stock on the NYSE, most of which are unrelated to the article.
- Ask whether the NEWS EVENT could IMPACT the generic NYSE company through sales, revenue, costs, demand, operations, or supply chain.
- Do NOT assume the company is in a specific industry or sells a specific product mentioned in the article.
- Include the article date ({date_clean}) in the question.
- Do NOT ask about regulators, countries, deals, or markets.

Return ONLY the questions, one per line."""

    try:
        raw = _post(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_UNIVERSAL_QUESTIONS},
                {"role": "user", "content": prompt},
            ],
            max_tokens=512,
            temperature=0.0,
        )
    except Exception as e:
        print(f"[WARN] LLM question generation failed: {e}")
        return []

    questions: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        # Strip leading numbering/bullets
        line = re.sub(r"^(\d+[.):\-]|[\-\*•])\s+", "", line)
        # Keep only lines that begin with "Is" and refer to the company.
        if not re.match(r"^is\b", line, re.IGNORECASE):
            continue
        if "company" not in line.lower():
            continue
        questions.append(line)

    return questions[:n]


# =============================================================================
# Article-driven stock direction scoring
# =============================================================================

SYSTEM_PROMPT_ARTICLE_DIRECTION = """You evaluate whether a stock will go up, down, or stay neutral based on a news article.

Rules:
- Answer with ONLY one of: 1, 0, or -1.
- 1 means the stock is likely to go UP.
- 0 means NEUTRAL / no clear impact.
- -1 means the stock is likely to go DOWN.
- Do NOT add explanation, punctuation, or any other text.
- The company named in the article is NOT necessarily the company being asked about."""


def score_article_direction(article_headline: str, article_text: str, ticker: str, company_name: str, endpoint_idx: int = 0) -> int:
    """
    Ask the LLM whether a stock will go up, down, or neutral based on an article.
    Returns 1, 0, or -1. Defaults to 0 on failure.
    endpoint_idx pins the request to a specific TEXT_ENDPOINTS box.
    """
    user_prompt = f"""Article headline: {article_headline}

Article text:
{article_text[:2000]}

Based on this news, will {ticker} ({company_name}) stock go up, down, or neutral?
Answer with only "1", "0", or "-1"."""

    try:
        content = _post_to_endpoint(
            endpoint_idx=endpoint_idx,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_ARTICLE_DIRECTION},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=16,
            temperature=0.0,
        )
    except Exception as e:
        print(f"[WARN] LLM direction request failed for {ticker}: {e}")
        return 0

    content = content.strip()

    # Look for explicit -1 first to avoid matching the "1" inside "-1"
    if content == "-1" or "-1" in content:
        return -1
    if content == "1" or "1" in content:
        return 1
    if content == "0" or "0" in content:
        return 0

    # Word fallback
    lowered = content.lower()
    if any(word in lowered for word in ("up", "bull", "rise", "gain", "positive")):
        return 1
    if any(word in lowered for word in ("down", "bear", "fall", "drop", "negative")):
        return -1
    if any(word in lowered for word in ("neutral", "flat", "unchanged", "no impact")):
        return 0

    return 0


# =============================================================================
# Article-relevance likelihood scoring
# =============================================================================

SYSTEM_PROMPT_ARTICLE_LIKELIHOOD = """You evaluate how likely a news article is to affect a specific stock.

Rules:
- Answer with ONLY an integer from 1 to 99.
- 1 means the article is almost completely irrelevant to this stock.
- 99 means the article is highly likely to materially move this stock.
- Consider sector, business model, supply chain, customers, geography, and direct mention.
- Do NOT add explanation, punctuation, or any other text."""


def score_article_likelihood(article_headline: str, article_text: str, ticker: str, company_name: str, endpoint_idx: int = 1) -> int:
    """
    Ask the LLM how likely the article is to affect the given stock.
    Returns an integer 1-99. Defaults to 50 on failure.
    endpoint_idx pins the request to a specific TEXT_ENDPOINTS box.
    """
    user_prompt = f"""Article headline: {article_headline}

Article text:
{article_text[:2000]}

How likely is this news to materially affect {ticker} ({company_name})?
Answer with only an integer from 1 (very unlikely) to 99 (very likely)."""

    try:
        content = _post_to_endpoint(
            endpoint_idx=endpoint_idx,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_ARTICLE_LIKELIHOOD},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=16,
            temperature=0.0,
        )
    except Exception as e:
        print(f"[WARN] LLM likelihood request failed for {ticker}: {e}")
        return 50

    content = content.strip()

    # Extract first integer in range 1-99
    import re
    matches = re.findall(r"\b(\d{1,2})\b", content)
    for m in matches:
        val = int(m)
        if 1 <= val <= 99:
            return val

    # Fallback: map word cues
    lowered = content.lower()
    if any(word in lowered for word in ("highly", "very likely", "strong", "direct", "material")):
        return 80
    if any(word in lowered for word in ("unlikely", "irrelevant", "no impact", "minimal")):
        return 20

    return 50


# =============================================================================
# Combined triple scoring (single LLM call per article×stock)
# =============================================================================

SYSTEM_PROMPT_ARTICLE_TRIPLE = """You are evaluating ONE news article against ONE publicly traded company.

Use only:
1. information contained in the supplied article;
2. company context supplied in this request;
3. information that would have been reasonably available before the article timestamp.
Do not use knowledge of the stock's later price movement.

The company named in the article is NOT necessarily the company being asked about.

Output EXACTLY three numbers as JSON, nothing else:

{
  "direction": -1, 0, or 1,
  "relevance": integer 1-99,
  "revision": integer 0-4
}

direction: 1 = article is BULLISH for this company's stock, 0 = NEUTRAL / no clear impact,
-1 = BEARISH.

relevance: how likely this article is to materially affect this specific company's stock.
1 = almost completely irrelevant, 99 = highly likely to materially move the stock.
Consider sector, business model, supply chain, customers, geography, and direct mention.

revision: EXPECTATION-REVISION MAGNITUDE. After accounting for what reasonable investors
were likely to have already expected immediately before this article, how large a revision
to expectations for this company should this article cause?
Do NOT score whether the news is bullish or bearish (that is 'direction').
Do NOT score simple article relevance (that is 'relevance').
Score only the MAGNITUDE of the change from the prior expectation:
  0 = essentially no revision; stale, fully expected, or economically trivial
  1 = small revision
  2 = meaningful revision
  3 = large revision
  4 = exceptional revision
When explicit consensus estimates, prior guidance, forecasts, prior announced policy, or
other expectation anchors occur in the article, use them. When no reliable expectation
anchor exists, be conservative rather than assuming the event was surprising.

Be conservative. Do not manufacture precision when the article does not support it.
Return valid JSON only."""


def score_article_triple(article_headline: str, article_text: str, ticker: str, company_name: str) -> dict:
    """
    Single LLM call returning all three article×stock scores at once:
      {"direction": -1/0/1, "relevance": 1-99, "revision": 0-4}

    Routed through the least-loaded router, so the two Ollama boxes round-robin
    across stocks (one call per stock instead of two = ~2x throughput).

    Defaults on failure: {"direction": 0, "relevance": 50, "revision": 0}.
    """
    user_prompt = f"""Article headline: {article_headline}

Article text:
{article_text[:2000]}

Company: {ticker} ({company_name})

Return ONLY the JSON object with direction, relevance, and revision."""

    try:
        content = _post(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_ARTICLE_TRIPLE},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=64,
            temperature=0.0,
        )
    except Exception as e:
        print(f"[WARN] LLM triple-score request failed for {ticker}: {e}")
        return {"direction": 0, "relevance": 50, "revision": 0}

    return _parse_triple_response(content)


def _parse_triple_response(content: str) -> dict:
    """Best-effort parse of the triple-score JSON, with regex fallbacks."""
    result = {"direction": 0, "relevance": 50, "revision": 0}
    if not content:
        return result

    data = None
    start = content.find("{")
    end = content.rfind("}")
    if start != -1 and end > start:
        try:
            import json as _json
            data = _json.loads(content[start:end + 1])
        except Exception:
            data = None

    if isinstance(data, dict):
        try:
            d = int(data.get("direction", 0))
            result["direction"] = 1 if d > 0 else (-1 if d < 0 else 0)
        except (TypeError, ValueError):
            pass
        try:
            rel = int(data.get("relevance", 50))
            result["relevance"] = max(1, min(99, rel))
        except (TypeError, ValueError):
            pass
        try:
            rev = int(data.get("revision", 0))
            result["revision"] = max(0, min(4, rev))
        except (TypeError, ValueError):
            pass
        return result

    # Regex fallback: pull the three numbers out of free text
    m = re.search(r"direction\"?\s*[:=]\s*(-?\d)", content, re.IGNORECASE)
    if m:
        d = int(m.group(1))
        result["direction"] = 1 if d > 0 else (-1 if d < 0 else 0)
    m = re.search(r"relevance\"?\s*[:=]\s*(\d{1,2})", content, re.IGNORECASE)
    if m:
        result["relevance"] = max(1, min(99, int(m.group(1))))
    m = re.search(r"revision\"?\s*[:=]\s*([0-4])", content, re.IGNORECASE)
    if m:
        result["revision"] = int(m.group(1))
    return result


def dual_article_score(article_headline: str, article_text: str, ticker: str, company_name: str) -> dict:
    """
    Score one article against one stock.

    Uses a SINGLE combined LLM call (score_article_triple) routed through the
    least-loaded router, so both Ollama boxes round-robin across stocks.

    Returns:
        {
          "direction":  -1/0/1,          # bear / neutral / bull
          "likelihood": 1-99,            # P(relevance), legacy name kept
          "revision":   0-4,             # expectation-revision magnitude
          "bs":         direction * (likelihood / 50),          # legacy score
          "x":          direction * (likelihood / 100) * (revision / 4),  # research score
        }
    """
    scores = score_article_triple(article_headline, article_text, ticker, company_name)
    direction = scores["direction"]
    likelihood = scores["relevance"]
    revision = scores["revision"]

    bs = direction * (likelihood / 50.0)
    x = direction * (likelihood / 100.0) * (revision / 4.0)
    return {
        "direction": direction,
        "likelihood": likelihood,
        "revision": revision,
        "bs": round(bs, 4),
        "x": round(x, 4),
    }
