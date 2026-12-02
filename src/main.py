"""Capture arXiv snapshots, score pending batches and build the feed."""

import argparse
import hashlib
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .evaluate import ROOT, Evaluator
from .fetch_arxiv import download, parse_feed
from .generate_feed import write_site
from .inference import LocalModel
from .rank import rank
from .state import State


def checkpoint(path, message):
    if os.getenv("CHECKPOINT_GIT") != "1":
        return

    files = [path.name]
    if (path.parent / "archive").exists():
        files.append("archive")
    subprocess.run(["git", "-C", path.parent, "add", "--", *files],
                   check=True)
    command = ["git", "-C", path.parent, "diff", "--cached", "--quiet"]
    if subprocess.run(command, check=False).returncode:
        subprocess.run(["git", "-C", path.parent, "commit", "-m", message],
                       check=True)
    status = subprocess.run(
        ["git", "-C", path.parent, "rev-parse", "--verify", "HEAD"],
        capture_output=True, check=False)
    if status.returncode:
        return
    for attempt in range(3):
        command = ["git", "-C", path.parent, "push", "origin",
                   "HEAD:feed-state"]
        if subprocess.run(command, check=False).returncode == 0:
            return
        time.sleep(4 * 2 ** attempt)

    raise RuntimeError("Could not push processing state")


def source_hash(paper):
    text = json.dumps([paper["title"], paper["abstract"]])
    return hashlib.sha256(text.encode()).hexdigest()


def evaluate_batch(model, evaluator, missing, assessments, elapsed,
                   state, path, day, config):
    def evaluate(paper):
        start = time.monotonic()
        result = evaluator.score(model, paper)
        return result, time.monotonic() - start

    slots = config["inference"].get("slots", 1)
    with ThreadPoolExecutor(max_workers=slots) as pool:
        # Submit just one wave so an error cannot queue the entire day.
        for offset in range(0, len(missing), slots):
            wave = missing[offset:offset + slots]
            tasks = [pool.submit(evaluate, paper) for paper, _ in wave]
            error = None
            for (paper, source), task in zip(wave, tasks):
                try:
                    result, seconds = task.result()
                except Exception as exc:
                    error = exc
                    continue

                identifier = paper["id"]
                state.save_score(identifier, evaluator.signature, source,
                                 result, seconds)
                elapsed.append(seconds)
                assessments[identifier] = result
                print(f"{day}: {identifier} evaluated in {seconds:.2f}s",
                      flush=True)
                if len(elapsed) % 12 == 0:
                    checkpoint(path, f"Checkpoint evaluations {day}")

            if error:
                raise error


def process(state, args, config):
    evaluator = Evaluator(config)
    model = LocalModel(args.binary, args.model, config["inference"],
                       args.port, args.log)
    elapsed = []
    started = time.monotonic()
    with ExitStack() as stack:
        for day in state.pending():
            papers = state.batch(day)
            print(f"{day}: {len(papers)} eligible papers", flush=True)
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

            if missing:
                if model.process is None:
                    stack.enter_context(model)
                    print(f"Model ready in {model.load_seconds:.2f}s",
                          flush=True)
                evaluate_batch(model, evaluator, missing, assessments,
                               elapsed, state, args.state, day, config)

            records = []
            by_id = {paper["id"]: paper for paper in papers}
            for identifier, slot in rank(assessments, config):
                if model.process is None:
                    stack.enter_context(model)
                paper = by_id[identifier]
                explanation = evaluator.explain(model, paper,
                                                assessments[identifier], slot)
                label = "Personalised recommendation"
                if slot != "regular":
                    label = "Discovery — " + config["discovery"][slot]["label"]

                records.append(dict(paper, label=label, slot=slot,
                                    explanation=explanation))

            state.finish(day, records)
            checkpoint(args.state, f"Complete arXiv announcements {day}")
            print(f"{day}: selected {len(records)} recommendations",
                  flush=True)

    if elapsed:
        print(f"Evaluated {len(elapsed)} new papers. Mean "
              f"{sum(elapsed) / len(elapsed):.2f}s request latency per paper.",
              flush=True)
        print(f"Full processing wall time: "
              f"{time.monotonic() - started:.2f}s", flush=True)
    if model.calls:
        print(f"LLM attempts: {model.calls}. Failed: {model.failed}.",
              flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("capture", "pending", "publish"))
    parser.add_argument("--source", action="append", type=Path, default=[])
    parser.add_argument("--state", type=Path, default=Path(".state/state.db"))
    parser.add_argument("--output", type=Path, default=Path("site"))
    parser.add_argument("--binary", default="llama-server")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--log", type=Path, default=Path(".cache/llama.log"))
    parser.add_argument("--port", type=int, default=8286)
    args = parser.parse_args()

    config = json.loads((ROOT / "config/settings.json").read_text())
    with closing(State(args.state)) as state:
        if args.command == "capture":
            snapshots = [path.read_bytes() for path in args.source]
            if not snapshots:
                snapshots = download(config["categories"])
            recovered = ROOT / "recovery"
            snapshots.extend(path.read_bytes() for path in
                             sorted(recovered.glob("*.xml")))
            papers, dates = [], set()
            for snapshot in snapshots:
                found, observed = parse_feed(snapshot)
                papers.extend(found)
                dates.update(observed)

            state.ingest(papers, dates)
            print(f"Captured {len(papers)} eligible announcements across "
                  f"{', '.join(sorted(dates)) or 'no dated batches'}", flush=True)
            checkpoint(args.state, "Capture official arXiv announcements")
        elif args.command == "pending":
            print("true" if any(state.batch(day) for day in state.pending())
                  else "false")
        else:
            try:
                process(state, args, config)
            finally:
                checkpoint(args.state, "Save interrupted arXiv evaluations")

            today = datetime.now(ZoneInfo("America/New_York")).date()
            retention = max(30, config["retention_days"])
            cutoff = (today - timedelta(days=retention)).isoformat()
            archive_cutoff = (today - timedelta(days=max(60, retention)))
            state.archive(archive_cutoff.isoformat())
            checkpoint(args.state, "Archive older arXiv batches")
            entries = state.recommendations(cutoff)
            write_site(args.output, entries, config["feed_url"])


if __name__ == "__main__":
    main()
