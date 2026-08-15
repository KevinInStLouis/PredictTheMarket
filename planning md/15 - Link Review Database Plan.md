# Link Review Database Plan

## Context
User wants a way to review/annotate links during the `manual_text_capture.py` workflow without necessarily capturing full article text. After opening a link in Edge, they can choose to "note/review" it, answer three questions, and that metadata gets saved to a database. Later, we'll review that database together and brainstorm.

## Goal
Add a temporary `n` (note) command to `manual_text_capture.py` that:
1. Prompts for a short description of the link
2. Prompts for what the link does / what it's about
3. Prompts for perceived usefulness
4. Saves all of this + URL metadata to `results/link_reviews.jsonl`

## Data Schema (JSONL)
Each record:
```json
{
  "timestamp": "2026-05-20T20:30:00",
  "url": "https://...",
  "sender": "CIO Dive <...>",
  "subject": "Oct. 28 - 2026 IT budget...",
  "domain": "link.ciodive.com",
  "description": "user's description",
  "purpose": "what it does",
  "usefulness": "user's rating or text",
  "source": "manual_text_capture"
}
```

## Implementation Steps
1. Add `n` to the command list in `manual_text_capture.py`
2. Add `save_link_review()` function (writes to `results/link_reviews.jsonl`)
3. Add `prompt_link_review()` function (asks the 3 questions)
4. Update the menu text to show the new option
5. Mark the URL as processed after review (so it doesn't come up again)

## Future: Review & Brainstorm
Once the user has collected a batch of reviews, we will:
- Load `results/link_reviews.jsonl`
- Analyze patterns (which senders are most useful, common topics, etc.)
- Brainstorm how to automate or prioritize links based on the review data
- Potentially build a scoring/ranking system for email links

## Files to Modify
- `manual_text_capture.py`

## New File
- `results/link_reviews.jsonl` (created at runtime)
