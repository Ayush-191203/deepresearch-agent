# Eval results — 2026-11-30

Model `gemini-3.5-flash-lite` · judge `gemini-3.1-flash-lite` · search `duckduckgo` · 20/20 questions completed

| Metric | Value |
|---|---|
| Key-point coverage (LLM judge) | **71%** |
| Faithfulness: cited sentences fully supported by their quotes | **95%** |
| Faithfulness: supported or partially supported | 100% |
| Sentences carrying a citation | 89% |
| Invalid citation markers removed by post-check | 0 |
| Extracted quotes rejected (not verbatim in page) | 2% |
| Claims rejected by the verifier | 0% |
| Runs that triggered re-research | 13 |
| Cost per run (mean) | $0.0132 |
| Latency p50 / p95 | 45.4s / 75.4s |
| Tokens per run (mean) | 19,383 |
| Sources read per run (mean) | 8.1 |

## Per question

| id | coverage | faithful | cited | cost | latency | missed key points |
|---|---|---|---|---|---|---|
| eu-ai-act | 75% | 100% | 90% | $0.0117 | 22.51s | The Act entered into force on 1 August 2024 |
| nist-csf-2 | 75% | 100% | 91% | $0.0156 | 52.31s | CSF 2.0 was released in February 2024 |
| gdpr-breach | 67% | 100% | 94% | $0.0097 | 28.23s | Data subjects must be informed without undue delay when the breach is likely to result in a high risk to their rights (A |
| rag-origin | 50% | 100% | 96% | $0.0166 | 56.41s | RAG was introduced by Lewis et al. (Facebook AI Research) in 2020; It improved results on knowledge-intensive tasks such |
| transformer | 75% | 100% | 100% | $0.0094 | 63.41s | Published in 2017 by Vaswani et al. (Google) |
| upi-growth | 50% | 67% | 88% | $0.0100 | 51.64s | It handles billions of transactions per month (crossed 10 billion monthly transactions in 2023); It accounts for the lar |
| dpdp-act | 50% | 85% | 87% | $0.0228 | 50.47s | The DPDP Act was enacted in August 2023; Processing generally requires consent of the data principal (with defined legit |
| bm25 | 75% | 100% | 85% | $0.0170 | 44.49s | BM25 is a bag-of-words ranking function from the probabilistic relevance framework (Okapi, Robertson et al.) |
| rrf | 75% | 100% | 86% | $0.0127 | 32.81s | RRF was proposed by Cormack, Clarke and Buettcher (SIGIR 2009) |
| hnsw | 75% | 96% | 83% | $0.0139 | 21.0s | HNSW (Hierarchical Navigable Small World) was proposed by Malkov and Yashunin |
| dora | 75% | 100% | 85% | $0.0100 | 19.23s | It covers ICT risk management, ICT incident reporting and digital operational resilience testing |
| pci-dss-4 | 75% | 87% | 75% | $0.0109 | 15.28s | PCI DSS v4.0 was published in March 2022 |
| cot | 75% | 100% | 93% | $0.0086 | 46.3s | Chain-of-thought prompting was introduced by Wei et al. (Google) in 2022 |
| self-rag | 75% | 100% | 89% | $0.0150 | 76.91s | Self-RAG was proposed by Asai et al. in 2023 |
| crag | 75% | 94% | 80% | $0.0117 | 75.28s | CRAG was proposed by Yan et al. in 2024 |
| iso-42001 | 75% | 100% | 88% | $0.0141 | 29.13s | ISO/IEC 42001 was published in December 2023 |
| rbi-digital-lending | 75% | 94% | 85% | $0.0161 | 66.83s | The guidelines were issued by the Reserve Bank of India in September 2022 |
| basel-lcr | 50% | 100% | 90% | $0.0106 | 74.28s | The LCR is a Basel III liquidity standard from the Basel Committee on Banking Supervision; The minimum requirement is 10 |
| colbert | 75% | 95% | 95% | $0.0129 | 36.48s | ColBERT was proposed by Khattab and Zaharia in 2020 |
| sebi-cscrf | 100% | 90% | 91% | $0.0149 | 43.1s |  |
