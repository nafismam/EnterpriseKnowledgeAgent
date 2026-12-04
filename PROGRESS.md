# Polimi RAG progress

- M0 complete. Fresh notebook at `rag_polimi.ipynb`. Python 3.12.14 and setup assertions passed.
- M1 complete. Three supplied 2026/27 PDFs cover 112 pages and five groups.
- M2 complete. 1,191 chunks and 1,005 detected course rows. All metadata and detected-row checks passed.
- M3 complete. `evaluation/polimi_questions.csv` contains 40 questions, including five abstention cases.
- M4. BM25 recall@5 30/35 and MRR 0.768. E5 recall@5 27/35 and MRR 0.512.
- M5. Unfiltered RRF recall@5 32/35 and MRR 0.752. Scoped RRF 33/35 and MRR 0.783.
- Scope comes from question text. All annotated passages stayed eligible and two ranked outside the top five.
- Metrics use exact annotated passages. Alternate sources can score as misses.
- Rebuildable caches are stored under `data/`.
- M6 complete. Reranking improved recall@5 from 33/35 to 35/35 and MRR@5 from 0.776 to 0.967.
- Median CPU retrieval plus reranking was 13.753s. Cached scores are under `data/rerank_scores/`.
- Next is M7. Compare cited answers from Qwen and the API model after approval.
