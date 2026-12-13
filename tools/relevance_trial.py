"""Compare two relevance rubrics on an isolated historical sample."""

import json
import sqlite3
import sys
from pathlib import Path

from src.evaluate import Evaluator
from src.inference import ClaudeModel
from src.main import source_hash


SAMPLE = (
    ("2612.10874", "Billiard boundary sampler"),
    ("2612.11298", "Constrained Langevin sampler"),
    ("2612.05980", "Spatially varying Whittle–Matérn fields"),
    ("2612.10966", "Cross-validation for extreme value models"),
    ("2612.03448", "Spatially adaptive sparse-grid approximation"),
    ("2612.10467", "Astronomy application"),
    ("2612.14834", "Spanning-tree polytope complexity"),
    ("2612.00732", "Soccer shot outcomes"),
)

folder = Path(sys.argv[1])
settings = json.loads(Path("config/settings.json").read_text())
evaluator = Evaluator(settings)
new_prompt = Path("prompts/evaluate_paper.txt").read_text()
prior_prompt = (folder / "old_prompt.txt").read_text()
revised_system = evaluator.system
prior_system = prior_prompt + revised_system.removeprefix(new_prompt)
model = ClaudeModel("claude", settings["claude"])
papers, historical = [], {}
with sqlite3.connect(folder / "state.db") as database:
    for identifier, _ in SAMPLE:
        row = database.execute(
            "SELECT paper FROM papers WHERE id=? ORDER BY day LIMIT 1",
            (identifier,)).fetchone()
        paper = json.loads(row[0])
        papers.append(paper)
        score = database.execute("""
            SELECT assessment FROM evaluations WHERE id=? AND source=?
            ORDER BY rowid DESC LIMIT 1
        """, (identifier, source_hash(paper))).fetchone()
        historical[identifier] = json.loads(score[0])["scores"]["relevance"]

trials = []
for system, inputs in ((prior_system, papers), (revised_system, papers),
                       (prior_system, papers[::-1]),
                       (revised_system, papers[::-1])):
    evaluator.system = system
    scores = evaluator.score(model, inputs)
    trials.append({row["id"]: row["scores"]["relevance"] for row in scores})

for identifier, title in SAMPLE:
    old, new, old_second, new_second = (scores[identifier] for scores in trials)
    print(f"{identifier} {title} | saved {historical[identifier]} | "
          f"old {old},{old_second} | revised {new},{new_second}", flush=True)

for scores in trials[1::2]:
    assert all(scores[key] >= 7 for key, _ in SAMPLE[:4])
    assert all(scores[key] < 7 for key, _ in SAMPLE[4:7])
