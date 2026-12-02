"""Evaluate batches of untrusted arXiv metadata with a shared profile."""

import hashlib
import json
from pathlib import Path

from .inference import evaluation_schema


ROOT = Path(__file__).resolve().parent.parent


class Evaluator:
    """Prepare the rubric and fingerprint scores by model and prompt."""

    def __init__(self, settings):
        self.settings = settings
        profile = (ROOT / "config/research_profile.md").read_text()
        rubric = "\n".join(f"{key}: {entry['rubric']}" for key, entry
                           in settings["discovery"].items())
        evaluate = (ROOT / "prompts/evaluate_paper.txt").read_text()
        self.system = f"{evaluate}\n{profile}\n## Discovery rubric\n{rubric}"
        signature = [self.system, settings["claude"]["model"],
                     evaluation_schema(["id"], settings["discovery"])]
        self.signature = hashlib.sha256(
            json.dumps(signature, sort_keys=True).encode()).hexdigest()

    def score(self, model, papers):
        identifiers = [paper["id"] for paper in papers]
        schema = evaluation_schema(identifiers, self.settings["discovery"])
        metadata = [{key: paper[key] for key in ("id", "title", "abstract")}
                    for paper in papers]
        return model.ask(self.system, metadata, schema)
