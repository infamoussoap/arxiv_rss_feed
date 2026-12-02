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
from .rank import rank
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


def process(state, args, config):
    evaluator = Evaluator(config)
    model = ClaudeModel(args.binary, config["claude"])
    size = config["claude"]["batch_size"]
    if type(size) is not int or size < 1:
        raise ValueError("Claude batch_size must be a positive integer")

    for day in state.pending():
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

        for offset in range(0, len(records), size):
            group = records[offset:offset + size]
            summaries = evaluator.summarize(model, group)
            for paper in group:
                paper["summary"] = summaries[paper["id"]]

        state.finish(day, records)
        checkpoint(args.state, f"Complete arXiv announcements {day}")
        print(f"{day}: selected {len(records)} recommendations", flush=True)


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
    parser.add_argument("command", choices=("capture", "publish"))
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

        process(state, args, config)
        today = datetime.now(ZoneInfo("America/New_York")).date()
        retention = max(30, config["retention_days"])
        cutoff = (today - timedelta(days=retention)).isoformat()
        archive_cutoff = today - timedelta(days=max(60, retention))
        state.archive(archive_cutoff.isoformat())
        checkpoint(args.state, "Archive older arXiv batches")
        entries = state.recommendations(cutoff)
        recent = today - timedelta(days=config["web_days"] - 1)
        write_site(args.output, entries, config["feed_url"],
                   recent.isoformat())


if __name__ == "__main__":
    main()
