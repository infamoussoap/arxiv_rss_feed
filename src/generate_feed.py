"""Render RSS 2.0 and a small, static GitHub Pages index."""

import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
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


def reading_list(entries):
    sections = []
    for day, papers in groupby(entries, key=lambda paper: paper["day"]):
        stamp = date.fromisoformat(day).strftime("%A, %d %B %Y")
        rows = []
        for paper in papers:
            link, title = escape(paper["url"]), escape(paper["title"])
            authors = escape(", ".join(paper["authors"]))
            categories = escape(", ".join(paper["categories"]))
            abstract = escape(paper["abstract"]).replace("\n", "<br>\n")
            label = escape(paper["label"])
            summary = escape(paper.get("summary", ""))
            summary_html = f"<p>{summary}</p>" if summary else ""
            rows.append(
                f'<article><h3><a href="{link}">{title}</a></h3>'
                f'<p class="authors">{authors}</p>'
                f'<p class="meta">{categories} · {label}</p>'
                f"{summary_html}"
                f"<details><summary>Abstract</summary>"
                f"<p>{abstract}</p></details></article>")

        sections.append(f'<section><h2><time datetime="{day}">{stamp}</time>'
                        f'</h2>{"".join(rows)}</section>')

    return "".join(sections) or "<p>No recommendations for this period.</p>"


def write_site(directory, entries, feed_url, recent_since=None):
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

    pages = (
        ("index.html", "Recent recommendations",
         [paper for paper in entries
          if not recent_since or paper["day"] >= recent_since]),
        ("archive.html", "Recommendation archive", entries),
    )
    for filename, title, papers in pages:
        listing = reading_list(papers)
        page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · arXiv Reading List</title>
<link rel="alternate" href="feed.xml" type="application/rss+xml">
<link rel="stylesheet" href="reading.css">
</head>
<body>
<header>
<h1>arXiv Reading List</h1>
<nav aria-label="Reading list">
  <a href="index.html">Recent</a>
  <a href="archive.html">Archive</a>
  <a href="feed.xml">RSS feed</a>
</nav>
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

    stylesheet = Path(__file__).with_name("reading.css")
    (directory / stylesheet.name).write_bytes(stylesheet.read_bytes())
