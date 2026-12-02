# Inference and recommendation benchmark

The baseline uses Qwen3-4B-Instruct-2507 Q4_K_M (2,497,280,448 bytes)
and llama.cpp b12911, with four CPU threads and GPU offloading disabled.
The December 1, 2026 combined RSS snapshot contains 204 eligible papers.
The regression suite uses entries from that official feed.

The workflow logs model startup, per-paper wall time, failures, and
process peak resident memory. Benchmarks are measured with the same
schema, ranking configuration and prompts as the scheduled workflow.
