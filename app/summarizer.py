# ================================================================
# app/summarizer.py
# ================================================================
# Thin Gemini wrapper. Mirrors the ai-portfolio-manager pattern:
#
#     from google import genai
#     client = genai.Client(api_key=...)
#     client.models.generate_content(model=..., contents=..., config=...)
#
# CORE RULE FOR THIS APP: summarising is ALWAYS optional. Every
# public function catches its own errors and returns a structured
# result with ok=False instead of raising, so a Gemini quota/rate
# failure never breaks the page — the UI just shows the raw story.
# ================================================================

from __future__ import annotations

import json
import re
from typing import Any

from config import Config

_client = None


def _get_client():
    """Lazily create and reuse a single Gemini client."""
    global _client
    if _client is None:
        from google import genai

        _client = genai.Client(api_key=Config.GEMINI_API_KEY)
    return _client


def _generate(prompt: str, max_tokens: int) -> str:
    """One raw Gemini call. Raises on failure (callers handle it)."""
    from google import genai

    client = _get_client()
    gen_kwargs: dict[str, Any] = {"max_output_tokens": max_tokens}
    # gemini-2.5-* are "thinking" models; disable the reasoning budget
    # so the full token budget goes to the visible answer.
    try:
        gen_kwargs["thinking_config"] = genai.types.ThinkingConfig(thinking_budget=0)
    except Exception:
        pass

    resp = client.models.generate_content(
        model=Config.GEMINI_MODEL,
        contents=prompt,
        config=genai.types.GenerateContentConfig(**gen_kwargs),
    )
    return (resp.text or "").strip()


def _extract_json(text: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of a model response."""
    if not text:
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


# ================================================================
# ARTICLE SUMMARY (used on dashboard cards + top of the news page)
# ================================================================

def summarize_article(
    title: str, article_text: str, story_text: str, comments: list[str]
) -> dict[str, Any]:
    """Return {ok, short, full}. `short` is 1–2 lines for the card,
    `full` is a short paragraph for the news page. Never raises."""
    if not Config.has_ai():
        return {"ok": False, "reason": "no_api_key"}

    context_parts = [f"Title: {title}"]
    if article_text:
        context_parts.append(f"Article text:\n{article_text}")
    elif story_text:
        context_parts.append(f"Story text:\n{story_text}")
    elif comments:
        context_parts.append(
            "No article text available. Infer the topic from these reader "
            "comments:\n" + "\n---\n".join(comments[:8])
        )
    context = "\n\n".join(context_parts)

    prompt = (
        "You are summarising a tech news story for a busy reader.\n"
        "Return ONLY a JSON object with exactly these keys:\n"
        '  "short": a punchy 1-2 sentence summary (max ~40 words),\n'
        '  "full": a clear 3-5 sentence summary of what the story is about '
        "and why it matters.\n"
        "Do not include markdown, code fences, or any text outside the JSON.\n\n"
        f"{context}"
    )

    try:
        raw = _generate(prompt, Config.ARTICLE_SUMMARY_MAX_TOKENS)
    except Exception as exc:  # quota, rate limit, network, etc.
        return {"ok": False, "reason": _classify(exc)}

    data = _extract_json(raw)
    if not data or "short" not in data:
        # Model returned prose instead of JSON — still usable.
        text = raw.strip()
        if not text:
            return {"ok": False, "reason": "empty_response"}
        return {"ok": True, "short": text[:200], "full": text}

    return {
        "ok": True,
        "short": str(data.get("short", "")).strip(),
        "full": str(data.get("full", "")).strip(),
    }


# ================================================================
# DISCUSSION SUMMARY (refreshable — pulls the comment section)
# ================================================================

def summarize_discussion(title: str, comments: list[str]) -> dict[str, Any]:
    """Summarise the HN comment thread. Returns {ok, summary}. Never raises."""
    if not Config.has_ai():
        return {"ok": False, "reason": "no_api_key"}
    if not comments:
        return {"ok": False, "reason": "no_comments"}

    joined = "\n---\n".join(comments)
    prompt = (
        "Below are reader comments from a Hacker News discussion about:\n"
        f'"{title}"\n\n'
        "Summarise the DISCUSSION (not the article) in 3-6 concise bullet "
        "points: the main viewpoints, any disagreements, and useful insights. "
        "Return plain text bullets starting with '- '. No preamble.\n\n"
        f"Comments:\n{joined}"
    )

    try:
        raw = _generate(prompt, Config.DISCUSSION_SUMMARY_MAX_TOKENS)
    except Exception as exc:
        return {"ok": False, "reason": _classify(exc)}

    if not raw:
        return {"ok": False, "reason": "empty_response"}
    return {"ok": True, "summary": raw}


def _classify(exc: Exception) -> str:
    """Turn an exception into a short reason code for the UI."""
    msg = str(exc).lower()
    if "quota" in msg or "429" in msg or "resource_exhausted" in msg or "rate" in msg:
        return "quota_exceeded"
    if "api key" in msg or "permission" in msg or "401" in msg or "403" in msg:
        return "auth_error"
    return "ai_error"
