# Personalised arXiv RSS feed

Subscribe in your RSS reader using
[feed.xml](https://infamoussoap.github.io/arxiv_rss_feed/feed.xml).
[The Pages index](https://infamoussoap.github.io/arxiv_rss_feed/) shows the
latest recommendations and the update time.

Every new submission and cross-list across `math.NA`, `math.OC`, `stat.CO`
and `stat.ME` is eligible. The pipeline evaluates every distinct eligible
paper using its complete title and abstract; the LLM is the sole source of
relevance and suitability judgments. Replacements are skipped. All monitored
categories compete in one pool.

## Pipeline

The official combined arXiv RSS feed supplies dates, announcement types,
authors, categories and abstracts. The workflow stores the batch before
starting one CPU-only `llama-server` on loopback. Two inference slots
share the four CPU threads, and a cached system prompt
contains the research profile and rubric. The server constrains generation
with JSON Schema; Python validates every score and echoed identifier. Failed
evaluations are retried and never marked complete. The feed presents the
original metadata and abstract with the recommendation type.

An SQLite file on the public `feed-state` branch stores pending batches,
raw descriptive metadata, evaluated scores, model/prompt fingerprints, and
the recommendation history. Completed batches older than 60 days (or the
feed retention period when longer) move to compressed daily archives on that
branch. The active database retains canonical IDs for deduplication. A transaction commits each score locally, and
the workflow pushes the file every 12 successful evaluations, on failure
when possible, and after completing each batch. A hard runner termination
can cost up to 11 completed evaluations since the last checkpoint. Completed
papers are not re-evaluated on subsequent cross-lists. A batch's rankings
change only if additional eligible papers arrive for its announcement date.
RSS and the index deploy only after processing succeeds. A failed run leaves
the previous Pages deployment serving.

## Ranking

Regular recommendations require direct relevance of at least 7 and use a
weighted mean: 50% relevance, 15% novelty, 15% transferability, 10% depth
and 10% research potential. Up to 10 papers qualify. Each repeated LLM
primary topic incurs a small penalty, waived for an exceptional weighted
score of at least 8.8. No category receives a quota.

Discovery uses a base mix of 10% relevance, 20% novelty, 30% transfer,
15% depth and 25% research potential. Each slot blends its base mix at
45% with the slot's LLM suitability at 55%. A suitability score of 7 is
required by default. Mathematical insight gives depth 40% of the base mix,
and the wildcard favours novelty and requires relevance of at most 6.
The four slots compete jointly over papers outside the regular list using a
64-candidate beam search. It maximises filled credible slots first, then
combined utility, with a penalty for repeating the LLM's primary topic.
Empty slots are allowed. Topics are model-generated, so variations in
wording can weaken the diversity penalty.

Edit [config/research_profile.md](config/research_profile.md) for interests
or [config/settings.json](config/settings.json) for categories, ranking,
slot names/rubrics/thresholds, retention, model and inference settings.
Changes apply to pending and future batches. Update the model repository,
immutable revision, GGUF filename and SHA-256 together. When updating
llama.cpp, specify the release tag and matching Linux x64 SHA-256. The
workflow restores the pinned binary and weights from cache when available.

## GitHub setup

1. Use a public repository and enable Actions. Under **Settings → Pages →
   Build and deployment → Source**, choose **GitHub Actions**.
2. Under **Actions → Update personalised arXiv feed**, choose **Run workflow**
   on the default branch. Keep the `feed-state` branch writable to this
   repository's Actions token.
3. Open the feed link in the Pages environment and add it to your reader.

The action polls at 01:17, 07:17 and 13:17 US Eastern time, using
`America/New_York` for daylight saving. These are 06:17, 12:17 and 18:17
UTC in US winter and 05:17, 11:17 and 17:17 UTC in US summer. UK local time
equals UTC in GMT and is one hour ahead of UTC in BST. The first poll
follows the RSS refresh that arXiv documents for around midnight Eastern.
RSS `pubDate` is the batch date, distinct from an article's submission
date. Repeated snapshots and empty days are safe.

The service uses standard Linux GitHub-hosted runners for a public repository,
public GitHub Pages, and freely downloadable Apache-2.0 Qwen weights. GitHub
Actions uses its built-in repository token. There are no paid inference
endpoints, GPUs, subscriptions, or personal API keys. GitHub's public-repo
and Pages limits and policies still apply. The research profile, recommendation
history, evaluations on the state branch, and published RSS are public.

## Local run

Python 3.11+ and the standard library are sufficient. Run the tests with
`python3 -m unittest discover -s tests -v`. On Linux x64, download the pinned
assets with `python3 tools/install_runtime.py`. On other platforms, use the
same release's compatible `llama-server` and the pinned GGUF, and supply
their paths.

```sh
python3 -m src.main capture
python3 -m src.main publish \
  --binary .cache/llama-b12911/llama-server --model .cache/model.gguf
```

Pass `--source path/to/official-snapshot.xml` to capture from a saved
announcement. Local state lives in `.state/state.db`. The generated RSS and
index live in `site/`.

## Failures and recovery

- If inference fails, inspect the failed workflow's logs and run it again.
  Stored scores are reused when the input and profile/model fingerprint
  match. The model file checksum is checked when downloading an uncached
  copy. A corrupt runtime cache can be deleted in GitHub Actions settings.
- The RSS endpoint is a current snapshot. The workflow warns about gaps
  between observed Monday–Friday batch dates. A gap can be an arXiv holiday
  or deferral, so confirm it against arXiv's announcement schedule and status.
  Obtain a saved official RSS snapshot for that day and place it in
  `recovery/*.xml`, then rerun. For a local replay use `capture --source`.
  Once arXiv rolls the feed forward, reconstructing the exact historical
  batch and its cross-lists requires a saved snapshot. The arXiv submission
  API's timestamps cannot establish the original announcement batch.
- A README or configuration change does not automatically publish. Run the
  workflow manually or wait for the next scheduled execution. GitHub can
  disable schedules after 60 days of public-repository inactivity. If this
  happens, re-enable the schedule in Actions.

## Benchmarks and quality

The source snapshot dated 2026-12-01 contained 363 announcement entries
and 204 distinct new submissions or cross-lists. Benchmark results and
abstract-based quality observations are recorded in [BENCHMARK.md](BENCHMARK.md).
Runtime depends on the number and length of abstracts and the assigned CPU.
An abstract-only score is a reading signal, not a verified judgment about
the paper's originality, correctness or mathematical results.

Sources: [arXiv RSS](https://info.arxiv.org/help/rss.html),
[announcement schedule](https://info.arxiv.org/help/availability.html),
[arXiv API terms](https://info.arxiv.org/help/api/tou.html),
[Qwen model](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507),
[pinned Qwen GGUF](https://huggingface.co/lmstudio-community/Qwen3-4B-Instruct-2507-GGUF/tree/4edb920b6f14e3b9284d4502a6485103d72cde05),
[pinned llama.cpp CPU release](https://github.com/ggml-org/llama.cpp/releases/tag/b12911).
