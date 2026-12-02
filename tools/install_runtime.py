"""Download pinned free CPU runtime assets and verify their SHA-256 hashes."""

import hashlib
import json
import platform
import subprocess
from pathlib import Path


CACHE = Path(".cache")
CONFIG = json.loads(Path("config/settings.json").read_text())


def fetch(url, path, expected):
    temp = path.with_suffix(".part")
    subprocess.run([
        "curl", "--fail", "--location", "--silent", "--show-error",
        "--retry", "3", "--max-time", "480", "--output", temp, url,
    ], check=True)
    with temp.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"SHA-256 mismatch for {path}")

    temp.replace(path)


def main():
    CACHE.mkdir(exist_ok=True)
    model = CONFIG["model"]
    model_url = (f"https://huggingface.co/{model['repository']}/resolve/"
                 f"{model['revision']}/{model['filename']}")
    weights = CACHE / "model.gguf"
    if not weights.exists():
        fetch(model_url, weights, model["sha256"])
    print(f"Model size: {weights.stat().st_size:,} bytes", flush=True)

    llama = CONFIG["llama"]
    release = llama["release"]
    target = "ubuntu-x64"
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise RuntimeError("Use a compatible llama-server for this platform")

    binary = CACHE / f"llama-{release}" / "llama-server"
    if not binary.exists():
        filename = f"llama-{release}-bin-{target}.tar.gz"
        url = ("https://github.com/ggml-org/llama.cpp/releases/download/"
               f"{release}/{filename}")
        archive = CACHE / filename
        fetch(url, archive, llama["linux_sha256"])
        subprocess.run(["tar", "-xzf", archive, "-C", CACHE], check=True)
        archive.unlink()


if __name__ == "__main__":
    main()
