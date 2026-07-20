# AI News (Hacker News pilot)

A tiny app that pulls the latest **AI** stories from Hacker News, summarises
them with a free **Gemini** model, and shows them on a dashboard. Click a
story to read the full AI summary, a summary of the HN discussion, the
article link, and the top comments. A **Refresh** button re-pulls the comment
section and re-summarises it.

If the AI summary fails (Gemini free tier is capped), the app **still shows the
raw Hacker News story** — summaries are always optional.

## Tech stack

Mirrors `ai-portfolio-manager`: Python + the `google-genai` SDK (model
`gemini-2.5-flash`). Backend is FastAPI; the frontend is plain HTML/CSS/JS
(no build step). A small SQLite cache avoids re-spending Gemini quota.

- **Data:** free Hacker News APIs — no key, no scraping
  - Algolia HN Search: `https://hn.algolia.com/api/v1/search_by_date`
  - Algolia HN Item (comments): `https://hn.algolia.com/api/v1/items/{id}`
- **AI:** Gemini free tier (`GEMINI_API_KEY`)

## Setup

```powershell
# 1. from the project root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. configure your key
copy .env.example .env
#   then edit .env and paste your GEMINI_API_KEY
#   (same key as ai-portfolio-manager works)

# 3. run
python run.py
```

Open http://127.0.0.1:8000

## How it works

```
Dashboard  ──GET /api/stories──►  Algolia HN search (raw, instant)
   │  each card
   └────────GET /api/summary/{id}──►  Gemini short summary (cached)

News page  ──GET /api/story/{id}──►  story + article summary + discussion
   └── Refresh ── /api/story/{id}?refresh=true ── re-pulls comments,
                                                   re-summarises
```

- **AI is always optional.** Every summary endpoint returns `ok: true/false`.
  On `false` (e.g. quota) the UI shows the story without a summary.
- **Caching.** Article summaries are cached per story; discussion summaries
  are cached per `(story, comment-count)`, so Refresh naturally regenerates
  when new comments arrive.

## Change the topic

Edit `NEWS_QUERY` in `.env` (default `AI`) and `NEWS_LIMIT` for how many
stories to show.
