# Polimi RAG progress

- M0 complete. Fresh notebook at `rag_polimi.ipynb`. Python 3.12.14 and setup assertions passed.
- M1 complete. Three supplied 2026/27 PDFs cover 112 pages and five groups.
- M2 complete. 1,191 chunks and 1,005 detected course rows. All metadata and detected-row checks passed.
- M3 complete. `evaluation/polimi_questions.csv` contains 40 questions, including five abstention cases.
- M4. BM25 recall@5 30/35 and MRR 0.768. E5 recall@5 27/35 and MRR 0.512.
- M5. Unfiltered RRF recall@5 32/35 and MRR 0.752. Scoped RRF 33/35 and MRR 0.783.
- Rebuildable caches are stored under `data/`.
- M6 complete. Reranking improved recall@5 from 33/35 to 35/35 and MRR@5 from 0.776 to 0.967.
- Median CPU retrieval plus reranking was 13.753s. Cached scores are under `data/rerank_scores/`.
- M7 in progress. Added cached cited answers, provider selection and visible scoring.
- M7 structured Qwen run. Valid format 40/40. Automatic checks 12/40, including all five abstentions. Median generation 15.48s.
- Qwen abstained on 24 of 35 answerable questions. Review ten notebook outputs and configure an API credential before finishing M7.
