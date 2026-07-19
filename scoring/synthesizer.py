"""
scoring/synthesizer.py

TOKEN-EFFICIENT rewrite: instead of 1 LLM call per pillar (5 calls)
+ 1 overview call = 6 calls total, we now make just 2 calls:
  1. overview paragraph
  2. all 5 pillar key-findings in one batch JSON call

This alone cuts ~60% of token usage per investigation.
"""

from backend.llm import ask_llm, ask_llm_json
from scoring.models import Claim, ConfidenceLevel, Pillar
import groq


OVERVIEW_SYSTEM_PROMPT = """You are writing the opening paragraph of an OSINT \
due-diligence report. Write 3-5 plain-English sentences giving a high-level picture \
of the company based on the findings below. Focus on what kind of company it is, \
its overall standing, and the single most notable thing about it. \
Do not repeat individual claim details — those are in the sections below. \
Do not use jargon. If findings are sparse, say so honestly."""


BATCH_KEY_FINDINGS_SYSTEM_PROMPT = """You are writing the "Key Findings" section of \
an OSINT due-diligence report. You will receive findings grouped by category.

For EACH category, write exactly ONE sentence (15-25 words) that captures the most \
important finding in plain English. If a category has no findings, write \
"No verifiable information found."

Respond ONLY with valid JSON (no markdown, no explanation):
{
  "Leadership & Founders": "one sentence here",
  "Funding & Financials": "one sentence here",
  "Legal & Controversies": "one sentence here",
  "Market Position": "one sentence here",
  "Recent News": "one sentence here"
}"""


def synthesize_overview(query: str, claims: list[Claim]) -> str:
    if not claims:
        return f"No verifiable public information could be found for '{query}'. This may indicate the organisation is very small, private, or operates under a different registered name."
    findings_block = "\n".join(
        f"- [{c.pillar.value}] [{c.confidence.value}] {c.text}" for c in claims
    )
    user_prompt = f"Company: {query}\n\nAll verified findings:\n{findings_block}"
    try:
        return ask_llm(OVERVIEW_SYSTEM_PROMPT, user_prompt)
    except Exception:
        return f"Investigation complete for '{query}'. See detailed findings below."


def synthesize_all_key_findings(claims_by_pillar: dict) -> dict[str, str]:
    """
    Single LLM call that returns one key-finding sentence per pillar.
    Replaces 5 separate synthesize_pillar_summary() calls.
    """
    sections = []
    for pillar in Pillar:
        pillar_claims = claims_by_pillar.get(pillar, [])
        if pillar_claims:
            bullet_lines = "\n".join(
                f"  - [{c.confidence.value}] {c.text}" for c in pillar_claims
            )
            sections.append(f"{pillar.value}:\n{bullet_lines}")
        else:
            sections.append(f"{pillar.value}:\n  (no findings)")

    user_prompt = "Findings by category:\n\n" + "\n\n".join(sections)

    try:
        result = ask_llm_json(BATCH_KEY_FINDINGS_SYSTEM_PROMPT, user_prompt)
        # Ensure all pillars are present even if LLM missed one
        return {
            p.value: result.get(p.value, "No verifiable information found.")
            for p in Pillar
        }
    except Exception:
        return {p.value: "No verifiable information found." for p in Pillar}


def compute_overall_confidence(claims: list[Claim]) -> ConfidenceLevel:
    if not claims:
        return ConfidenceLevel.LOW
    total = len(claims)
    high = sum(1 for c in claims if c.confidence == ConfidenceLevel.HIGH)
    low = sum(1 for c in claims if c.confidence == ConfidenceLevel.LOW)
    if high / total > 0.5:
        return ConfidenceLevel.HIGH
    if low / total > 0.5:
        return ConfidenceLevel.LOW
    return ConfidenceLevel.MEDIUM