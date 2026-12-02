# Inference and recommendation benchmark

Qwen3-4B-Instruct-2507 Q4_K_M (2,497,280,448 bytes) and llama.cpp
b12911 ran on four CPU threads with GPU offloading disabled. The archived
December 1, 2026 combined RSS snapshot had 363 entries and 204 distinct
eligible new submissions or cross-lists. Production scores every eligible
paper. The smaller samples below are for measurement and quality review.

## Local CPU and Linux pilots

| Run | Papers or attempts | Startup | Evaluation timing | Peak RSS |
|---|---:|---:|---|---:|
| macOS arm64, first prompt, one slot | 18 papers | 12.08 s | 18.76 s/paper | 5.25 GiB |
| macOS arm64, discovery calibration, one slot | 20 papers, 25 scoring requests | 4.59 s | 17.74 s/paper | 5.54 GiB |
| macOS arm64, two-slot RSS integration smoke | 12 papers | 16.11 s | 262.07 s total, 21.84 s/paper throughput | 5.76 GiB |
| ubuntu-24.04, one slot | 6 papers | 2.03 s | 49.56 s/paper | — |
| ubuntu-24.04, two-slot pilot | 4 papers | 2.53 s | 47.59 s/paper of wall time over two waves | — |

The Linux pilots were intentionally stopped once their replacements were
queued. The single-slot mean includes the first uncached prompt. On the
two-slot pilot, the first wave took 119.09 seconds and the next wave
71.26 seconds. The concurrent request mean was 94.79 seconds. The
second-wave throughput was about 35.63 seconds of wall time per paper.
The public [single-slot pilot](https://github.com/infamoussoap/arxiv_rss_feed/actions/runs/46798136879)
and [two-slot pilot](https://github.com/infamoussoap/arxiv_rss_feed/actions/runs/46799101265)
contain the timing logs.

The uncached Linux setup downloaded and verified the pinned GGUF and server
in eight seconds in that particular pilot. An observed subsequent cache hit
restored approximately 2.47 GB in about 39 seconds, including extraction.
The cache avoids repeated origin downloads and preserves the pinned assets
across otherwise independent runners. It does not guarantee a faster transfer.

Run **Benchmark CPU inference** in Actions for a repeatable same-runner
comparison. It uses the same eight regularly spaced identifiers from the
saved announcement and reports startup, wall time and peak RSS for each
slot count.

The local RSS integration run produced eight recommendations from the
12-paper smoke set. XML checks confirmed stable unique GUIDs, original
titles and abstracts, matching announcement dates and description/content
parity. All 12 scoring requests produced valid JSON on their first attempt.

## Recommendation quality

The local quality calibration used 12 papers from the December 1 RSS snapshot
and eight from official earlier arXiv listings on November 24, 25, 26 and 30.
I compared the scores against the contributions described in the abstracts.
Five repeats preserved all five main scores. One wildcard suitability changed
by one point. All 25 scoring responses passed schema validation without retry.
This sample checks expected behavior on representative cases; it cannot
establish a population-wide bias estimate or ranking reliability.

| Paper and evidence from its abstract | Relevance |
|---|---:|
| [Implicit midpoint Langevin](https://arxiv.org/abs/2611.40727), an MH correction and ergodicity analysis for an implicit proposal | 10 |
| [Bayesian spatial extremes](https://arxiv.org/abs/2611.40183), scalable latent Gaussian sampling and a correction for joint Laplace inference | 10 |
| [Bayesian spatial factor copula](https://arxiv.org/abs/2611.36610), covariate-dependent spatial tail behavior and one-dimensional copula integrals | 9 |
| [Sparse Cholesky filtering](https://arxiv.org/abs/2611.36692), transforming conditional sparsity to make covariance updates feasible | 9 |
| [PrO filtering](https://arxiv.org/abs/2611.34809), a particle implementation of predictive filtering for conflicting observations | 9 |
| [Splitting beyond Lipschitz continuity](https://arxiv.org/abs/2611.37894), a line-search mechanism worth investigating for adaptive splitting | 7 |
| [StatClaim](https://arxiv.org/abs/2611.30021), expressing statistical validity as proof obligations, a credible serendipity case | 7 |
| [Third-order federated learning](https://arxiv.org/abs/2611.39291), optimization for a less relevant setting with no obvious inference contribution | 3 |
| [Generated exponential distribution](https://arxiv.org/abs/2611.38116), a distribution family and property calculations with limited evidence of a substantive inference advance | 2 |

Two limitations were visible. In the first pilot, the model often produced
0 or 1 for discovery even when it identified a plausible transfer. Explicit
0–10 anchors and an example restored differentiation. In the next review,
the model tagged several unrelated papers as MCMC based on a possible future
connection. The production prompt now asks for the paper's actual primary
topic and distinguishes direct fit from speculative transfer. The initial
quality sample also scored StatClaim above the wildcard's relevance ceiling
even though it offered a distinct idea. The production feed can leave a
discovery slot empty when the suitability or eligibility requirements are
unmet.

I rechecked six papers with the final topic rubric. The implicit Langevin
and Bayesian spatial-extremes papers both scored 10 for relevance.
[Robust tail-index estimation](https://arxiv.org/abs/1405.0808v1) scored 9
for relevance and was classified as extreme-value statistics. Its robust
estimation theory is relevant independently of sampling. StatClaim stayed
eligible for the wildcard with direct relevance 6 and wildcard suitability 7
and was classified as study design verification. The exponential-family
example scored 2 and was classified by the distribution it studied. The
Heilbronn triangle optimization paper was identified as geometric
configuration optimization and scored 4 for relevance and 7 for wildcard.
Its connection to the profile remains more speculative than StatClaim's.
All six first attempts passed schema validation. The final-rubric check took
158.86 seconds end to end on the Mac (6.28 GiB peak RSS, 5.12 seconds to
start the model, and 25.59 seconds per paper of scoring wall time).
