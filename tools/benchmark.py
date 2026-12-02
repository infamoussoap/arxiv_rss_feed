"""Measure fixed CPU slot configurations on stored arXiv metadata."""

import argparse
import copy
import json
import resource
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.evaluate import ROOT, Evaluator
from src.inference import LocalModel
from src.state import State


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--slots", type=int, required=True)
    parser.add_argument("--count", type=int, default=8)
    args = parser.parse_args()

    settings = json.loads((ROOT / "config/settings.json").read_text())
    inference = copy.deepcopy(settings["inference"])
    inference["slots"] = args.slots
    evaluator = Evaluator(settings)
    state = State(args.state)
    date = state.db.execute("SELECT min(day) FROM batches").fetchone()[0]
    batch = state.batch(date)
    state.close()
    if len(batch) < args.count:
        raise RuntimeError("Benchmark state has too few eligible records")
    stride = len(batch) // args.count
    papers = batch[::stride][:args.count]
    model = LocalModel(args.binary, args.model, inference, 8288,
                       Path(".cache") / f"bench-{args.slots}.log")
    started = time.monotonic()
    with model, ThreadPoolExecutor(max_workers=args.slots) as pool:
        start_evaluation = time.monotonic()
        results = list(pool.map(lambda paper: evaluator.score(model, paper),
                                papers))
        seconds = time.monotonic() - start_evaluation

    print(json.dumps({
        "slots": args.slots, "count": len(results),
        "ids": [result["id"] for result in results],
        "model_ready_seconds": model.load_seconds,
        "evaluation_wall_seconds": seconds,
        "wall_seconds_per_paper": seconds / len(results),
        "total_seconds": time.monotonic() - started,
        "peak_rss_linux_kib": resource.getrusage(
            resource.RUSAGE_CHILDREN).ru_maxrss,
        "calls": model.calls, "failed_attempts": model.failed,
    }, indent=2))


if __name__ == "__main__":
    main()
