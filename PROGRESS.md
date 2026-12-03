# Polimi RAG progress

- M0 complete. Fresh notebook at `rag_polimi.ipynb`.
- Python 3.12.14. All required imports and four setup assertions passed.
- Configuration defaults to Qwen3 4B and assumes academic year 2026/27.
- Provider credentials are read from named environment variables when calls are implemented.
- M1 complete. Three supplied PDFs are the main dataset and cover five groups.
- Cleaned 112 pages and 434,214 characters. All three disk reloads matched.
- Generated cache at `data/pdf_text/` can be recreated by running M1.
- Some print headers remain on the same line as the document title. Course-table layout needs M2.
- M2 complete. 1,191 chunks and 1,005 detected course rows across three PDFs.
- Passed metadata and row checks for all programmes. Verified Web and Data Science and T2I Machine Learning.
- Chunk caches at `data/chunks/` can be recreated. Track labels follow recognized headings. Computer Science has a mixed-language label.
- M3 draft ready for review at `evaluation/polimi_questions.csv`.
- 40 unique questions, eight per group, 21 English and 19 Italian. All 35 answerable references matched and five expect abstention.
- M4 complete. BM25 recall@5 30/35 and MRR 0.768. E5 recall@5 27/35 and MRR 0.512.
- Indexes cached at `data/indexes/`. Metrics use the exact annotated evidence. Alternate sources can score as misses.
- Next is M5. Detect scope and evaluate metadata-filtered RRF after approval.
