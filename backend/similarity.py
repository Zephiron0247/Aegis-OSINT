"""
backend/similarity.py

Detects near-duplicate source content — e.g. five different news sites all
running the same syndicated press release. Without this check, a claim
could look "highly corroborated" just because one press release got
copy-pasted across five domains, when really there's only ONE original
source behind all of them.

Uses ROUGE-L: a standard text-overlap algorithm (measures the longest
matching sequence of words between two texts) from the same family as
ROUGE/BLEU used in NLP evaluation. It's a plain algorithm, not an LLM call
— fast, deterministic, and cheap to run on every claim.
"""

from rouge_score import rouge_scorer

_scorer = rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True)

# If two sources' text overlaps at or above this ROUGE-L F1 score, treat
# them as duplicate/syndicated content rather than independent corroboration.
DUPLICATE_THRESHOLD = 0.75


def is_near_duplicate(text_a: str, text_b: str) -> bool:
    if not text_a or not text_b:
        return False
    score = _scorer.score(text_a, text_b)["rougeL"].fmeasure
    return score >= DUPLICATE_THRESHOLD