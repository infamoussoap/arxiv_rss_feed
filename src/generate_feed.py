"""Render RSS 2.0 and a small, static GitHub Pages index."""

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from html import escape


ATOM = "http://www.w3.org/2005/Atom"
CONTENT = "http://purl.org/rss/1.0/modules/content/"
ET.register_namespace("atom", ATOM)
ET.register_namespace("content", CONTENT)


def item_html(entry):
    authors = escape(", ".join(entry["authors"]))
    categories = escape(", ".join(entry["categories"]))
    label = escape(entry["label"])
    explanation = escape(entry["explanation"])
    abstract = escape(entry["abstract"]).replace("\n", "<br>\n")
    return (f"<p><strong>Authors</strong> {authors}</p>"
            f"<p><strong>Category</strong> {categories}</p>"
            f"<p><strong>Recommendation type</strong> {label}</p>"
            f"<h3>Why suggested</h3><p>{explanation}</p>"
            f"<h3>Abstract</h3><p>{abstract}</p>")


def write_site(directory, entries, feed_url):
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

    latest = []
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

        if entry["day"] == entries[0]["day"]:
            url, title = escape(entry["url"]), escape(entry["title"])
            latest.append(f'<article><h2><a href="{url}">{title}</a></h2>'
                          f"{content}</article>")

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "feed.xml"
    ET.indent(rss)
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)
    parsed = ET.parse(path)
    ids = [item.findtext("guid") for item in parsed.findall("channel/item")]
    if len(ids) != len(entries) or len(set(ids)) != len(ids) or None in ids:
        raise ValueError("Feed contains missing or duplicate GUIDs")

    day = f" for {entries[0]['day']}" if entries else ""
    listing = "\n".join(latest) or "<p>No recommendations yet.</p>"
    index = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Personalised arXiv recommendations</title>
<link rel="alternate" href="feed.xml" type="application/rss+xml">
</head>
<body>
<main>
<h1>Personalised arXiv recommendations</h1>
<p><a href="feed.xml">Subscribe via RSS</a></p>
<p>Last successful update <time datetime="{now.isoformat()}">
{now:%Y-%m-%d %H:%M UTC}</time></p>
<h2>Latest recommendations{day}</h2>
{listing}
</main>
</body>
</html>
"""
    (directory / "index.html").write_text(index, encoding="utf-8")
