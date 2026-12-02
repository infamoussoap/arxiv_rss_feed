"""Score arXiv metadata through Claude Code using subscription OAuth."""

import json
import os
import subprocess
import tempfile
import time


DIMENSIONS = ("relevance", "novelty", "transfer", "depth", "potential")
SCORE = {"type": "integer", "minimum": 0, "maximum": 10}
SHORT = {"type": "string", "minLength": 1, "maxLength": 180}
EVIDENCE = {"type": "string", "minLength": 1, "maxLength": 130}


def object_schema(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def paper_batch_schema(identifiers, properties):
    fields = object_schema({
        "id": {"type": "string", "enum": identifiers},
        **properties,
    })
    return object_schema({"papers": {"type": "array", "items": fields,
                                     "maxItems": len(identifiers)}})


def evaluation_schema(identifiers, slots):
    return paper_batch_schema(identifiers, {
        "scores": object_schema(dict.fromkeys(DIMENSIONS, SCORE)),
        "primary": SHORT,
        "secondary": {"type": "array", "items": SHORT, "maxItems": 2},
        "discovery": object_schema(dict.fromkeys(slots, SCORE)),
        "evidence": EVIDENCE,
        "connection": EVIDENCE,
    })


def validate(value, schema):
    kind = schema["type"]
    if kind == "integer":
        valid = (type(value) is int
                 and schema["minimum"] <= value <= schema["maximum"])
    elif kind == "string":
        valid = isinstance(value, str) and bool(value.strip())
        if valid and "enum" in schema:
            valid = value in schema["enum"]
        elif valid:
            valid = schema["minLength"] <= len(value) <= schema["maxLength"]
    elif kind == "array":
        valid = isinstance(value, list) and len(value) <= schema["maxItems"]
        if valid:
            for element in value:
                validate(element, schema["items"])
    elif kind == "object":
        fields = schema["properties"]
        valid = isinstance(value, dict) and value.keys() == fields.keys()
        if valid:
            for name, field in fields.items():
                validate(value[name], field)
    else:
        raise ValueError(f"Unsupported schema type {kind}")

    if not valid:
        raise ValueError(f"Response does not match schema at {kind}")


class ClaudeModel:
    """Use an isolated Claude Code call with no model-controlled tools."""

    def __init__(self, binary, settings):
        self.binary = binary
        self.settings = settings
        self.calls = 0

    def ask(self, system, papers, schema):
        token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
        if not token:
            raise RuntimeError("Set the CLAUDE_CODE_OAUTH_TOKEN secret")

        settings = self.settings
        env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL")
               if key in os.environ}
        env.update(CLAUDE_CODE_OAUTH_TOKEN=token, CI="true",
                   DISABLE_AUTOUPDATER="1", DISABLE_TELEMETRY="1")
        args = [
            self.binary, "-p", "--model", settings["model"], "--effort", "low",
            "--max-turns", "2", "--output-format", "json",
            "--json-schema", json.dumps(schema), "--system-prompt", system,
            "--tools", "", "--disallowedTools", "mcp__*",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--setting-sources", "", "--no-session-persistence",
        ]
        payload = json.dumps({"papers": papers}, ensure_ascii=False)
        with tempfile.TemporaryDirectory() as directory:
            env.update(HOME=directory, CLAUDE_CONFIG_DIR=directory)
            for attempt in range(settings["attempts"]):
                self.calls += 1
                try:
                    result = subprocess.run(
                        args, input=payload, text=True, capture_output=True,
                        cwd=directory, env=env, timeout=settings["timeout"],
                        check=False)
                    output = (result.stdout + "\n" + result.stderr).lower()
                    if any(reason in output for reason in (
                        "not logged in", "invalid oauth",
                        "authentication_error",
                        "unauthorized", "hit your limit", "usage limit",
                        "rate_limit_error", "rate limit reached",
                    )):
                        raise RuntimeError("Claude authentication or usage "
                                           "limit blocked the request")
                    if result.returncode:
                        raise ValueError("Claude Code returned a nonzero exit")

                    reply = json.loads(result.stdout)
                    if reply.get("is_error"):
                        raise ValueError("Claude Code reported an error")
                    scored = reply["structured_output"]
                    validate(scored, schema)
                    rows = scored["papers"]
                    expected = {paper["id"] for paper in papers}
                    if len(rows) != len(papers) or {
                        row["id"] for row in rows
                    } != expected:
                        raise ValueError("Claude returned incomplete or "
                                         "duplicate paper scores")
                    return rows
                except (subprocess.TimeoutExpired, KeyError, ValueError):
                    if attempt + 1 == settings["attempts"]:
                        raise RuntimeError(
                            "Claude did not return valid batch scores"
                        ) from None
                    time.sleep(4 * 2 ** attempt)
