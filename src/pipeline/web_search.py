"""
Sathya Assist - Safe Official sathyabama.ac.in Web-Search Fallback

Searches only site:sathyabama.ac.in when local ChromaDB retrieval has no
matching circular, with strict domain validation and a short timeout.
Automatically disabled during pytest and run_eval.py, or when
SATHYA_DISABLE_WEB_SEARCH=1 is set.
"""

import logging
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


def _is_official_sathyabama_url(url: str) -> bool:
    """Returns True only if the URL uses http/https on sathyabama.ac.in."""
    try:
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower()
        return parsed.scheme in ("http", "https") and (
            host == "sathyabama.ac.in" or host.endswith(".sathyabama.ac.in")
        )
    except Exception:
        return False


def _extract_target_url(href: str) -> str:
    """Unwraps DuckDuckGo redirect links if present."""
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in (parsed.hostname or "") and parsed.path.startswith("/l/"):
        qs = urllib.parse.parse_qs(parsed.query)
        uddg = qs.get("uddg")
        if uddg:
            return uddg[0]
    return href


def search_sathyabama_web(
    query: str,
    max_results: int = 3,
    timeout: float = 4.0,
) -> List[Dict[str, Any]]:
    """
    Searches site:sathyabama.ac.in and returns chunk dicts compatible with
    build_context_block() and SathyaRAGChain._extract_citations().
    """
    if (
        "pytest" in sys.modules
        or os.getenv("SATHYA_DISABLE_WEB_SEARCH") == "1"
        or Path(sys.argv[0]).name == "run_eval.py"
    ):
        return []

    clean_q = query.strip()
    if not clean_q:
        return []

    search_url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode(
        {"q": f"site:sathyabama.ac.in {clean_q}"}
    )
    req = urllib.request.Request(
        search_url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; SathyaAssist/1.0; +https://www.sathyabama.ac.in/)"
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        logger.debug("Official sathyabama.ac.in web search failed: %s", exc)
        return []

    soup = BeautifulSoup(html, "html.parser")
    results: List[Dict[str, Any]] = []
    for item in soup.select(".result"):
        link = item.select_one("a.result__a")
        snippet_el = item.select_one(".result__snippet")
        if not link:
            continue
        url = _extract_target_url(link.get("href", ""))
        if not _is_official_sathyabama_url(url):
            continue
        title = link.get_text(" ", strip=True)
        snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        if not snippet and not title:
            continue
        results.append(
            {
                "content": f"{title}\n{snippet}".strip(),
                "metadata": {
                    "document_id": "SATHYABAMA_WEB",
                    "source_url": url,
                    "section_heading": title or "Official Sathyabama Webpage",
                    "category": "Official Web",
                },
                "score": 0.5,
            }
        )
        if len(results) >= max_results:
            break
    return results
