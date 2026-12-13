"""Capture official arXiv announcements, rank them, and build the RSS site."""

import argparse
import hashlib
import json
import os
import subprocess
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .evaluate import ROOT, Evaluator
from .fetch_arxiv import download, parse_feed
from .generate_feed import write_site
from .inference import ClaudeModel
from .rank import rank, weighted
from .state import State


def checkpoint(path, message):
    if os.getenv("CHECKPOINT_GIT") != "1":
        return

    git = ["git", "-C", path.parent]
    files = [path.name]
    if (path.parent / "archive").exists():
        files.append("archive")
    subprocess.run(git + ["add", "--", *files], check=True)
    if subprocess.run(git + ["diff", "--cached", "--quiet"]).returncode:
        subprocess.run(git + ["commit", "-m", message], check=True)

    push = git + ["push", "origin", "HEAD:feed-state"]
    for attempt in range(3):
        if subprocess.run(push).returncode == 0:
            return
        time.sleep(4 * 2 ** attempt)

    raise RuntimeError("Could not push processing state")


def source_hash(paper):
    text = json.dumps([paper["title"], paper["abstract"]])
    return hashlib.sha256(text.encode()).hexdigest()


def describe_papers(state, path, model, evaluator, papers, size):
    missing = {True: [], False: []}
    for paper in papers:
        identifier = paper["id"]
        source = source_hash(paper)
        summary = state.summary(identifier, source)
        if summary is not None:
            paper["summary"] = summary

        tags = state.application_tags(identifier, evaluator.tag_signature,
                                      source) if evaluator.applications else []
        if summary is None or tags is None:
            missing[summary is None].append((paper, source))

    for summarize, pending in missing.items():
        for offset in range(0, len(pending), size):
            group = pending[offset:offset + size]
            replies = evaluator.describe(model, [paper for paper, _ in group],
                                         summarize)
            by_id = {reply["id"]: reply for reply in replies}
            summaries, tags = [], []
            for paper, source in group:
                identifier = paper["id"]
                reply = by_id[identifier]
                if summarize:
                    summary = " ".join(reply["summary"].split())
                    paper["summary"] = summary
                    summaries.append((identifier, source, summary))
                if evaluator.applications:
                    labels = list(dict.fromkeys(reply["applications"]))
                    tags.append((identifier, evaluator.tag_signature, source,
                                 labels))

            state.save_summaries(summaries)
            state.save_application_tags(tags)
            checkpoint(path, f"Checkpoint {len(group)} paper descriptions")
            print(f"Described {offset + len(group)}/{len(pending)} papers "
                  f"(with summaries: {summarize}).", flush=True)


def process(state, args, config, recent=None):
    evaluator = Evaluator(config)
    model = ClaudeModel(args.binary, config["claude"])
    size = config["claude"]["batch_size"]
    if type(size) is not int or size < 1:
        raise ValueError("Claude batch_size must be a positive integer")

    pending = set(state.pending())
    refresh = set(state.completed_since(recent)) if recent else set()
    if recent:
        previous = state.recommendations(recent)
        state.save_summaries([
            (paper["id"], source_hash(paper), paper["summary"])
            for paper in previous if paper.get("summary")
        ])

    for day in sorted(pending | refresh):
        papers = state.batch(day)
        assessments = {}
        missing = []
        for paper in papers:
            identifier = paper["id"]
            source = source_hash(paper)
            result = state.score(identifier, evaluator.signature, source)
            if result is None:
                missing.append((paper, source))
            else:
                assessments[identifier] = result

        if missing and day not in pending:
            continue

        print(f"{day}: {len(papers)} eligible, {len(missing)} to score.",
              flush=True)
        for offset in range(0, len(missing), size):
            group = missing[offset:offset + size]
            start = time.monotonic()
            scored = evaluator.score(model, [paper for paper, _ in group])
            elapsed = time.monotonic() - start
            by_id = {score["id"]: score for score in scored}
            rows = [(paper["id"], evaluator.signature, source,
                     by_id[paper["id"]], elapsed / len(group))
                    for paper, source in group]
            state.save_scores(rows)
            assessments.update(by_id)
            checkpoint(args.state, f"Checkpoint Claude scores for {day}")
            print(f"{day}: scored {len(assessments)}/{len(papers)} "
                  f"papers ({elapsed:.1f}s for {len(group)}).", flush=True)

        records = []
        by_id = {paper["id"]: paper for paper in papers}
        for identifier, slot in rank(assessments, config):
            label = "Personalised recommendation"
            if slot != "regular":
                label = "Discovery — " + config["discovery"][slot]["label"]

            records.append(dict(by_id[identifier], label=label, slot=slot))

        describe_papers(state, args.state, model, evaluator, records, size)
        if day in pending or records != state.choices_on(day):
            state.finish(day, records)
            checkpoint(args.state, f"Complete arXiv announcements {day}")
            print(f"{day}: selected {len(records)} recommendations",
                  flush=True)

    if recent is None:
        return []

    papers = state.recent_papers(recent)
    print(f"Building all-papers view with {len(papers)} papers.", flush=True)
    describe_papers(state, args.state, model, evaluator, papers, size)
    return papers


def add_cached_details(state, config, papers):
    evaluator = Evaluator(config)
    for paper in papers:
        identifier, source = paper["id"], source_hash(paper)
        summary = state.summary(identifier, source)
        if summary:
            paper["summary"] = summary

        tags = state.application_tags(identifier, evaluator.tag_signature,
                                      source)
        if tags is not None:
            paper["applications"] = tags

        assessment = state.score(identifier, evaluator.signature, source,
                                 allow_previous=True)
        if assessment:
            scores = assessment["scores"]
            paper["score"] = weighted(scores, config["regular_weights"])
            paper["relevance"] = scores["relevance"]


def capture(state, args, config):
    snapshots = [path.read_bytes() for path in args.source]
    if not snapshots:
        snapshots = download(config["categories"])
    snapshots.extend(path.read_bytes() for path in
                     sorted((ROOT / "recovery").glob("*.xml")))

    papers, dates = [], set()
    for snapshot in snapshots:
        found, observed = parse_feed(snapshot)
        papers.extend(found)
        dates.update(observed)

    state.ingest(papers, dates)
    observed = ", ".join(sorted(dates)) or "no dated batches"
    print(f"Captured {len(papers)} eligible papers for {observed}", flush=True)
    checkpoint(args.state, "Capture official arXiv announcements")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("capture", "publish", "render",
                                            "tag"))
    parser.add_argument("--source", action="append", type=Path, default=[])
    parser.add_argument("--state", type=Path, default=Path(".state/state.db"))
    parser.add_argument("--output", type=Path, default=Path("site"))
    parser.add_argument("--binary", default="claude")
    args = parser.parse_args()

    config = json.loads((ROOT / "config/settings.json").read_text())
    with closing(State(args.state)) as state:
        if args.command == "capture":
            capture(state, args, config)
            return

        today = datetime.now(ZoneInfo("America/New_York")).date()
        recent = today - timedelta(days=config["web_days"] - 1)
        recent_day = recent.isoformat()
        retention = max(30, config["retention_days"])
        cutoff = (today - timedelta(days=retention)).isoformat()
        if args.command in ("render", "tag"):
            papers = state.recent_papers(recent_day)
            if args.command == "tag":
                model = ClaudeModel(args.binary, config["claude"])
                describe_papers(state, args.state, model, Evaluator(config),
                                papers, config["claude"]["batch_size"])
        else:
            papers = process(state, args, config, recent_day)
            archive_cutoff = today - timedelta(days=max(60, retention))
            state.archive(archive_cutoff.isoformat())
            checkpoint(args.state, "Archive older arXiv batches")

        add_cached_details(state, config, papers)
        entries = state.recommendations(cutoff)
        write_site(args.output, entries, config["feed_url"],
                   recent_day, papers, config["categories"],
                   config.get("applications"))


if __name__ == "__main__":
    main()
