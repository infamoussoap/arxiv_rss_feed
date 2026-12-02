"""Persistent CPU inference and validation of constrained JSON responses."""

import json
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen


DIMENSIONS = ("relevance", "novelty", "transfer", "depth", "potential")
SCORE = {"type": "integer", "minimum": 0, "maximum": 10}
SHORT = {"type": "string", "minLength": 1, "maxLength": 180}
EVIDENCE = {"type": "string", "minLength": 1, "maxLength": 130}
EXPLANATION = {"type": "string", "minLength": 25, "maxLength": 800}


def object_schema(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def evaluation_schema(identifier, slots):
    return object_schema({
        "id": {"const": identifier},
        "scores": object_schema(dict.fromkeys(DIMENSIONS, SCORE)),
        "primary": SHORT,
        "secondary": {"type": "array", "items": SHORT, "maxItems": 2},
        "discovery": object_schema(dict.fromkeys(slots, SCORE)),
        "evidence": EVIDENCE,
        "connection": EVIDENCE,
    })


def validate(value, schema):
    kind = schema.get("type")
    if "const" in schema:
        valid = value == schema["const"]
    elif kind == "integer":
        valid = type(value) is int and schema["minimum"] <= value <= 10
    elif kind == "string":
        valid = (isinstance(value, str) and bool(value.strip())
                 and schema["minLength"] <= len(value) <= schema["maxLength"])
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
        raise ValueError(f"Response does not match schema at {kind or 'id'}")


class LocalModel:
    """Keep one llama-server and its prompt cache alive for a workflow run."""

    def __init__(self, binary, model, settings, port, log):
        self.binary = binary
        self.model = model
        self.settings = settings
        self.base = f"http://127.0.0.1:{port}"
        self.port = port
        self.log = Path(log)
        self.process = None
        self.load_seconds = None
        self.calls = 0
        self.failed = 0

    def __enter__(self):
        config = self.settings
        slots = config.get("slots", 1)
        total_context = config["context"] * slots
        args = [
            self.binary, "--model", self.model, "--host", "127.0.0.1",
            "--port", str(self.port), "--threads", str(config["threads"]),
            "--ctx-size", str(total_context), "--parallel", str(slots),
            "--device", "none", "--n-gpu-layers", "0", "--no-context-shift",
            "--no-webui",
        ]
        self.log.parent.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        with self.log.open("wb") as log:
            self.process = subprocess.Popen(args, stdout=log, stderr=log)

        while time.monotonic() - start < 180:
            if self.process.poll() is not None:
                break
            try:
                with urlopen(self.base + "/health", timeout=2) as response:
                    if json.load(response)["status"] == "ok":
                        self.load_seconds = time.monotonic() - start
                        return self
            except (OSError, ValueError):
                time.sleep(0.5)

        self.__exit__(None, None, None)
        raise RuntimeError(f"llama-server could not start. See {self.log}")

    def __exit__(self, *_):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def ask(self, system, input_data, schema, max_tokens):
        config = self.settings
        data = json.dumps(input_data, ensure_ascii=False)
        # Escape potential model chat-template delimiters.
        data = data.replace("<", r"\u003c").replace(">", r"\u003e")
        payload = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": data},
            ],
            "response_format": {"type": "json_schema", "schema": schema},
            "temperature": config["temperature"],
            "max_tokens": max_tokens,
            "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False},
        }

        failures = (OSError, ValueError, KeyError, IndexError)
        for attempt in range(config["attempts"]):
            self.calls += 1
            payload["seed"] = config["seed"] + attempt
            request = Request(
                self.base + "/v1/chat/completions",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urlopen(request, timeout=config["timeout"]) as response:
                    choice = json.load(response)["choices"][0]
                reason = choice["finish_reason"]
                if reason != "stop":
                    raise ValueError(f"Response ended: {reason}")
                result = json.loads(choice["message"]["content"])
                validate(result, schema)
                return result
            except failures as exc:
                self.failed += 1
                print(f"LLM attempt {attempt + 1} failed: {exc}", flush=True)
                if attempt + 1 == config["attempts"]:
                    raise
                time.sleep(2 ** attempt)
