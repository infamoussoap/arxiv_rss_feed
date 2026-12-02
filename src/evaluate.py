"""Build prompts from the edited profile and evaluate untrusted metadata."""

import hashlib
import json
from pathlib import Path

from .inference import evaluation_schema


ROOT = Path(__file__).resolve().parent.parent


class Evaluator:
    """Use a shared prompt prefix across each inference pass."""

    def __init__(self, settings):
        self.settings = settings
        profile = (ROOT / "config/research_profile.md").read_text()
        rubric = "\n".join(f"{key}: {entry['rubric']}" for key, entry
                           in settings["discovery"].items())
        evaluate = (ROOT / "prompts/evaluate_paper.txt").read_text()
        self.system = f"{evaluate}\n{profile}\n## Discovery rubric\n{rubric}"
        inference = settings["inference"].copy()
        # Old configs included an unused display-explanation token budget.
        inference.setdefault("explanation_tokens", 160)
        signature = [self.system, settings["model"], settings["llama"],
                     inference,
                     evaluation_schema("identifier", settings["discovery"])]
        self.signature = hashlib.sha256(
            json.dumps(signature, sort_keys=True).encode()).hexdigest()

    def score(self, model, paper):
        identifier = paper["id"]
        schema = evaluation_schema(identifier, self.settings["discovery"])
        tokens = self.settings["inference"]["evaluation_tokens"]
        metadata = {key: paper[key] for key in ("id", "title", "abstract")}
        return model.ask(self.system, metadata, schema, tokens)
