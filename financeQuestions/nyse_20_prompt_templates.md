# NYSE Ticker Analysis — 20 Prompt Templates (Market Snapshot: 2026-01-18)

Use these templates with a per-ticker “Ticker Packet” (see `ticker_packet_template.md`).

**Placeholders**
- `{TICKER}` `{COMPANY}` `{SECTOR}` `{INDUSTRY}` `{MARKET_CONTEXT}` `{RELEVANT_EVENTS}` `{PEERS}` `{FINANCIALS}` `{POSITIONING}` `{RISK_LIMITS}`

---

## 01) Snapshot Relevance Filter
You are analyzing **{TICKER} ({COMPANY})**. From **{RELEVANT_EVENTS}**, pick the **5 most material** events for this company. For each: (a) impact channel (demand/supply/regulation/cost/cyber/capex/FX), (b) direction (+/−/mixed), (c) time horizon (0–3m, 3–12m, 1–3y), (d) confidence, (e) what to monitor next.

Return as JSON: `{"top_events": [...], "watchlist": [...], "summary": "..."}`.

## 02) Earnings & Guidance Bridge
Given **{MARKET_CONTEXT}** and **{RELEVANT_EVENTS}**, write an “earnings bridge” for **{TICKER}**: what moves **revenue**, **gross margin**, and **opex** over the next 2 quarters. Include best/base/bear cases and 3 KPIs to track.

## 03) Macro Sensitivity Map
Map {TICKER}’s sensitivity to macro variables referenced in **{MARKET_CONTEXT}** (rates, housing, productivity/unit labor costs, USD, consumer demand). For each variable: mechanism, leading indicators, and expected sign.

## 04) Policy / Regulation Exposure
From **{RELEVANT_EVENTS}** and **{MARKET_CONTEXT}**, list the top policy/regulatory items that could affect {TICKER}. Explain: compliance cost, market access risk, litigation risk, and potential offsets.

## 05) Competitive Positioning (Peer Lens)
Compare {TICKER} vs **{PEERS}** under the snapshot themes. Identify where the company is advantaged/disadvantaged and what “next move” you’d expect (pricing, product, M&A, cost cuts).

## 06) AI / Automation Impact
Using the AI-related context in **{MARKET_CONTEXT}**, assess how AI adoption changes {TICKER}’s unit economics and competitive moat. Split into: (1) internal productivity, (2) product differentiation, (3) customer acquisition, (4) risk (governance/cyber/model errors).

## 07) Cybersecurity & Operational Resilience
From cybersecurity events in **{RELEVANT_EVENTS}**, assess {TICKER}’s cyber risk surface. Provide: most likely incident types, business interruption vectors, financial/insurance implications, and 5 questions you’d ask management.

## 08) Supply Chain & Logistics Read-through
Using logistics/trucking/warehousing items in **{MARKET_CONTEXT}**, infer impacts on {TICKER}’s inbound supply, outbound fulfillment, and costs. Highlight 3 scenario triggers (capacity tightness, rates, disruption).

## 09) Labor & Productivity Read-through
Using labor/productivity items in **{MARKET_CONTEXT}**, evaluate wage pressure vs productivity gains for {TICKER}. Provide a “margin tug-of-war” table: pressures vs offsets.

## 10) Capital Allocation & Balance Sheet Implications
Given {FINANCIALS} and snapshot risks/opportunities, recommend capital allocation priorities (buybacks/dividends/debt reduction/capex/M&A). Include constraints and red flags.

## 11) Valuation: Narrative to Numbers
Translate the snapshot narrative into valuation drivers for {TICKER}. Provide a 3-driver model (growth, margin, multiple) and show what would justify multiple expansion vs compression.

## 12) Catalysts Calendar (Next 90 Days)
Create a 90-day catalyst calendar for {TICKER} based on **{RELEVANT_EVENTS}** plus the company’s typical cadence (earnings, filings, product launches). Tag each catalyst as expected/unknown binary/optional.

## 13) Risk Register
Build a risk register for {TICKER} with 10 items: probability, impact, early warning signals, and mitigation. Use snapshot items where applicable.

## 14) Bull / Bear Debate (Steelman)
Write the strongest bull case and strongest bear case for {TICKER} using **{MARKET_CONTEXT}** and **{RELEVANT_EVENTS}**. Then state what evidence would change your mind.

## 15) Scenario Analysis (3x3)
Construct a 3x3 scenario grid for {TICKER}: macro (easy/base/tight) × company execution (strong/ok/weak). Provide outcome ranges for revenue growth and operating margin.

## 16) Thematic Fit Score
Score {TICKER} (0–10) on each major theme implied by the snapshot (AI infra, sovereign cloud, retail AI, logistics rationalization, cyber risk, defense spend, trade/tariffs). Justify each score in 2–3 bullets.

## 17) Second-Order Effects
Identify 5 second-order effects from snapshot events that could indirectly affect {TICKER} (e.g., supplier/customer read-through, substitution, regulatory spillovers). Rank by plausibility.

## 18) What the Market Is Missing
Assume the market is underpricing one angle about {TICKER} given the snapshot. Propose 3 “mispriced” hypotheses and how to test each.

## 19) Trade Idea (If You Must)
If forced to make a trade in {TICKER} today, propose: direction, thesis, invalidation point, catalysts, and risk controls. Tie it explicitly to **{MARKET_CONTEXT}** and **{RELEVANT_EVENTS}**.

## 20) Monitoring Dashboard Spec
Design a monitoring dashboard for {TICKER}: metrics, data sources, update frequency, and alert thresholds. Include at least 2 macro, 2 sector, and 4 company-specific metrics.
