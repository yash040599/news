# ================================================================
# app/main.py
# ================================================================
# FastAPI backend + static frontend server for the news pilot.
#
# Design rule: the raw Hacker News data always renders. AI summaries
# are layered on top via separate endpoints, and every summary
# response carries an `ok` flag so the frontend can gracefully show
# the story without a summary when Gemini fails or is out of quota.
# ================================================================

from __future__ import annotations

import os

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from config import Config
from app import cache, hn, summarizer

app = FastAPI(title="AI News Pilot")

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")


@app.on_event("startup")
def _startup() -> None:
    cache.init_db()


# ── Config for the frontend ─────────────────────────────────────
@app.get("/api/config")
def api_config() -> dict:
    return {
        "query": Config.NEWS_QUERY,
        "limit": Config.NEWS_LIMIT,
        "ai_enabled": Config.has_ai(),
    }


# ── Dashboard feed (raw HN — no AI, always works) ───────────────
@app.get("/api/stories")
async def api_stories(
    query: str | None = Query(default=None),
    limit: int | None = Query(default=None),
):
    q = query or Config.NEWS_QUERY
    n = limit or Config.NEWS_LIMIT
    try:
        stories = await hn.search_stories(q, n)
        return {"ok": True, "query": q, "stories": stories}
    except Exception as exc:
        return JSONResponse(
            status_code=502,
            content={"ok": False, "reason": "hn_fetch_failed", "detail": str(exc)},
        )


# ── Article summary for a single story (cached) ─────────────────
# Used both by dashboard cards (short) and the news page (full).
@app.get("/api/summary/{story_id}")
async def api_summary(story_id: str):
    cached = cache.get_article_summary(story_id)
    if cached:
        return {"ok": True, "cached": True, **cached}

    try:
        detail = await hn.get_story_detail(story_id, Config.MAX_COMMENTS_FOR_SUMMARY)
    except Exception as exc:
        return {"ok": False, "reason": "hn_fetch_failed", "detail": str(exc)}

    article_text = await hn.fetch_article_text(detail.get("url"))
    result = summarizer.summarize_article(
        title=detail["title"],
        article_text=article_text,
        story_text=detail.get("story_text", ""),
        comments=detail.get("comments", []),
    )

    if result.get("ok"):
        cache.save_article_summary(story_id, result["short"], result["full"])
    return result


# ── Full news page data (story + article summary + discussion) ──
@app.get("/api/story/{story_id}")
async def api_story(story_id: str, refresh: bool = Query(default=False)):
    try:
        detail = await hn.get_story_detail(story_id, Config.MAX_COMMENTS_FOR_SUMMARY)
    except Exception as exc:
        return JSONResponse(
            status_code=502,
            content={"ok": False, "reason": "hn_fetch_failed", "detail": str(exc)},
        )

    num_comments = detail.get("num_comments", 0)

    # Article summary — reuse cache unless refresh requested.
    article_summary = None if refresh else cache.get_article_summary(story_id)
    if article_summary:
        article_summary = {"ok": True, "cached": True, **article_summary}
    else:
        article_text = await hn.fetch_article_text(detail.get("url"))
        article_summary = summarizer.summarize_article(
            title=detail["title"],
            article_text=article_text,
            story_text=detail.get("story_text", ""),
            comments=detail.get("comments", []),
        )
        if article_summary.get("ok"):
            cache.save_article_summary(
                story_id, article_summary["short"], article_summary["full"]
            )

    # Discussion summary — keyed by comment count so Refresh picks up
    # new comments. `refresh=true` always regenerates.
    discussion = None if refresh else cache.get_discussion_summary(story_id, num_comments)
    if discussion is not None:
        discussion_summary = {"ok": True, "cached": True, "summary": discussion}
    else:
        discussion_summary = summarizer.summarize_discussion(
            detail["title"], detail.get("comments", [])
        )
        if discussion_summary.get("ok"):
            cache.save_discussion_summary(
                story_id, num_comments, discussion_summary["summary"]
            )

    return {
        "ok": True,
        "story": {
            "id": detail["id"],
            "title": detail["title"],
            "url": detail.get("url"),
            "hn_url": detail["hn_url"],
            "author": detail.get("author"),
            "points": detail.get("points", 0),
            "created_at": detail.get("created_at"),
            "story_text": detail.get("story_text", ""),
            "num_comments": num_comments,
        },
        "article_summary": article_summary,
        "discussion_summary": discussion_summary,
        "comments": detail.get("comments", []),
    }


# ── Frontend pages ──────────────────────────────────────────────
@app.get("/")
def index() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/news")
def news_page() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "news.html"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
