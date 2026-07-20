# ================================================================
# config.py
# ================================================================
# Single source of truth for app settings. Mirrors the pattern
# used in ai-portfolio-manager: load .env, expose a Config class.
# ================================================================

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # ── Gemini (free tier) ───────────────────────────────────────
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Max output tokens per summary call (keeps responses tight).
    ARTICLE_SUMMARY_MAX_TOKENS: int = 700
    DISCUSSION_SUMMARY_MAX_TOKENS: int = 900

    # ── Hacker News feed ─────────────────────────────────────────
    NEWS_QUERY: str = os.getenv("NEWS_QUERY", "AI")
    NEWS_LIMIT: int = int(os.getenv("NEWS_LIMIT", "15"))

    # How many top comments to feed the discussion summariser.
    MAX_COMMENTS_FOR_SUMMARY: int = 25

    # ── Cache ────────────────────────────────────────────────────
    CACHE_DB_PATH: str = os.path.join("data", "cache.db")

    @classmethod
    def has_ai(cls) -> bool:
        """True when a Gemini key is configured. When False the app
        still runs — it just skips summaries and shows raw stories."""
        return bool(cls.GEMINI_API_KEY and cls.GEMINI_API_KEY != "your_gemini_api_key_here")
