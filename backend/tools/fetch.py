"""
trafilatura is a library built specifically to strip ads/navbars/junk
out of a webpage and leave just the actual article text — much cleaner
than raw BeautifulSoup for this use case.
"""

import trafilatura

def fetch_page_text(url: str, max_chars: int = 4000) -> str:
    """
    Downloads a URL and returns its main readable text content.
    Returns an empty string if the page can't be fetched/parsed —
    ALWAYS check for that and skip the source gracefully rather than crashing,
    since some sites block bots or are slow, especially live during a demo.
    """

    try:
        downloaded = trafilatura.fetch_url(url, no_ssl=True)
        if not downloaded:
            return ""
        text = trafilatura.extract(downloaded) or ""
        return text[:max_chars]
    except Exception as e:
        print(f"[fetch_page_text] failed for {url}: {e}")
        return ""