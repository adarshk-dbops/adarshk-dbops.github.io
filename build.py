"""Build the public blog from reviewed Markdown into an isolated _site directory."""
from __future__ import annotations

import html
import json
import math
import re
import shutil
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "_site"
BASE_URL = "https://adarshk-dbops.github.io"
SITE_TITLE = "Adarsh Kumar | Cloud, DevOps and Database Engineering"
PROFILE = "https://github.com/adarshk-dbops"
SOURCE = "https://github.com/adarshk-dbops/adarshk-dbops.github.io"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def shell(title: str, description: str, url: str, body: str, article: bool = False) -> str:
    kind = "article" if article else "website"
    return f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{esc(description)}">
  <meta name="author" content="Adarsh Kumar">
  <meta name="color-scheme" content="light">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; object-src 'none'">
  <meta name="referrer" content="strict-origin-when-cross-origin">
  <meta property="og:type" content="{kind}">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(url)}">
  <meta property="og:site_name" content="{esc(SITE_TITLE)}">
  <meta name="twitter:card" content="summary">
  <link rel="canonical" href="{esc(url)}">
  <link rel="alternate" type="application/atom+xml" title="Adarsh Kumar engineering notes" href="/feed.xml">
  <link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/assets/style.css">
  <script src="/assets/site.js" defer></script>
  <title>{esc(title)}</title>
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  <header class="site-header">
    <div class="header-inner">
      <a class="brand" href="/" aria-label="Adarsh Kumar home"><span class="monogram" aria-hidden="true">AK</span><span>Adarsh Kumar<span class="brand-detail">Cloud · DevOps · IaC</span></span></a>
      <nav aria-label="Main navigation"><a href="/#articles">Articles</a><a href="{PROFILE}">GitHub <span aria-hidden="true">↗</span></a></nav>
    </div>
  </header>
  {body}
  <footer class="site-footer"><div class="footer-inner"><p>© 2026 Adarsh Kumar<span>Learning, building, and sharing practical engineering.</span></p><div><a href="/feed.xml">RSS / Atom</a><a href="{SOURCE}">Site source</a></div></div></footer>
</body>
</html>
'''


def render_article(source: str) -> tuple[str, list[tuple[str, str, int]]]:
    # A page-level h1 and author line are rendered from metadata, not repeated in the body.
    lines = source.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    lines = [line for line in lines if line.strip() != "**By Adarsh Kumar**"]
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False}).enable("table")
    tokens = md.parse("\n".join(lines))
    toc: list[tuple[str, str, int]] = []
    slugs: dict[str, int] = {}
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            text = tokens[i + 1].content
            slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
            slugs[slug] = slugs.get(slug, 0) + 1
            anchor = slug if slugs[slug] == 1 else f"{slug}-{slugs[slug]}"
            token.attrSet("id", anchor)
            toc.append((anchor, text, int(token.tag[1])))
    original_fence = md.renderer.rules["fence"]

    def fence(items, idx, options, env):
        token = items[idx]
        if token.info.strip() == "mermaid":
            return '''<figure class="architecture"><img class="diagram-full" src="/assets/architecture.svg" width="760" height="1070" loading="lazy" alt="A pull request passes CI before a reviewed merge, production approval, Terraform plan, policy checks, and saved-plan apply create the database. Private Object Storage holds state and locks. SQL clients connect separately using mTLS and an IP allowlist."><div class="diagram-mobile"><p class="diagram-label">Provisioning flow</p><ol><li>Developer pull request</li><li>CI validation and mocked tests</li><li>Reviewed merge to main</li><li>Production environment approval</li><li>Terraform plan</li><li>Always Free policy checks</li><li>Apply the saved plan</li><li>Autonomous Database 19c</li></ol><p><strong>Shared state</strong> Private Object Storage holds state and locks during plan and apply.</p><p><strong>Client connection</strong> SQL clients connect separately using a wallet, mTLS, and an IP allowlist.</p></div><figcaption>Provisioning and SQL access follow separate paths.</figcaption><details><summary>View the diagram source</summary><pre><code>''' + esc(token.content) + "</code></pre></details></figure>\n"
        return original_fence(items, idx, options, env)

    md.renderer.rules["fence"] = fence
    return md.renderer.render(tokens, md.options, {}), toc


def load_posts() -> list[dict]:
    posts = []
    for path in sorted((ROOT / "content/posts").glob("*.json")):
        meta = json.loads(path.read_text(encoding="utf-8"))
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", meta["slug"]):
            raise ValueError("Invalid article slug")
        published = date.fromisoformat(meta["date"])
        source = path.with_suffix(".md").read_text(encoding="utf-8")
        if re.search(r"ocid1\.[a-z]+\.|BEGIN (?:RSA )?PRIVATE KEY|(?:\d{1,3}\.){3}\d{1,3}", source):
            raise ValueError("Private infrastructure data must not be published")
        body, toc = render_article(source)
        posts.append({**meta, "source": source, "body": body, "toc": toc,
                      "path": f'/posts/{meta["slug"]}/',
                      "date_label": published.strftime("%d %B %Y"),
                      "minutes": max(1, math.ceil(len(source.split()) / 220))})
    return sorted(posts, key=lambda p: p["date"], reverse=True)


def tag_list(tags: list[str]) -> str:
    return '<ul class="tags" aria-label="Topics">' + "".join(f"<li>{esc(t)}</li>" for t in tags) + "</ul>"


def build() -> None:
    OUTPUT.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "assets", OUTPUT / "assets", dirs_exist_ok=True)
    posts = load_posts()
    cards = []
    for index, post in enumerate(posts):
        tags = tag_list(post["tags"])
        article_type = esc(post.get("article_type", "Project walkthrough"))
        resource_url = esc(post.get("resource_url", post["repository"]))
        resource_label = esc(post.get("resource_label", "Explore the project"))
        resource_heading = esc(post.get("resource_heading", "Plan your Recovery Service deployment"))
        resource_description = esc(post.get("resource_description", "Use the current Oracle documentation to validate your database release, region, networking and recovery requirements."))
        article_end = f'<div class="article-end"><p class="eyebrow">Continue exploring</p><h2>{resource_heading}</h2><p>{resource_description}</p><a class="button" href="{resource_url}">{resource_label} ↗</a></div>' if post.get("resource_url") else '<div class="article-end"><p class="eyebrow">Continue the conversation</p><h2>Build it and explore the decisions</h2><p>The project repository includes the Terraform modules, workflows, policy checks, and operational documentation discussed here.</p><a class="button" href="' + esc(post['repository']) + '">Open the project on GitHub ↗</a></div>'

        cards.append(f'''<article class="post-card"><div class="card-index" aria-hidden="true">{index + 1:02d}</div><div class="card-body"><p class="eyebrow">{article_type} <span>·</span> <time datetime="{post['date']}">{post['date_label']}</time></p><h3><a href="{post['path']}">{esc(post['title'])}</a></h3><p class="card-description">{esc(post['description'])}</p>{tags}<a class="text-link" href="{post['path']}">Read the article <span aria-hidden="true">→</span><span class="reading-time">{post['minutes']} min read</span></a></div></article>''')
        toc = '<ol>' + "".join(f'<li class="toc-level-{level}"><a href="#{anchor}">{esc(text)}</a></li>' for anchor, text, level in post["toc"] if level == 2) + '</ol>'
        body = f'''<main id="main" class="article-page">
<header class="article-header"><a class="back-link" href="/">← All articles</a><p class="eyebrow">{article_type}</p><h1>{esc(post['title'])}</h1><p class="article-deck">{esc(post['description'])}</p><div class="article-meta"><span class="author-avatar" aria-hidden="true">AK</span><span class="author-name">{esc(post['author'])}</span><span>·</span><time datetime="{post['date']}">{post['date_label']}</time><span>·</span><span>{post['minutes']} min read</span></div>{tags}</header>
<div class="article-layout"><aside class="article-sidebar"><nav aria-label="On this page"><h2>On this page</h2>{toc}<a class="sidebar-source" href="{resource_url}">{resource_label} ↗</a></nav></aside><article class="article-content" aria-label="Article text">{post['body']}{article_end}</article></div>
</main>'''
        dest = OUTPUT / "posts" / post["slug"]
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "index.html").write_text(shell(post["title"], post["description"], BASE_URL + post["path"], body, True), encoding="utf-8")
    home = '''<main id="main"><section class="hero page-width"><p class="eyebrow">Engineering blogs by Adarsh Kumar</p><h1>Cloud, DevOps and Database Engineering in Practice</h1><p class="hero-lead">Hands-on projects, architecture decisions, and lessons for cloud engineers, SREs, and infrastructure engineers.</p><div class="hero-links"><a class="button" href="#articles">Explore the articles <span aria-hidden="true">↓</span></a><a class="quiet-link" href="https://github.com/adarshk-dbops">View my GitHub ↗</a></div><div class="topic-line"><span>Cloud infrastructure</span><span>Automation</span><span>Reliable delivery</span></div></section><section id="articles" class="articles-section page-width"><div class="section-heading"><div><p class="eyebrow">The series</p><h2>Latest articles</h2></div><span class="article-count">''' + str(len(posts)) + ''' article''' + ("s" if len(posts) != 1 else "") + '''</span></div>''' + "".join(cards) + '''</section><section class="about-section page-width"><div><p class="eyebrow">About this blog</p><h2>Learn through working projects</h2></div><div><p>I have been developing my DevOps, Cloud and Database Engineering skills through ongoing learning, hands-on practice, and implementation across my projects.</p><p>This series shares the implementation choices, security controls, and operational tradeoffs behind that work, with ideas you can adapt to your own environment.</p></div></section></main>'''
    (OUTPUT / "index.html").write_text(shell(SITE_TITLE, "Practical Cloud, DevOps and Database Engineering projects by Adarsh Kumar.", BASE_URL + "/", home), encoding="utf-8")
    not_found = '<main id="main" class="not-found page-width"><p class="eyebrow">404</p><h1>This page could not be found</h1><p>The address may have changed. Explore the published articles from the home page.</p><a class="button" href="/">Return to the blog →</a></main>'
    (OUTPUT / "404.html").write_text(shell("Page not found | Adarsh Kumar", "Return to the engineering blog.", BASE_URL + "/404.html", not_found), encoding="utf-8")
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for route in ["/"] + [p["path"] for p in posts]:
        ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = BASE_URL + route
    ET.ElementTree(sitemap).write(OUTPUT / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    feed = ET.Element("feed", xmlns="http://www.w3.org/2005/Atom")
    ET.SubElement(feed, "title").text = SITE_TITLE
    ET.SubElement(feed, "id").text = BASE_URL + "/"
    ET.SubElement(feed, "link", href=BASE_URL + "/")
    ET.SubElement(feed, "link", href=BASE_URL + "/feed.xml", rel="self")
    ET.SubElement(feed, "updated").text = posts[0]["date"] + "T00:00:00Z"
    for post in posts:
        item = ET.SubElement(feed, "entry")
        for name, value in [("title", post["title"]), ("id", BASE_URL + post["path"]), ("updated", post["date"] + "T00:00:00Z"), ("summary", post["description"])]:
            ET.SubElement(item, name).text = value
        ET.SubElement(item, "link", href=BASE_URL + post["path"])
        ET.SubElement(ET.SubElement(item, "author"), "name").text = post["author"]
    ET.ElementTree(feed).write(OUTPUT / "feed.xml", encoding="utf-8", xml_declaration=True)
    (OUTPUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n", encoding="utf-8")
    (OUTPUT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built {len(posts)} article(s) into {OUTPUT}")


if __name__ == "__main__":
    build()
