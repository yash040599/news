// ================================================================
// static/app.js
// Shared frontend logic for the dashboard and the news page.
//
// Guiding rule: the raw Hacker News content renders first and always.
// AI summaries are fetched separately and degrade gracefully — if a
// summary call returns ok:false we show the story without it.
// ================================================================

const FALLBACK_MESSAGES = {
  quota_exceeded: "AI summary unavailable (Gemini free quota reached).",
  auth_error: "AI summary unavailable (check GEMINI_API_KEY).",
  no_api_key: "AI summary disabled (no Gemini key configured).",
  no_comments: "No comments yet to summarise.",
  empty_response: "AI returned an empty summary.",
  ai_error: "AI summary unavailable right now.",
  hn_fetch_failed: "Could not load story data.",
};

function fallbackText(reason) {
  return FALLBACK_MESSAGES[reason] || "AI summary unavailable.";
}

function timeAgo(iso) {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  const mins = Math.round((Date.now() - then) / 60000);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.round(hrs / 24)}d ago`;
}

function domainOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

// ================================================================
// DASHBOARD
// ================================================================
async function loadStories() {
  const status = document.getElementById("status");
  const grid = document.getElementById("grid");
  const btn = document.getElementById("refresh-btn");
  if (!grid) return;

  btn.disabled = true;
  status.textContent = "Loading latest stories…";
  grid.innerHTML = "";

  try {
    const cfg = await fetch("/api/config").then((r) => r.json());
    document.getElementById("source-tag").textContent =
      `${cfg.query} · from Hacker News`;

    const data = await fetch(
      `/api/stories?query=${encodeURIComponent(cfg.query)}&limit=${cfg.limit}`
    ).then((r) => r.json());

    if (!data.ok) {
      status.innerHTML = `<span class="error">Could not reach Hacker News. Try refresh.</span>`;
      return;
    }
    status.textContent = "";
    data.stories.forEach((s) => grid.appendChild(renderCard(s, cfg.ai_enabled)));

    // Lazily fetch summaries one at a time to stay under Gemini's
    // per-minute rate limit. Each card degrades on its own.
    if (cfg.ai_enabled) {
      for (const s of data.stories) {
        await hydrateCardSummary(s.id);
      }
    }
  } catch (e) {
    status.innerHTML = `<span class="error">Error: ${e.message}</span>`;
  } finally {
    btn.disabled = false;
  }
}

function renderCard(s, aiEnabled) {
  const card = document.createElement("div");
  card.className = "card";
  card.onclick = () => (window.location.href = `/news?id=${s.id}`);

  const domain = domainOf(s.url);
  const summaryText = aiEnabled ? "Summarising…" : "AI summary disabled.";
  const summaryClass = aiEnabled ? "summary pending" : "summary fallback";

  card.innerHTML = `
    <h3>${escapeHtml(s.title)}</h3>
    <div class="${summaryClass}" id="sum-${s.id}">${summaryText}</div>
    <div class="meta">
      <span>▲ ${s.points}</span>
      <span class="dot">💬 ${s.num_comments}</span>
      ${s.author ? `<span class="dot">${escapeHtml(s.author)}</span>` : ""}
      ${s.created_at ? `<span class="dot">${timeAgo(s.created_at)}</span>` : ""}
      ${domain ? `<span class="dot">${escapeHtml(domain)}</span>` : ""}
    </div>
  `;
  return card;
}

async function hydrateCardSummary(id) {
  const el = document.getElementById(`sum-${id}`);
  if (!el) return;
  try {
    const res = await fetch(`/api/summary/${id}`).then((r) => r.json());
    if (res.ok) {
      el.className = "summary";
      el.textContent = res.short || res.full || "(no summary)";
    } else {
      el.className = "summary fallback";
      el.textContent = fallbackText(res.reason);
    }
  } catch {
    el.className = "summary fallback";
    el.textContent = "AI summary unavailable.";
  }
}

// ================================================================
// NEWS PAGE
// ================================================================
function getStoryId() {
  return new URLSearchParams(window.location.search).get("id");
}

async function loadStory(refresh) {
  const id = getStoryId();
  const status = document.getElementById("status");
  const content = document.getElementById("content");
  const btn = document.getElementById("refresh-btn");
  if (!status) return;

  if (!id) {
    status.innerHTML = `<span class="error">No story id.</span>`;
    return;
  }

  btn.disabled = true;
  if (refresh) {
    btn.innerHTML = `<span class="spin">↻</span> Refreshing…`;
  }
  status.style.display = "block";
  status.textContent = refresh ? "Refreshing…" : "Loading story…";

  try {
    const data = await fetch(`/api/story/${id}?refresh=${refresh}`).then((r) =>
      r.json()
    );
    if (!data.ok) {
      status.innerHTML = `<span class="error">Could not load this story.</span>`;
      return;
    }
    renderStory(data);
    status.style.display = "none";
    content.style.display = "block";
  } catch (e) {
    status.innerHTML = `<span class="error">Error: ${e.message}</span>`;
  } finally {
    btn.disabled = false;
    btn.innerHTML = "↻ Refresh comments & summary";
  }
}

function refreshStory() {
  loadStory(true);
}

function renderStory(data) {
  const s = data.story;
  document.getElementById("headline").textContent = s.title;

  const domain = domainOf(s.url);
  document.getElementById("meta").innerHTML = `
    <span>▲ ${s.points}</span>
    <span class="dot">💬 ${s.num_comments}</span>
    ${s.author ? `<span class="dot">${escapeHtml(s.author)}</span>` : ""}
    ${s.created_at ? `<span class="dot">${timeAgo(s.created_at)}</span>` : ""}
    ${domain ? `<span class="dot">${escapeHtml(domain)}</span>` : ""}
  `;

  // Article summary (top of page)
  const artEl = document.getElementById("article-summary");
  const art = data.article_summary;
  if (art && art.ok) {
    artEl.textContent = art.full || art.short || "(no summary)";
    artEl.className = "body";
  } else {
    artEl.textContent = fallbackText(art ? art.reason : "ai_error");
    artEl.className = "body note";
  }

  // Discussion summary
  const discEl = document.getElementById("discussion-summary");
  const disc = data.discussion_summary;
  if (disc && disc.ok) {
    discEl.textContent = disc.summary;
    discEl.className = "body";
  } else {
    discEl.textContent = fallbackText(disc ? disc.reason : "ai_error");
    discEl.className = "body note";
  }

  // Links
  const articleLink = document.getElementById("article-link");
  if (s.url) {
    articleLink.href = s.url;
    articleLink.style.display = "inline";
  } else {
    articleLink.style.display = "none";
  }
  document.getElementById("hn-link").href = s.hn_url;

  // Story text
  const storyText = document.getElementById("story-text");
  storyText.textContent = s.story_text
    ? s.story_text
    : "This is a link post — open the article above to read it.";

  // Comments
  const commentsEl = document.getElementById("comments");
  commentsEl.innerHTML = "";
  if (!data.comments || data.comments.length === 0) {
    commentsEl.innerHTML = `<div class="comment">No comments yet.</div>`;
  } else {
    data.comments.forEach((c) => {
      const div = document.createElement("div");
      div.className = "comment";
      div.textContent = c;
      commentsEl.appendChild(div);
    });
  }
}

// ================================================================
function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str == null ? "" : String(str);
  return div.innerHTML;
}
