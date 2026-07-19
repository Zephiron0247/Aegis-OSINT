"""
scoring/report_builder.py
Pure-Python logic (no LLM calls) that organizes claims: groups them by
pillar, and pulls risk flags out of the Legal & Controversies pillar.
"""

from collections import defaultdict
from scoring.models import Claim, Pillar
from backend.similarity import is_near_duplicate
from backend.verifier import score_and_explain


def group_claims_by_pillar(claims: list[Claim]) -> dict[Pillar, list[Claim]]:
    """
    Turns one flat list of claims into {pillar: [claims...]} so each
    section of the report only has to look at its own claims.
    """
    grouped = defaultdict(list)
    for claim in claims:
        grouped[claim.pillar].append(claim)
    return grouped


def extract_risk_flags(claims: list[Claim]) -> list[str]:
    """
    Pulls out anything from the Legal & Controversies pillar and turns
    it into a short flat list of plain-English risk flags.
    """
    flags = []
    for claim in claims:
        if claim.pillar == Pillar.LEGAL:
            flags.append(f"[{claim.confidence.value}] {claim.text}")
    return flags



def consolidate_pillar_claims(claims: list[Claim], max_claims: int = 6) -> list[Claim]:
    """
    Two jobs in one pass:
    1. Merge near-duplicate claims -- e.g. "$46.07B" / "$44.15B" / "$44.15B"
       market cap figures from 3 different sites are the SAME underlying
       fact reported slightly differently, not 3 separate findings. Uses
       the same ROUGE-L similarity check already used for source dedup,
       just applied to claim TEXT instead of source snippets.
    2. Caps the pillar to its strongest findings so a report reads like
       5-8 curated facts instead of a 40-line data dump.
    """
    merged: list[Claim] = []

    for claim in claims:
        match_index = None
        for i, existing in enumerate(merged):
            if is_near_duplicate(claim.text, existing.text):
                match_index = i
                break

        if match_index is None:
            merged.append(claim)
        else:
            existing = merged[match_index]
            existing_urls = {s.url for s in existing.sources}
            combined_sources = existing.sources + [
                s for s in claim.sources if s.url not in existing_urls
            ]
            # Keep the wording from whichever original claim had the
            # stronger source backing -- more likely to be precisely worded.
            stronger_text = (
                claim.text if claim.explanation.score > existing.explanation.score
                else existing.text
            )
            # Recompute confidence from the COMBINED source set -- merging
            # 3 tertiary sources can legitimately push a claim from Low to
            # Medium, since it really is now corroborated 3 ways.
            confidence, explanation = score_and_explain(combined_sources)
            merged[match_index] = existing.model_copy(update={
                "text": stronger_text,
                "sources": combined_sources,
                "confidence": confidence,
                "explanation": explanation,
            })

    merged.sort(key=lambda c: c.explanation.score, reverse=True)
    return merged[:max_claims]