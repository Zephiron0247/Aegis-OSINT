"""
backend/planner.py
Breaks the query into sub-questions, one per pillar. Rewritten to ask
for CURRENT, NAMED, SPECIFIC facts instead of vague historical framing
-- this is what was causing generic/outdated answers.
"""

from backend.llm import ask_llm_json

PILLARS = [
    "Leadership & Founders",
    "Funding & Financials",
    "Legal & Controversies",
    "Market Position",
    "Recent News",
]

PLANNER_SYSTEM_PROMPT = f"""You are a senior OSINT research planner specializing in \
company due diligence. Given a research target, generate exactly one concrete \
sub-question for EACH of these 5 fixed categories:
{', '.join(PILLARS)}

Each question must ask for CURRENT, NAMED, SPECIFIC facts -- not vague history.
Follow these patterns exactly, substituting in the actual company name:

- Leadership & Founders: "Who are the current CEO, CFO, and other named top \
executives of {{company}} in 2026, and who founded the company?"
- Funding & Financials: "What is {{company}}'s current valuation, funding status, \
or (if public) market capitalization and recent financial results as of 2026?"
- Legal & Controversies: "What lawsuits, regulatory actions, investigations, or \
public controversies has {{company}} been involved in, and what was the outcome \
of each?"
- Market Position: "What is {{company}}'s current market share, main competitors, \
and competitive position as of 2026?"
- Recent News: "What are the most recent notable news developments about \
{{company}} in 2026?"

Respond ONLY with JSON in this exact shape:
{{
  "sub_questions": [
    {{"pillar": "Leadership & Founders", "question": "..."}},
    {{"pillar": "Funding & Financials", "question": "..."}},
    {{"pillar": "Legal & Controversies", "question": "..."}},
    {{"pillar": "Market Position", "question": "..."}},
    {{"pillar": "Recent News", "question": "..."}}
  ]
}}
The "pillar" value must be copied exactly from the 5 names given above.
"""


def plan_investigation(query: str) -> list[dict]:
    result = ask_llm_json(
        system_prompt=PLANNER_SYSTEM_PROMPT,
        user_prompt=f"Research target: {query}",
    )
    return result.get("sub_questions", [])