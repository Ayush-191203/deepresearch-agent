# Eval results — 2026-11-30

Model `gemini-3.5-flash-lite` · judge `gemini-3-flash-preview` · search `duckduckgo` · 2/2 questions completed

| Metric | Value |
|---|---|
| Key-point coverage (LLM judge) | **62%** |
| Faithfulness: cited sentences fully supported by their quotes | **95%** |
| Faithfulness: supported or partially supported | 100% |
| Sentences carrying a citation | 86% |
| Invalid citation markers removed by post-check | 0 |
| Extracted quotes rejected (not verbatim in page) | 4% |
| Claims rejected by the verifier | 0% |
| Runs that triggered re-research | 1 |
| Cost per run (mean) | $0.0132 |
| Latency p50 / p95 | 36.8s / 52.5s |
| Tokens per run (mean) | 19,304 |
| Sources read per run (mean) | 8 |

## Per question

| id | coverage | faithful | cited | cost | latency | missed key points |
|---|---|---|---|---|---|---|
| eu-ai-act | 50% | 88% | 81% | $0.0108 | 19.24s | GPAI models with systemic risk face additional obligations (e.g. a presumption above 10^25 FLOPs of training compute); T |
| rrf | 75% | 100% | 92% | $0.0156 | 54.26s | RRF was proposed by Cormack, Clarke and Buettcher (SIGIR 2009) |
