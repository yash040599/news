# ================================================================
# app/hn.py
# ================================================================
# Hacker News data access. Uses only free, official/first-party
# feeds — no scraping, no API key required:
#
#   * Algolia HN Search API  (powers the search box on the HN site)
#       https://hn.algolia.com/api/v1/search_by_date
#       https://hn.algolia.com/api/v1/items/{id}
#
# Everything the dashboard needs (title, link, points, comment
# count) comes straight from these responses, so the UI can render
# WITHOUT any AI call.
# ================================================================

from __future__ import annotations

import html
import re
from typing import Any

import httpx

ALGOLIA_SEARCH = "https://hn.algolia.com/api/v1/search_by_date"
ALGOLIA_ITEM = "https://hn.algolia.com/api/v1/items/{id}"

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(raw: str | None) -> str:
    """Turn HN's HTML comment text into readable plain text."""
    if not raw:
        return ""
    text = raw.replace("<p>", "\n\n")
    text = _TAG_RE.sub("", text)
    return html.unescape(text).strip()


def hn_url(story_id: int | str) -> str:
    return f"https://news.ycombinator.com/item?id={story_id}"


async def search_stories(query: str, limit: int) -> list[dict[str, Any]]:
    """Fetch the newest HN stories matching `query` (e.g. 'AI').

    Returns lightweight dicts ready for the dashboard — no AI needed.
    """
    params = {
        "query": query,
        "tags": "story",
        "hitsPerPage": str(limit),
    }
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(ALGOLIA_SEARCH, params=params)
        resp.raise_for_status()
        data = resp.json()

    stories: list[dict[str, Any]] = []
    for hit in data.get("hits", []):
        object_id = hit.get("objectID")
        if not object_id:
            continue
        stories.append(
            {
                "id": object_id,
                "title": hit.get("title") or hit.get("story_title") or "(untitled)",
                "url": hit.get("url"),
                "hn_url": hn_url(object_id),
                "points": hit.get("points") or 0,
                "num_comments": hit.get("num_comments") or 0,
                "author": hit.get("author"),
                "created_at": hit.get("created_at"),
            }
        )
    return stories


def _flatten_comments(node: dict[str, Any], out: list[str], limit: int) -> None:
    """Depth-first collect of comment texts, capped at `limit`."""
    for child in node.get("children") or []:
        if len(out) >= limit:
            return
        text = _strip_html(child.get("text"))
        if text:
            out.append(text)
        _flatten_comments(child, out, limit)


async def get_story_detail(story_id: str, max_comments: int) -> dict[str, Any]:
    """Fetch a single story's full record incl. its comment tree.

    Returns story metadata, the story's own text (if any), and a
    flat list of the top comment texts for summarising.
    """
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(ALGOLIA_ITEM.format(id=story_id))
        resp.raise_for_status()
        item = resp.json()

    comments: list[str] = []
    _flatten_comments(item, comments, max_comments)

    return {
        "id": str(item.get("id", story_id)),
        "title": item.get("title") or "(untitled)",
        "url": item.get("url"),
        "hn_url": hn_url(story_id),
        "author": item.get("author"),
        "points": item.get("points") or 0,
        "created_at": item.get("created_at"),
        "story_text": _strip_html(item.get("text")),
        "num_comments": len(comments),
        "comments": comments,
    }


async def fetch_article_text(url: str | None, max_chars: int = 4000) -> str:
    """Best-effort fetch of the linked article's readable text.

    Never raises — on any failure returns "" so the summariser can
    fall back to the title/comments and the app keeps working.
    """
    if not url:
        return ""
    try:
        from bs4 import BeautifulSoup

        headers = {"User-Agent": "Mozilla/5.0 (news-pilot)"}
        async with httpx.AsyncClient(
            timeout=15, follow_redirects=True, headers=headers
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "")
            if "html" not in ctype and "text" not in ctype:
                return ""
            soup = BeautifulSoup(resp.text, "html.parser")

        for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
            tag.decompose()

        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        text = "\n".join(p for p in paragraphs if p)
        if not text:
            text = soup.get_text(" ", strip=True)
        return text[:max_chars].strip()
    except Exception:
        return ""
