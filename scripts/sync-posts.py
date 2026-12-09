#!/usr/bin/env python3
"""
Merge manual posts (manual-posts.json) with Faruq's Substack RSS feed
(https://alfaruqstories.substack.com/feed), sort newest-first, write posts.json,
feed.xml, and sitemap.xml, and generate real static HTML pages for:
  - /posts/index.html
  - /posts/<slug>/index.html (every post gets its own static page)
  - /photos/index.html
  - /profile/index.html
"""

import datetime
import email.utils
import html
import json
import pathlib
import re
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUBSTACK_FEED = "https://alfaruqstories.substack.com/feed"
SITE_URL = "https://alfaruqstories.github.io"

PHOTOS = [
    "/photos/ig-608844231.jpg",
    "/photos/ig-610768087.jpg",
    "/photos/ig-617527867.jpg",
    "/photos/ig-621600302.jpg",
    "/photos/ig-624514987.jpg",
    "/photos/ig-625129129.jpg",
    "/photos/ig-625210636.jpg",
    "/photos/ig-626762427.jpg",
    "/photos/ig-627550682.jpg",
    "/photos/ig-629176585.jpg",
    "/photos/ig-632844679.jpg",
    "/photos/ig-672967434.jpg",
]

PROFILE_PARAGRAPHS = [
    "Co-founder and Head of Product at Famasi Africa, building pharmacy infrastructure for Nigeria and emerging markets.",
    "I work across product, growth, operations, and AI product development to turn fragmented pharmacy workflows into usable software, networks, and tools.",
]


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower().strip()).strip("-")
    return s or "post"


def clean_substack_html(raw: str) -> str:
    """Keep clean essay prose, headings, quotes, lists, links, and images; drop Substack widget chrome."""
    s = raw
    for pat in [
        r"<script[\s\S]*?</script>",
        r"<style[\s\S]*?</style>",
        r"<form[\s\S]*?</form>",
        r"<button[\s\S]*?</button>",
        r'<div[^>]*class="[^"]*(?:subscription-widget|image-link-expand|button-wrapper)[^"]*"[\s\S]*?</div>',
    ]:
        s = re.sub(pat, "", s, flags=re.IGNORECASE)
    # Remove Substack's tiny inline icon SVGs inside image expand buttons if any remain
    s = re.sub(r'<div[^>]*class="[^"]*restack-image[^"]*"[\s\S]*?</div>', "", s, flags=re.IGNORECASE)
    return s.strip()


def html_to_plain_excerpt(raw_html: str, limit: int = 240) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw_html)
    txt = html.unescape(re.sub(r"\s+", " ", txt)).strip()
    if len(txt) <= limit:
        return txt
    return txt[:limit].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def format_display_date(iso_date: str) -> str:
    try:
        dt = datetime.datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        return dt.strftime("%-d %b %Y")
    except Exception:
        return iso_date[:10]


def fetch_substack_posts() -> list[dict]:
    req = urllib.request.Request(SUBSTACK_FEED, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=20).read()
    root = ET.fromstring(data)
    posts = []
    for item in root.findall(".//item"):
        title = html.unescape((item.findtext("title") or "").strip())
        link = (item.findtext("link") or "").strip()
        pub_raw = (item.findtext("pubDate") or "").strip()
        content_html = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or item.findtext("description") or ""

        iso_date = "1970-01-01T00:00:00Z"
        if pub_raw:
            try:
                dt = email.utils.parsedate_to_datetime(pub_raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=datetime.timezone.utc)
                iso_date = dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                pass

        slug_match = re.search(r"/p/([^/?#]+)", link)
        slug = slug_match.group(1) if slug_match else slugify(title)
        cleaned = clean_substack_html(content_html)
        posts.append({
            "title": title,
            "slug": slug,
            "publishedAt": iso_date,
            "displayDate": format_display_date(iso_date),
            "source": "substack",
            "url": f"/posts/{slug}/",
            "externalUrl": link,
            "excerpt": html_to_plain_excerpt(cleaned),
            "bodyHtml": cleaned,
            "body": html_to_plain_excerpt(cleaned, limit=12000),
        })
    return posts


def load_manual_posts() -> list[dict]:
    path = ROOT / "manual-posts.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for item in raw:
        title = item["title"].strip()
        slug = item.get("slug") or slugify(title)
        pub = item.get("publishedAt") or "2026-01-01T00:00:00Z"
        if len(pub) == 10:
            pub = pub + "T00:00:00Z"
        body = item.get("body") or ""
        body_html = item.get("bodyHtml") or "".join(
            f"<p>{html.escape(p.strip()).replace(chr(10), '<br>')}</p>"
            for p in re.split(r"\n\s*\n", body.strip()) if p.strip()
        )
        out.append({
            "title": title,
            "slug": slug,
            "publishedAt": pub,
            "displayDate": format_display_date(pub),
            "source": "manual",
            "url": f"/posts/{slug}/",
            "externalUrl": item.get("externalUrl") or "",
            "excerpt": html_to_plain_excerpt(body_html),
            "bodyHtml": body_html,
            "body": body or html_to_plain_excerpt(body_html, limit=12000),
        })
    return out


def merge_posts(manual: list[dict], substack: list[dict]) -> list[dict]:
    by_slug: dict[str, dict] = {}
    for p in substack:
        by_slug[p["slug"]] = p
    for p in manual:
        by_slug[p["slug"]] = p
    merged = list(by_slug.values())
    merged.sort(key=lambda p: p["publishedAt"], reverse=True)
    return merged


SOCIAL_ICONS_HTML = """
        <a href="https://github.com/alfaruqstories" aria-label="GitHub" title="GitHub">
          <svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>
        </a>
        <a href="https://x.com/alfaruqstories" aria-label="X" title="X">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor"><path d="M18.9 1.15h3.68l-8.04 9.19L24 22.85h-7.41l-5.8-7.58-6.64 7.58H.47l8.6-9.83L0 1.15h7.6l5.24 6.93zm-1.29 19.5h2.04L6.49 3.24H4.3z"/></svg>
        </a>
        <a href="https://www.linkedin.com/in/umarfaruqakinwunmi" aria-label="LinkedIn" title="LinkedIn">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor"><path d="M20.45 20.45h-3.56v-5.57c0-1.33-.02-3.04-1.85-3.04-1.85 0-2.13 1.45-2.13 2.94v5.67H9.35V9h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46zM5.34 7.43a2.06 2.06 0 1 1 0-4.12 2.06 2.06 0 0 1 0 4.12zM7.12 20.45H3.55V9h3.57zM22.22 0H1.77C.79 0 0 .77 0 1.72v20.55C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.72C24 .77 23.2 0 22.22 0z"/></svg>
        </a>
        <a href="https://instagram.com/theunpublishedgallery" aria-label="Instagram" title="Instagram">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor"><path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zm0-2.163c-3.259 0-3.667.014-4.947.072-4.358.2-6.78 2.618-6.98 6.98-.059 1.281-.073 1.689-.073 4.948 0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98 1.281.058 1.689.072 4.948.072 3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98-1.281-.059-1.69-.073-4.949-.073zm0 5.838c-3.403 0-6.162 2.759-6.162 6.162s2.759 6.163 6.162 6.163 6.162-2.759 6.162-6.163c0-3.403-2.759-6.162-6.162-6.162zm0 10.162c-2.209 0-4-1.79-4-4 0-2.209 1.791-4 4-4s4 1.791 4 4c0 2.21-1.791 4-4 4zm6.406-11.845c-.796 0-1.441.645-1.441 1.44s.645 1.44 1.441 1.44c.795 0 1.439-.645 1.439-1.44s-.644-1.44-1.439-1.44z"/></svg>
        </a>
        <a href="https://calendar.app.google/BHj7XMbX437S3hRb7" aria-label="Book a chat" title="Book a chat">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M7 2.5h2v2h6v-2h2v2h2.25A2.75 2.75 0 0 1 22 7.25v11A2.75 2.75 0 0 1 19.25 21H4.75A2.75 2.75 0 0 1 2 18.25v-11A2.75 2.75 0 0 1 4.75 4.5H7v-2Zm-2.25 4A.75.75 0 0 0 4 7.25V9h16V7.25a.75.75 0 0 0-.75-.75H18v1h-2v-1H9v1H7v-1H4.75ZM20 11H4v7.25c0 .414.336.75.75.75h14.5a.75.75 0 0 0 .75-.75V11Z"/></svg>
        </a>
"""


def render_shell(
    title: str,
    description: str,
    canonical_path: str,
    active_section: str,
    posts: list[dict],
    body_html: str,
    active_post_slug: str = "",
    extra_css: str = "",
    extra_js: str = "",
) -> str:
    posts_sub = ""
    if posts:
        links = []
        for p in posts:
            cls = ' class="is-current"' if p["slug"] == active_post_slug else ""
            links.append(f'<a href="{p["url"]}"{cls}>{html.escape(p["title"])}</a>')
        posts_sub = f'<div class="side__sub">{"".join(links)}</div>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}" />
<link rel="canonical" href="{SITE_URL}{canonical_path}" />
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='12' fill='%23111111'/%3E%3Ctext x='32' y='45' font-family='Georgia,serif' font-size='38' fill='%23ffffff' text-anchor='middle'%3EF%3C/text%3E%3C/svg%3E" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700&family=Cormorant+Garamond:wght@600;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet" />
<style>
  :root {{
    --ground: #ffffff;
    --paper: #ffffff;
    --paper-strong: #f3f1ec;
    --ink: #111111;
    --ink-soft: rgba(17, 17, 17, 0.64);
    --ink-faint: rgba(17, 17, 17, 0.42);
    --line: rgba(17, 17, 17, 0.14);
    --font-sans: "Manrope", sans-serif;
    --font-display: "Cormorant Garamond", serif;
    --font-mono: "IBM Plex Mono", monospace;
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    font-family: var(--font-sans);
    color: var(--ink);
    background: var(--ground);
    line-height: 1.65;
    overflow-x: hidden;
    -webkit-font-smoothing: antialiased;
  }}
  a {{ color: inherit; }}
  .deck {{
    min-height: 100dvh;
    display: grid;
    grid-template-columns: 11.25rem minmax(0, 1fr);
    background: var(--ground);
  }}
  .side {{
    position: sticky;
    top: 0;
    height: 100dvh;
    padding: 2.4rem 1.6rem 2rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .side__top {{ display: grid; gap: 1.8rem; }}
  .side__home {{
    display: inline-block;
    font-family: var(--font-display);
    font-weight: 700;
    font-size: 2.2rem;
    line-height: 0.9;
    text-decoration: none;
    color: var(--ink);
    letter-spacing: -0.04em;
  }}
  .side__home:hover {{ opacity: 0.65; }}
  .side__nav {{ display: grid; gap: 0.1rem; }}
  .side__nav a {{
    display: block;
    padding: 0.42rem 0;
    text-decoration: none;
    color: var(--ink);
    font-size: 0.78rem;
  }}
  .side__nav a:hover {{ opacity: 0.65; }}
  .side__nav a.active {{ font-weight: 600; }}
  .side__sub {{
    padding-left: 0.75rem;
    border-left: 1px solid var(--line);
    margin: 0.1rem 0 0.45rem;
    display: grid;
    gap: 0.1rem;
  }}
  .side__sub a {{
    padding: 0.22rem 0;
    font-size: 0.73rem;
    color: var(--ink-soft);
    line-height: 1.35;
  }}
  .side__sub a.is-current {{
    color: var(--ink);
    font-weight: 600;
  }}
  .side__icons {{
    display: grid;
    grid-template-columns: repeat(4, min-content);
    gap: 0.55rem 0.7rem;
    padding: 0.2rem 0.1rem 0;
  }}
  .side__icons a {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: var(--ink);
    opacity: 0.75;
    transition: opacity 0.15s ease;
  }}
  .side__icons a:hover {{ opacity: 1; }}
  .burger {{ display: none; }}
  .scrim {{ display: none; }}
  .main {{
    min-width: 0;
    padding: 3.4rem clamp(1.5rem, 4vw, 3.5rem) 4.5rem;
  }}
  .content {{
    max-width: 44rem;
    margin: 0 auto;
  }}
  .content--wide {{
    max-width: 68rem;
  }}
  .page-title {{
    font-family: var(--font-sans);
    font-weight: 700;
    font-size: clamp(1.9rem, 3.6vw, 2.75rem);
    line-height: 1.1;
    letter-spacing: -0.03em;
    margin: 0 0 0.75rem;
  }}
  .page-meta {{
    font-family: var(--font-mono);
    font-size: 0.72rem;
    color: var(--ink-faint);
    letter-spacing: 0.04em;
    margin: 0 0 2.25rem;
  }}
  .post-list {{
    display: grid;
    gap: 0;
    border-top: 1px solid var(--line);
    margin-top: 1.5rem;
  }}
  .post-row {{
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 0.5rem 1.5rem;
    align-items: baseline;
    padding: 1.15rem 0;
    border-bottom: 1px solid var(--line);
    text-decoration: none;
  }}
  .post-row:hover .post-row__title {{ text-decoration: underline; text-underline-offset: 3px; }}
  .post-row__title {{ font-weight: 600; font-size: 1rem; color: var(--ink); }}
  .post-row__date {{
    font-family: var(--font-mono);
    font-size: 0.72rem;
    color: var(--ink-faint);
    white-space: nowrap;
  }}
  .post-row__excerpt {{
    grid-column: 1 / -1;
    font-size: 0.88rem;
    color: var(--ink-soft);
    margin: 0;
    line-height: 1.55;
  }}
  .prose {{
    font-size: 1.02rem;
    line-height: 1.75;
    color: var(--ink);
  }}
  .prose p {{ margin: 0 0 1.25rem; }}
  .prose h2, .prose h3, .prose h4 {{
    font-family: var(--font-sans);
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.25;
    margin: 2.2rem 0 0.75rem;
  }}
  .prose blockquote {{
    margin: 1.5rem 0;
    padding-left: 1.1rem;
    border-left: 2px solid var(--line);
    color: var(--ink-soft);
  }}
  .prose img {{
    display: block;
    max-width: 100%;
    height: auto;
    border-radius: 8px;
    margin: 1.5rem auto;
  }}
  .prose figure {{ margin: 1.5rem 0; }}
  .prose figcaption {{
    font-size: 0.8rem;
    color: var(--ink-faint);
    text-align: center;
    margin-top: 0.5rem;
  }}
  .prose a {{
    text-decoration: underline;
    text-underline-offset: 3px;
  }}
  .post-foot {{
    margin-top: 3rem;
    padding-top: 1.25rem;
    border-top: 1px solid var(--line);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.75rem;
    font-size: 0.82rem;
    color: var(--ink-faint);
  }}
  .post-foot a {{ color: var(--ink-soft); text-decoration: none; }}
  .post-foot a:hover {{ color: var(--ink); text-decoration: underline; text-underline-offset: 3px; }}
  {extra_css}
  @media (max-width: 900px) {{
    .deck {{ grid-template-columns: 1fr; }}
    .side {{
      position: fixed;
      top: 0; left: 0; bottom: 0;
      width: 14rem;
      background: var(--ground);
      border-right: 1px solid var(--line);
      z-index: 60;
      transform: translateX(-100%);
      transition: transform 0.22s ease;
    }}
    body.nav-open .side {{ transform: translateX(0); }}
    .burger {{
      display: inline-flex;
      align-items: center;
      gap: 0.5rem;
      border: 1px solid var(--line);
      background: var(--paper);
      color: var(--ink);
      border-radius: 999px;
      padding: 0.42rem 0.85rem;
      font-family: var(--font-mono);
      font-size: 0.7rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      cursor: pointer;
      margin-bottom: 1.5rem;
    }}
    .scrim {{
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(17, 17, 17, 0.3);
      z-index: 50;
    }}
    body.nav-open .scrim {{ display: block; }}
    .main {{ padding: 1.5rem 1.15rem 3.5rem; }}
  }}
</style>
</head>
<body>
<div class="deck">
  <aside class="side">
    <div class="side__top">
      <a class="side__home" href="/" aria-label="Home">F</a>
      <nav class="side__nav" aria-label="Site navigation">
        <a href="/"{' class="active"' if active_section == 'projects' else ''}>Projects</a>
        <a href="/posts/"{' class="active"' if active_section == 'posts' else ''}>Posts</a>
        {posts_sub}
        <a href="/photos/"{' class="active"' if active_section == 'photos' else ''}>Photos</a>
        <a href="/profile/"{' class="active"' if active_section == 'profile' else ''}>Profile</a>
      </nav>
      <div class="side__icons">
        {SOCIAL_ICONS_HTML}
      </div>
    </div>
    <div></div>
  </aside>
  <div class="scrim" aria-hidden="true"></div>
  <main class="main">
    <button type="button" class="burger" aria-label="Open menu">Menu</button>
    {body_html}
  </main>
</div>
<script>
(function () {{
  const burger = document.querySelector(".burger");
  const scrim = document.querySelector(".scrim");
  if (burger) burger.addEventListener("click", () => document.body.classList.toggle("nav-open"));
  if (scrim) scrim.addEventListener("click", () => document.body.classList.remove("nav-open"));
  document.addEventListener("keydown", e => {{ if (e.key === "Escape") document.body.classList.remove("nav-open"); }});
}})();
{extra_js}
</script>
</body>
</html>
"""


def write_pages(posts: list[dict]) -> None:
    # 1. /posts/index.html
    rows = []
    for p in posts:
        rows.append(
            f'<a class="post-row" href="{p["url"]}">'
            f'<span class="post-row__title">{html.escape(p["title"])}</span>'
            f'<span class="post-row__date">{html.escape(p["displayDate"])}</span>'
            f'<p class="post-row__excerpt">{html.escape(p["excerpt"])}</p>'
            f'</a>'
        )
    posts_index_body = f"""
    <div class="content">
      <h1 class="page-title">Posts</h1>
      <div class="post-list">{"".join(rows)}</div>
    </div>"""
    posts_dir = ROOT / "posts"
    posts_dir.mkdir(exist_ok=True)
    (posts_dir / "index.html").write_text(
        render_shell("Posts — Faruq", "Essays and writing by Faruq Akinwunmi.", "/posts/", "posts", posts, posts_index_body),
        encoding="utf-8",
    )

    # 2. /posts/<slug>/index.html
    for p in posts:
        post_dir = posts_dir / p["slug"]
        post_dir.mkdir(parents=True, exist_ok=True)
        orig_link = (
            f'<a href="{html.escape(p["externalUrl"])}" target="_blank" rel="noopener">Originally on Substack ↗</a>'
            if p.get("externalUrl") else ""
        )
        post_body = f"""
        <article class="content">
          <h1 class="page-title">{html.escape(p["title"])}</h1>
          <p class="page-meta">{html.escape(p["displayDate"])}</p>
          <div class="prose">{p["bodyHtml"]}</div>
          <footer class="post-foot">
            <a href="/posts/">← All posts</a>
            {orig_link}
          </footer>
        </article>"""
        (post_dir / "index.html").write_text(
            render_shell(
                f'{p["title"]} — Faruq',
                p["excerpt"],
                p["url"],
                "posts",
                posts,
                post_body,
                active_post_slug=p["slug"],
            ),
            encoding="utf-8",
        )

    # 3. /photos/index.html
    imgs = "".join(
        f'<img src="{u}" alt="Photo by Faruq" data-index="{i}" loading="lazy" />'
        for i, u in enumerate(PHOTOS)
    )
    photos_css = """
    .photos-grid { columns: 3; column-gap: 0.85rem; }
    .photos-grid img { display: block; width: 100%; height: auto; margin-bottom: 0.85rem; border-radius: 4px; background: var(--paper-strong); cursor: zoom-in; }
    .photos-grid img:hover { opacity: 0.92; }
    .lightbox { position: fixed; inset: 0; z-index: 200; background: rgba(10,10,10,0.92); display: none; align-items: center; justify-content: center; padding: 1.5rem; }
    .lightbox.open { display: flex; }
    .lightbox img { max-width: 88vw; max-height: 88vh; object-fit: contain; border-radius: 4px; }
    .lightbox__close { position: absolute; top: 1.2rem; right: 1.4rem; background: none; border: 0; color: #fff; font-family: var(--font-mono); font-size: 1.4rem; cursor: pointer; }
    .lightbox__nav { position: absolute; top: 50%; transform: translateY(-50%); background: none; border: 0; color: #fff; font-family: var(--font-mono); font-size: 2rem; cursor: pointer; padding: 0 1rem; opacity: 0.7; }
    .lightbox__prev { left: 1rem; } .lightbox__next { right: 1rem; }
    @media (max-width: 700px) { .photos-grid { columns: 2; column-gap: 0.6rem; } }
    """
    photos_js = f"""
    (function () {{
      const urls = {json.dumps(PHOTOS)};
      const lb = document.getElementById("lb");
      const lbImg = document.getElementById("lbImg");
      let idx = 0;
      const show = i => {{ idx = (i + urls.length) % urls.length; lbImg.src = urls[idx]; lb.classList.add("open"); }};
      document.querySelectorAll(".photos-grid img").forEach(img => img.addEventListener("click", () => show(+img.dataset.index)));
      document.getElementById("lbClose").addEventListener("click", () => lb.classList.remove("open"));
      document.getElementById("lbPrev").addEventListener("click", () => show(idx - 1));
      document.getElementById("lbNext").addEventListener("click", () => show(idx + 1));
      lb.addEventListener("click", e => {{ if (e.target === lb) lb.classList.remove("open"); }});
      document.addEventListener("keydown", e => {{
        if (!lb.classList.contains("open")) return;
        if (e.key === "Escape") lb.classList.remove("open");
        if (e.key === "ArrowLeft") show(idx - 1);
        if (e.key === "ArrowRight") show(idx + 1);
      }});
    }})();
    """
    photos_body = f"""
    <div class="content content--wide">
      <div class="photos-grid">{imgs}</div>
    </div>
    <div class="lightbox" id="lb">
      <button type="button" class="lightbox__close" id="lbClose" aria-label="Close">×</button>
      <button type="button" class="lightbox__nav lightbox__prev" id="lbPrev" aria-label="Previous">‹</button>
      <img id="lbImg" alt="" />
      <button type="button" class="lightbox__nav lightbox__next" id="lbNext" aria-label="Next">›</button>
    </div>"""
    photos_dir = ROOT / "photos"
    photos_dir.mkdir(exist_ok=True)
    (photos_dir / "index.html").write_text(
        render_shell("Photos — Faruq", "Photography by Faruq Akinwunmi.", "/photos/", "photos", posts, photos_body, extra_css=photos_css, extra_js=photos_js),
        encoding="utf-8",
    )

    # 4. /profile/index.html
    prof_ps = "".join(f"<p>{html.escape(p)}</p>" for p in PROFILE_PARAGRAPHS)
    profile_body = f"""
    <div class="content">
      <h1 class="page-title">Faruq Akinwunmi</h1>
      <div class="prose">{prof_ps}</div>
    </div>"""
    profile_dir = ROOT / "profile"
    profile_dir.mkdir(exist_ok=True)
    (profile_dir / "index.html").write_text(
        render_shell("Profile — Faruq", PROFILE_PARAGRAPHS[0], "/profile/", "profile", posts, profile_body),
        encoding="utf-8",
    )


def write_feeds_and_sitemap(posts: list[dict]) -> None:
    (ROOT / "posts.json").write_text(json.dumps(posts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # feed.xml
    rss_items = []
    for p in posts:
        try:
            dt = datetime.datetime.fromisoformat(p["publishedAt"].replace("Z", "+00:00"))
            pub_rfc = email.utils.format_datetime(dt)
        except Exception:
            pub_rfc = ""
        rss_items.append(
            f"  <item>\n"
            f"    <title>{html.escape(p['title'])}</title>\n"
            f"    <link>{SITE_URL}{p['url']}</link>\n"
            f"    <guid>{SITE_URL}{p['url']}</guid>\n"
            f"    <pubDate>{pub_rfc}</pubDate>\n"
            f"    <description>{html.escape(p['excerpt'])}</description>\n"
            f"  </item>"
        )
    (ROOT / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>\n'
        '  <title>Faruq</title>\n'
        f'  <link>{SITE_URL}/</link>\n'
        "  <description>Faruq's writing</description>\n"
        + "\n".join(rss_items)
        + "\n</channel></rss>\n",
        encoding="utf-8",
    )

    # sitemap.xml
    urls = [
        f"{SITE_URL}/",
        f"{SITE_URL}/takarda/",
        f"{SITE_URL}/posts/",
        f"{SITE_URL}/photos/",
        f"{SITE_URL}/profile/",
    ] + [f"{SITE_URL}{p['url']}" for p in posts]
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(f"  <url><loc>{u}</loc></url>" for u in urls)
        + "\n</urlset>\n",
        encoding="utf-8",
    )


def main() -> None:
    substack = fetch_substack_posts()
    manual = load_manual_posts()
    posts = merge_posts(manual, substack)
    write_feeds_and_sitemap(posts)
    write_pages(posts)
    print(f"Synced {len(posts)} post(s) ({len(substack)} Substack, {len(manual)} manual) and generated static pages.")


if __name__ == "__main__":
    main()
