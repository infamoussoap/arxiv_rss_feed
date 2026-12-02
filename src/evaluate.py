"""Build prompts from the edited profile and evaluate untrusted metadata."""

import hashlib
import json
from pathlib import Path

from .inference import EXPLANATION, evaluation_schema, object_schema


ROOT = Path(__file__).resolve().parent.parent


class Evaluator:
    """Use a shared prompt prefix across each inference pass."""

    def __init__(self, settings):
        self.settings = settings
        profile = (ROOT / "config/research_profile.md").read_text()
        rubric = "\n".join(f"{key}: {entry['rubric']}" for key, entry
                           in settings["discovery"].items())
        evaluate = (ROOT / "prompts/evaluate_paper.txt").read_text()
        explain = (ROOT / "prompts/explain_recommendation.txt").read_text()
        self.system = f"{evaluate}\n{profile}\n## Discovery rubric\n{rubric}"
        self.explanation = f"{explain}\n{profile}"
        signature = [self.system, settings["model"], settings["llama"],
                     settings["inference"],
                     evaluation_schema("identifier", settings["discovery"])]
        self.signature = hashlib.sha256(
            json.dumps(signature, sort_keys=True).encode()).hexdigest()

    def score(self, model, paper):
        identifier = paper["id"]
        schema = evaluation_schema(identifier, self.settings["discovery"])
        tokens = self.settings["inference"]["evaluation_tokens"]
        metadata = {key: paper[key] for key in ("id", "title", "abstract")}
        return model.ask(self.system, metadata, schema, tokens)

    def explain(self, model, paper, assessment, slot):
        types = self.settings["discovery"]
        description = types[slot]["rubric"] if slot in types else (
            "A substantive contribution in the reader's research interests.")
        metadata = {
            "title": paper["title"], "abstract": paper["abstract"],
            "recommendation": types[slot]["label"] if slot in types
            else "Personalised recommendation",
            "rubric": description, "evidence": assessment["evidence"],
            "connection": assessment["connection"],
        }
        schema = object_schema({"explanation": EXPLANATION})
        tokens = self.settings["inference"]["explanation_tokens"]
        return model.ask(self.explanation, metadata, schema, tokens)[
            "explanation"]
