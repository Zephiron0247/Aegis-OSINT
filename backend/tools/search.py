"""
backend/tools/search.py
Tavily wrapper. KEY CHANGE: include_raw_content=True pulls the actual
cleaned article text alongside the short snippet -- this is what fixes
the "agent only saw 2 sentences" problem. No separate fetch step needed;
Tavily does this in the same call.
"""

import os
from tavily import TavilyClient

client = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])


def web_search(query: str, max_results: int = 5) -> list[dict]:
    """
    Returns:
    [{ "title", "url", "content" (short snippet),
       "raw_content" (full page text, may be None if extraction failed),
       "published_date" }, ...]
    """
    result = client.search(
        query=query,
        search_depth="advanced",       # upgraded from "basic" -- better relevance ranking
        max_results=max_results,
        include_raw_content=True,      # THE fix -- full article text, not just a snippet
    )
    results = []
    for item in result.get("results", []):
        results.append({
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "content": item.get("content", ""),
            "raw_content": item.get("raw_content"),
            "published_date": item.get("published_date"),
        })
    return results


def web_search_domains(query: str, domains: list[str], max_results: int = 5) -> list[dict]:
    """
    Same as web_search, but biased toward specific domains -- used by the
    company profile step to prioritize official sites / registry sources
    over random blogs.
    """
    result = client.search(
        query=query,
        search_depth="advanced",
        max_results=max_results,
        include_raw_content=True,
        include_domains=domains,
    )
    results = []
    for item in result.get("results", []):
        results.append({
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "content": item.get("content", ""),
            "raw_content": item.get("raw_content"),
            "published_date": item.get("published_date"),
        })
    return results