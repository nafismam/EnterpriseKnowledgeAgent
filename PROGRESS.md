# Polimi RAG progress

- M0 complete. Fresh notebook at `rag_polimi.ipynb`.
- Python 3.12.14. All required imports and four setup assertions passed.
- Configuration defaults to Qwen3 4B and assumes academic year 2026/27.
- Provider credentials are read from named environment variables when calls are implemented.
- Open item. Optional Jupyter widget support is missing. Execution passed using text output.
- Cloud kernel used packages from `/tmp/polimi-m0` and `/tmp/eka-rag-tools/python`.
- M1 complete. Three supplied PDFs are the main dataset and cover five groups.
- Cleaned 112 pages and 434,214 characters. All three disk reloads matched.
- Generated cache at `data/pdf_text/` can be recreated by running M1.
- Some print headers remain on the same line as the document title. Course-table layout needs M2.
- Next is M2. Split by heading and preserve complete course rows with metadata after approval.
