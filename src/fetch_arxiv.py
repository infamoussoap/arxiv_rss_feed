"""Read official RSS announcements and preserve descriptive metadata."""

import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ARXIV = "{http://arxiv.org/schemas/atom}"
DC = "{http://purl.org/dc/elements/1.1/}"
ID = re.compile(r"((?:\d{4}\.\d{4,5}|[\w.-]+/\d{7}))(v\d+)?")
HEADER = re.compile(
    r"\A\s*arXiv:\S+\s+Announce Type:\s*[^\n]+\n\s*Abstract: ?")


def _download(categories):
    url = "https://rss.arxiv.org/rss/" + "+".join(categories)
    print(f"Fetching {url}", flush=True)
    request = Request(url, headers={"User-Agent": "arxiv-rss-feed/1.0"})

    for attempt in range(4):
        try:
            with urlopen(request, timeout=45) as response:
                return response.read()
        except (URLError, TimeoutError) as exc:
            if isinstance(exc, HTTPError) and exc.code not in {
                408, 429, 500, 502, 503, 504,
            }:
                raise
            if attempt == 3:
                raise

            headers = getattr(exc, "headers", None) or {}
            retry = headers.get("Retry-After", "")
            if retry and not retry.isdigit():
                retry = str(max(0, int(parsedate_to_datetime(retry).timestamp()
                                       - time.time())))
            delay = max(4 * 2 ** attempt, int(retry or 0))
            if delay > 120:
                raise RuntimeError("arXiv requested a longer retry delay")
            print(f"arXiv request failed ({exc}), retrying in {delay}s",
                  flush=True)
            time.sleep(delay)


def download(categories):
    snapshot = _download(categories)
    count = len(ET.fromstring(snapshot).findall("channel/item"))
    if count < 2000:
        return [snapshot]

    # The official combined feed can return at most 2,000 results.
    snapshots = []
    for category in categories:
        time.sleep(3.2)
        snapshot = _download([category])
        if len(ET.fromstring(snapshot).findall("channel/item")) >= 2000:
            raise RuntimeError(f"arXiv RSS limit reached for {category}")
        snapshots.append(snapshot)

    return snapshots


def parse_feed(xml):
    """Extract eligible papers and observed batch dates from an RSS snapshot.

    Parameters
    ----------
    xml : bytes
        Complete official combined or individual arXiv RSS document.

    Returns
    -------
    papers : list of dict
        One paper per canonical identifier and announcement date.
    dates : set of str
        ISO dates observed in entries or the channel of an empty snapshot.
    """
    channel = ET.fromstring(xml).find("channel")
    if channel is None:
        raise ValueError("Expected an RSS channel")

    papers = {}
    dates = set()
    items = channel.findall("item")
    for item in items:
        published = item.findtext("pubDate") or channel.findtext("pubDate")
        day = parsedate_to_datetime(published).date().isoformat()
        dates.add(day)
        kind = item.findtext(f"{ARXIV}announce_type")
        if kind not in {"new", "cross", "replace", "replace-cross"}:
            raise ValueError(f"Unrecognised arXiv announcement type: {kind}")
        if kind not in {"new", "cross"}:
            continue

        guid = item.findtext("guid", "").removeprefix("oai:arXiv.org:")
        link_id = item.findtext("link", "").split("/abs/")[-1]
        match = ID.fullmatch(guid) or ID.fullmatch(link_id)
        if not match:
            raise ValueError(f"Unrecognised arXiv identifier: {guid!r}")
        identifier, version = match.groups()
        abstract, count = HEADER.subn("", item.findtext("description", ""))
        # arXiv typically puts the complete comma-separated list in one tag.
        authors = [author.text for author in item.findall(f"{DC}creator")]
        title = item.findtext("title")
        if not (title and authors and all(authors) and count and abstract):
            raise ValueError(f"Incomplete RSS metadata for {identifier}")

        key = day, identifier
        categories = [cat.text for cat in item.findall("category") if cat.text]
        if key in papers:
            prior = papers[key]
            categories = list(dict.fromkeys(prior["categories"] + categories))
            if prior["kind"] == "new" or kind == "cross":
                prior["categories"] = categories
                continue

        papers[key] = {
            "id": identifier, "version": version, "title": title,
            "authors": authors, "abstract": abstract,
            "categories": categories, "day": day, "announced": published,
            "kind": kind, "url": f"https://arxiv.org/abs/{identifier}",
        }

    if not items and channel.findtext("pubDate"):
        date = parsedate_to_datetime(channel.findtext("pubDate")).date()
        dates.add(date.isoformat())

    return list(papers.values()), dates
