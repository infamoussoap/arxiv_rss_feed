"""Evaluate batches of untrusted arXiv metadata with a shared profile."""

import hashlib
import json
from pathlib import Path

from .inference import evaluation_schema, paper_batch_schema


ROOT = Path(__file__).resolve().parent.parent


def paper_metadata(papers):
    return [{key: paper[key] for key in ("id", "title", "abstract")}
            for paper in papers]


class Evaluator:
    """Prepare the rubric and fingerprint scores by model and prompt."""

    def __init__(self, settings):
        self.settings = settings
        profile = (ROOT / "config/research_profile.md").read_text()
        rubric = "\n".join(f"{key}: {entry['rubric']}" for key, entry
                           in settings["discovery"].items())
        prompts = ROOT / "prompts"
        evaluate = (prompts / "evaluate_paper.txt").read_text()
        self.system = f"{evaluate}\n{profile}\n## Discovery rubric\n{rubric}"
        self.summary_prompt = (prompts / "summarize_paper.txt").read_text()
        self.applications = settings.get("applications", {})
        domains = "\n".join(f"- {tag}: {meaning}" for tag, meaning
                            in self.applications.items())
        tagging = (prompts / "tag_applications.txt").read_text()
        self.tag_prompt = f"{tagging}\nAllowed labels\n{domains}"
        self.tag_signature = hashlib.sha256(json.dumps(
            [self.tag_prompt, settings["claude"]["model"]]).encode()).hexdigest()
        signature = [self.system, settings["claude"]["model"],
                     evaluation_schema(["id"], settings["discovery"])]
        self.signature = hashlib.sha256(
            json.dumps(signature, sort_keys=True).encode()).hexdigest()

    def score(self, model, papers):
        identifiers = [paper["id"] for paper in papers]
        schema = evaluation_schema(identifiers, self.settings["discovery"])
        return model.ask(self.system, paper_metadata(papers), schema)

    def describe(self, model, papers, summarize):
        identifiers = [paper["id"] for paper in papers]
        properties, instructions = {}, []
        if summarize:
            properties["summary"] = {"type": "string", "minLength": 1,
                                     "maxLength": 240}
            instructions.append(self.summary_prompt)

        if self.applications:
            properties["applications"] = {
                "type": "array", "maxItems": 3,
                "items": {"type": "string", "enum": list(self.applications)},
            }
            instructions.append(self.tag_prompt)

        schema = paper_batch_schema(identifiers, properties)
        return model.ask("\n\n".join(instructions), paper_metadata(papers),
                         schema)
