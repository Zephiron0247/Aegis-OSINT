"""
backend/company_profile.py
A dedicated, non-claim extraction step: pulls the basic "fact card" a
user actually wants at a glance -- official website, headquarters
address, contact info, founding year -- separate from the confidence-
scored pillars, since these are meta-facts, not investigative claims.
"""

from backend.llm import ask_llm_json
from backend.tools.search import web_search, web_search_domains
from scoring.models import CompanyProfile

PROFILE_SYSTEM_PROMPT = """You are extracting a basic company fact card from search \
results. Using ONLY the text provided, extract: the official website URL, \
headquarters address (city/state/country if a full street address isn't available), \
a public contact method (email or phone) if genuinely present, the year founded, \
and a one-sentence plain description of what the company does. If a field is not \
present in the given text, use null for that field -- never guess or invent.

Respond ONLY with JSON in this exact shape:
{
  "official_website": "https://... or null",
  "headquarters": "string or null",
  "contact": "string or null",
  "founded_year": "string or null",
  "description": "string or null",
  "source_url": "the URL of whichever single result was most useful, or null"
}
"""


def fetch_company_profile(query: str) -> CompanyProfile:
    # General search for the basics
    general_results = web_search(f"{query} official website headquarters contact", max_results=5)

    # Registry-biased search -- helps a lot for private/Indian companies where
    # aggregators like Zaubacorp/Tofler carry registration-grade facts that
    # generic web search often buries.
    registry_results = web_search_domains(
        query, domains=["zaubacorp.com", "tofler.in", "linkedin.com", "crunchbase.com"], max_results=3
    )

    all_results = general_results + registry_results
    if not all_results:
        return CompanyProfile()

    results_block = "\n\n".join(
        f"[{i}] URL: {r['url']}\nContent: {(r.get('raw_content') or r['content'])[:2000]}"
        for i, r in enumerate(all_results)
    )

    try:
        data = ask_llm_json(PROFILE_SYSTEM_PROMPT, f"Company: {query}\n\n{results_block}")
        return CompanyProfile(**data)
    except Exception:
        # Never let a profile-extraction hiccup take down the whole report
        return CompanyProfile()