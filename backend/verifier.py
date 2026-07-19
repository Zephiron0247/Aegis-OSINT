"""
backend/verifier.py

Extracts grounded claims from search results, tiers each source by
credibility, filters out near-duplicate/syndicated sources, and computes a
transparent, explainable confidence score.

KEY FIX: A relevance gate now drops any claim that is not clearly about
the target company — this kills the Cestrum/Carrum-style confusion where
adjacent company data leaks into the wrong report.
"""

from backend.llm import ask_llm_json
from backend.source_tiering import classify_source_tier
from backend.similarity import is_near_duplicate
from scoring.models import (
    Claim, Source, ConfidenceLevel, Pillar, SourceTier, ConfidenceExplanation
)
from datetime import datetime, timezone, timedelta

EXTRACTION_SYSTEM_PROMPT = """You are a fact-extraction assistant for an OSINT \
due-diligence agent. You will be given:
- The EXACT company name being researched (TARGET COMPANY)
- A research sub-question about that company
- A set of web search results

Your job:
1. Extract concrete factual claims that answer the sub-question.
2. Use ONLY information present in the provided search results — never invent facts.
3. CRITICAL: Every claim you extract MUST be about the TARGET COMPANY specifically.
   If a search result talks about a different company (even one with a similar name),
   IGNORE that result entirely. Do not mix up companies.
4. For each claim, list WHICH source indices (0-based) support it.

Respond ONLY with valid JSON, no markdown:
{
  "claims": [
    {"text": "claim text here", "supporting_source_indices": [0, 2]},
    ...
  ]
}
If no reliable claims about the target company can be extracted, return {"claims": []}.
"""

TIER_WEIGHTS = {
    SourceTier.PRIMARY: 3,
    SourceTier.SECONDARY: 2,
    SourceTier.TERTIARY: 1,
}

HIGH_THRESHOLD = 4
MEDIUM_THRESHOLD = 2


def _deduplicate_sources(sources: list[Source]) -> tuple[list[Source], int]:
    kept: list[Source] = []
    filtered_count = 0
    for source in sources:
        duplicate_of_index = None
        for i, existing in enumerate(kept):
            if is_near_duplicate(source.snippet, existing.snippet):
                duplicate_of_index = i
                break
        if duplicate_of_index is None:
            kept.append(source)
        else:
            filtered_count += 1
            existing = kept[duplicate_of_index]
            if TIER_WEIGHTS[source.tier] > TIER_WEIGHTS[existing.tier]:
                kept[duplicate_of_index] = source
    return kept, filtered_count


def score_and_explain(sources: list[Source]) -> tuple[ConfidenceLevel, ConfidenceExplanation]:
    deduped, filtered_count = _deduplicate_sources(sources)

    primary_count = sum(1 for s in deduped if s.tier == SourceTier.PRIMARY)
    secondary_count = sum(1 for s in deduped if s.tier == SourceTier.SECONDARY)
    tertiary_count = sum(1 for s in deduped if s.tier == SourceTier.TERTIARY)

    score = (
        primary_count * TIER_WEIGHTS[SourceTier.PRIMARY]
        + secondary_count * TIER_WEIGHTS[SourceTier.SECONDARY]
        + tertiary_count * TIER_WEIGHTS[SourceTier.TERTIARY]
    )

    if score >= HIGH_THRESHOLD:
        level = ConfidenceLevel.HIGH
    elif score >= MEDIUM_THRESHOLD:
        level = ConfidenceLevel.MEDIUM
    else:
        level = ConfidenceLevel.LOW

    tier_parts = []
    if primary_count:
        tier_parts.append(f"{primary_count} primary (official/regulatory)")
    if secondary_count:
        tier_parts.append(f"{secondary_count} secondary (established news)")
    if tertiary_count:
        tier_parts.append(f"{tertiary_count} tertiary (unverified/other)")
    tier_summary = ", ".join(tier_parts) if tier_parts else "no usable sources"

    dup_note = ""
    if filtered_count:
        dup_note = (
            f" {filtered_count} near-duplicate result(s) were filtered out "
            f"and not counted separately."
        )

    plain_text = (
        f"{level.value} confidence — based on {len(deduped)} independent "
        f"source(s): {tier_summary}.{dup_note}"
    )

    explanation = ConfidenceExplanation(
        independent_source_count=len(deduped),
        primary_count=primary_count,
        secondary_count=secondary_count,
        tertiary_count=tertiary_count,
        duplicates_filtered=filtered_count,
        score=score,
        plain_text=plain_text,
    )
    return level, explanation


def _is_dated(sources: list[Source]) -> bool:
    if not sources:
        return False
    valid_dates_count = 0
    old_dates_count = 0
    one_year_ago = datetime.now(timezone.utc) - timedelta(days=365)
    for s in sources:
        if not s.published_date:
            continue
        try:
            d_str = s.published_date.replace("Z", "+00:00")
            pub_date = datetime.fromisoformat(d_str)
            if pub_date.tzinfo is None:
                pub_date = pub_date.replace(tzinfo=timezone.utc)
            valid_dates_count += 1
            if pub_date < one_year_ago:
                old_dates_count += 1
        except ValueError:
            pass
    return valid_dates_count > 0 and valid_dates_count == old_dates_count


def _is_claim_relevant(claim_text: str, company_name: str) -> bool:
    """
    Relevance gate: returns False if the claim text doesn't contain any
    meaningful part of the company name. This is the last line of defence
    against cross-company contamination after the LLM extraction step.
    """
    claim_lower = claim_text.lower()
    # Check each word of the company name that's long enough to be meaningful
    name_words = [w.lower() for w in company_name.split() if len(w) > 3]
    if not name_words:
        return True  # too short to check, let it through
    return any(word in claim_lower for word in name_words)


def verify_sub_question(
    sub_question: str,
    search_results: list[dict],
    pillar: Pillar,
    company_name: str = "",   # NEW: passed from main.py for the relevance gate
) -> list[Claim]:
    if not search_results:
        return []

    sources_block = "\n\n".join(
        f"[{i}] URL: {r['url']}\nTitle: {r['title']}\nContent: {r['content']}"
        for i, r in enumerate(search_results)
    )

    # Thread the company name explicitly into the prompt
    target_line = f"TARGET COMPANY: {company_name}\n\n" if company_name else ""
    user_prompt = (
        f"{target_line}"
        f"Sub-question: {sub_question}\n\n"
        f"Search results:\n{sources_block}"
    )

    result = ask_llm_json(EXTRACTION_SYSTEM_PROMPT, user_prompt)

    claims = []
    for raw_claim in result.get("claims", []):
        claim_text = raw_claim.get("text", "").strip()
        if not claim_text:
            continue

        # Relevance gate — drop claims that aren't about the target company
        if company_name and not _is_claim_relevant(claim_text, company_name):
            continue

        indices = raw_claim.get("supporting_source_indices", [])
        supporting_sources = []
        for i in indices:
            if 0 <= i < len(search_results):
                r = search_results[i]
                tier = classify_source_tier(r["url"], sub_question)
                supporting_sources.append(
                    Source(
                        url=r["url"],
                        title=r["title"],
                        snippet=(r.get("raw_content") or r["content"])[:2000],
                        published_date=r.get("published_date"),
                        tier=tier,
                    )
                )

        if not supporting_sources:
            continue  # don't add unsourced claims

        confidence, explanation = score_and_explain(supporting_sources)
        dated_flag = _is_dated(supporting_sources)

        claims.append(
            Claim(
                text=claim_text,
                pillar=pillar,
                sources=supporting_sources,
                confidence=confidence,
                explanation=explanation,
                is_dated=dated_flag,
            )
        )
    return claims