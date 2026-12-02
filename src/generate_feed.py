"""Render RSS 2.0 and a small, static GitHub Pages index."""

import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from hashlib import sha256
from html import escape
from itertools import groupby
from pathlib import Path


ATOM = "http://www.w3.org/2005/Atom"
CONTENT = "http://purl.org/rss/1.0/modules/content/"
ET.register_namespace("atom", ATOM)
ET.register_namespace("content", CONTENT)


def item_html(entry):
    authors = escape(", ".join(entry["authors"]))
    categories = escape(", ".join(entry["categories"]))
    label = escape(entry["label"])
    abstract = escape(entry["abstract"]).replace("\n", "<br>\n")
    summary = escape(entry.get("summary", ""))
    summary_html = f"<h3>Summary</h3><p>{summary}</p>" if summary else ""
    return (f"<p><strong>Authors</strong> {authors}</p>"
            f"<p><strong>Category</strong> {categories}</p>"
            f"<p><strong>Recommendation type</strong> {label}</p>"
            f"{summary_html}"
            f"<h3>Abstract</h3><p>{abstract}</p>")


def paper_card(paper, browse=False, applications=()):
    link, title = escape(paper["url"]), escape(paper["title"])
    authors = escape(", ".join(paper["authors"]))
    categories = escape(", ".join(paper["categories"]))
    abstract = escape(paper["abstract"]).replace("\n", "<br>\n")
    summary = escape(paper.get("summary", ""))
    sentence = f'<p class="paper-summary">{summary}</p>' if summary else ""
    meta = escape(paper.get("label", ""))
    opening, badge, actions, tags = "<article>", "", "", ""

    if browse:
        day = paper["day"]
        identifier = escape(paper["id"])
        score = paper.get("score", -1)
        opening = (f'<article data-id="{identifier}" data-day="{day}" '
                   f'data-score="{score:.4f}" '
                   f'data-categories="{categories}">')
        stamp = date.fromisoformat(day).strftime("%-d %b %Y")
        meta = f'<time datetime="{day}">{stamp}</time>'
        relevance = paper.get("relevance", -1)
        if relevance >= 0:
            level = "low"
            if relevance >= 4:
                level = "medium"
            if relevance >= 7:
                level = "high"
            badge = (f'<span class="badge badge-{level}" '
                     f'aria-label="{level.title()} relevance, '
                     f'{score:.1f} weighted score">{level.title()}</span>')
        actions = ('<div class="paper-actions" hidden>'
                   '<button type="button" data-read>Mark read</button>'
                   '<button type="button" data-save>Save for later</button>'
                   '</div>')
        if applications:
            labels = "".join(f"<li>{escape(tag)}</li>" for tag in applications)
            tags = (f'<ul class="application-tags" aria-label="Applications">'
                    f'{labels}</ul>')

    return (f'{opening}<h3><a href="{link}">{title}</a>{badge}</h3>'
            f'<p class="authors">{authors}</p>'
            f'<p class="meta">{categories} · {meta}</p>{tags}{sentence}'
            f'<details><summary>Abstract</summary><p>{abstract}</p></details>'
            f'{actions}</article>')


def reading_list(entries):
    sections = []
    for day, papers in groupby(entries, key=lambda paper: paper["day"]):
        stamp = date.fromisoformat(day).strftime("%A, %d %B %Y")
        rows = "".join(paper_card(paper) for paper in papers)
        sections.append(f'<section><h2><time datetime="{day}">{stamp}</time>'
                        f'</h2>{rows}</section>')

    return "".join(sections) or "<p>No recommendations for this period.</p>"


def all_papers_list(papers, categories, applications, applications_only=False):
    shown = (paper for paper in papers
             if not applications_only or paper.get("applications"))
    grouped = sorted(shown, key=lambda paper: (
        paper.get("score", -1), paper["day"], paper["id"]), reverse=True)
    tagged = [paper.get("applications", ()) for paper in grouped]
    rows = "".join(paper_card(paper, browse=True, applications=tags)
                   for paper, tags in zip(grouped, tagged))
    counts = [sum(tag in tags for tags in tagged) for tag in applications]
    options = "".join(f'<option value="{escape(tag)}">'
                      f'{escape(tag)} ({count})</option>'
                      for tag, count in zip(applications, counts))
    total_tagged = sum(bool(tags) for tags in tagged)
    heading = "Applications from the last week" if applications_only else (
        "All papers from the last week")
    empty = ("No tagged papers for this period." if applications_only else
             "No papers fetched for this period.")
    all_option = '' if applications_only else (
        '<option value="">All papers</option>')
    view = "applications" if applications_only else "all"
    filters = []
    for category in categories:
        count = sum(category in paper["categories"] for paper in grouped)
        label = escape(category)
        filters.append(f'<label><input type="checkbox" value="{label}" '
                       f'data-category checked> {label} ({count})</label>')

    return f"""<section class="browse">
<h2>{heading}</h2>
<details class="saved-papers" hidden>
<summary>Saved for later <span data-saved-count></span></summary>
<p class="meta">Saved papers stay in this browser after they leave this list.</p>
<p data-saved-empty>No saved papers yet.</p>
<ul data-saved></ul>
</details>
<div class="browse-controls" hidden>
<label class="paper-search">Search papers
  <input type="search" data-search placeholder="Titles, authors, summaries">
</label>
<fieldset class="category-filters">
<legend>arXiv categories</legend>
{"".join(filters)}
</fieldset>
<label>Applications
  <select data-application>
    {all_option}
    <option value="*">Any application ({total_tagged})</option>
    {options}
  </select>
</label>
<label>Sort by
  <select data-sort>
    <option value="score">Relevance</option>
    <option value="date">Announcement date</option>
  </select>
</label>
<label><input type="checkbox" data-hide-read> Hide read</label>
<button type="button" data-reset>Reset filters</button>
<span data-count role="status"></span>
</div>
<p data-no-matches hidden>No papers match these filters.</p>
{'' if rows else f'<p>{empty}</p>'}
<div data-papers="{view}">{rows}</div>
</section>"""


def write_site(directory, entries, feed_url, recent_since=None, all_papers=(),
               categories=(), applications=None):
    now = datetime.now(timezone.utc)
    site_url = feed_url.rsplit("/", 1)[0] + "/"
    description = ("Personalised arXiv recommendations and mathematical "
                   "discovery picks.")
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Personalised arXiv recommendations"
    ET.SubElement(channel, "link").text = site_url
    ET.SubElement(channel, "description").text = description
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(now)
    ET.SubElement(channel, f"{{{ATOM}}}link", href=feed_url, rel="self",
                  type="application/rss+xml")

    for entry in entries:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = entry["title"]
        ET.SubElement(item, "link").text = entry["url"]
        guid = ET.SubElement(item, "guid", isPermaLink="true")
        guid.text = entry["url"]
        published = parsedate_to_datetime(entry["announced"])
        ET.SubElement(item, "pubDate").text = format_datetime(published)
        content = item_html(entry)
        ET.SubElement(item, "description").text = content
        ET.SubElement(item, f"{{{CONTENT}}}encoded").text = content
        for category in entry["categories"]:
            ET.SubElement(item, "category").text = category

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "feed.xml"
    ET.indent(rss)
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)
    parsed = ET.parse(path)
    ids = [item.findtext("guid") for item in parsed.findall("channel/item")]
    if len(ids) != len(entries) or len(set(ids)) != len(ids) or None in ids:
        raise ValueError("Feed contains missing or duplicate GUIDs")

    recent = [paper for paper in entries
              if not recent_since or paper["day"] >= recent_since]
    all_papers = list(all_papers)
    applications = applications or {}
    listing = all_papers_list(all_papers, categories, applications)
    tagged = all_papers_list(all_papers, categories, applications, True)
    pages = {
        "index.html": ("Shortlist", reading_list(recent)),
        "papers.html": ("All papers", listing),
        "applications.html": ("Applications", tagged),
        "archive.html": ("Archive", reading_list(entries)),
    }
    versions = {}
    for filename in ("reading.css", "reading.js"):
        asset = Path(__file__).with_name(filename).read_bytes()
        (directory / filename).write_bytes(asset)
        versions[filename] = sha256(asset).hexdigest()[:12]

    for filename, (title, listing) in pages.items():
        navigation = []
        for target, (name, _) in pages.items():
            current = ' aria-current="page"' if target == filename else ""
            navigation.append(f'<a href="{target}"{current}>{name}</a>')

        page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · arXiv Reading List</title>
<link rel="alternate" href="feed.xml" type="application/rss+xml">
<link rel="stylesheet" href="reading.css?v={versions['reading.css']}">
<script src="reading.js?v={versions['reading.js']}"></script>
</head>
<body>
<header>
<h1>arXiv Reading List</h1>
<nav aria-label="Reading list">
  {"".join(navigation)}
  <a href="feed.xml">RSS feed</a>
</nav>
<label class="theme-control" hidden>Theme
  <select data-theme-picker>
    <option value="system">System</option>
    <option value="light">Light</option>
    <option value="dark">Dark</option>
  </select>
</label>
</header>
<main aria-label="{title}">
{listing}
</main>
<footer>Updated <time datetime="{now.isoformat()}">
{now:%Y-%m-%d %H:%M UTC}</time></footer>
</body>
</html>
"""
        (directory / filename).write_text(page, encoding="utf-8")
