"""
backend/source_tiering.py
Classifies a source URL into a credibility tier using transparent,
rule-based logic.
"""

from urllib.parse import urlparse
from scoring.models import SourceTier

PRIMARY_DOMAINS = {
    "sec.gov", "prnewswire.com", "businesswire.com", "globenewswire.com",
    # Company-registry aggregators -- these republish official government
    # filing data (like India's MCA) verbatim, so they're treated as
    # Primary rather than Tertiary blogs.
    "zaubacorp.com", "tofler.in", "mca.gov.in",
}

SECONDARY_DOMAINS = {
    "reuters.com", "bloomberg.com", "nytimes.com", "wsj.com", "techcrunch.com",
    "forbes.com", "cnbc.com", "theverge.com", "wired.com", "ft.com", "bbc.com",
    "apnews.com", "businessinsider.com", "axios.com", "theguardian.com",
    "washingtonpost.com", "economist.com", "linkedin.com", "crunchbase.com",
}


def _get_domain(url: str) -> str:
    try:
        netloc = urlparse(url).netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def classify_source_tier(url: str, query: str) -> SourceTier:
    domain = _get_domain(url)
    if not domain:
        return SourceTier.TERTIARY

    # Broadened to catch government subdomains too, e.g. mca.gov.in
    if domain.endswith(".gov") or ".gov." in domain or domain in PRIMARY_DOMAINS:
        return SourceTier.PRIMARY

    query_words = [w.lower() for w in query.split() if len(w) > 3]
    domain_root = domain.split(".")[0]
    if any(word in domain_root or domain_root in word for word in query_words):
        return SourceTier.PRIMARY

    if domain in SECONDARY_DOMAINS:
        return SourceTier.SECONDARY

    return SourceTier.TERTIARY