# Enterprise Knowledge Agent

A student project for the Web and Data Science course at Politecnico di Milano, based on a challenge proposed by **BIP xTech**.

When I arrived at Politecnico di Milano, even a simple question about my study plan could send me through several tables and pages of rules. I built this local chatbot for my Web and Data Science project so students can ask those questions in English or Italian and check the answer against the original PDF.

The app covers the 2026/27 regulations for Computer Science and Engineering, Architecture, and Electrical Engineering. If a question leaves out the programme, the chat can ask you to choose one and then pick up where you left off.

## Run it locally

You’ll need Python and [Ollama](https://ollama.com/download). Clone the repo, then open a terminal in the project folder. I use a virtual environment for the Python dependencies.

```sh
git clone https://github.com/nafismam/EnterpriseKnowledgeAgent.git
cd EnterpriseKnowledgeAgent
python -m venv .venv
```

Activate it with `source .venv/bin/activate` on macOS or Linux, or `.\.venv\Scripts\Activate.ps1` in PowerShell. With Ollama running, install the dependencies and start the website.

```sh
python -m pip install -r requirements-chat.txt
ollama pull qwen3:8b
python website.py
```

Open [the chat](http://127.0.0.1:8765). The first question that uses document search may take a while because the app downloads the embedding model and reranker and builds the local indexes. Generation runs on your machine, so response time depends on your hardware. Chat history stays in the local `data/web_chat.sqlite3` file and is restored in the same browser profile.

## Questions to try

- **How many credits do I need to graduate?** Pick **Architecture** when the chat asks for a programme. It resumes the original question and links to the regulation page.
- **What are the TABA and TABB credit minimums for T2A?** This tests whether the answer preserves both credit requirements.
- **List the TABA courses worth 5 CFU in the second semester.** This uses the extracted course tables directly.

The [demo notes](presentations/chat-demo-notes.md#website-presentation-sequence) have a longer conversation you can follow.

## How I built it

I used PyMuPDF to extract text and tables while keeping the programme, academic year, and page with each passage. BM25 matches exact terms such as course codes. Multilingual E5 helps with different wording and English questions about Italian passages. I combine the two rankings and rerank the candidates before passing the strongest evidence to **Qwen3 8B** through Ollama. Some course lookups can answer straight from the tables.

The chat can show what it found, say what it couldn’t verify, and offer follow-up questions. I still check consequential answers against the cited page. During testing, one reply confused a limit of three courses from a specific list with a TABA requirement, even though its citation pointed to the right page.

## Notebook and results

On my 40-question benchmark, the final retriever found the expected passage in the top five for **35 of 35 answerable questions**. Given the same passages, **Qwen3 8B** passed the automated answer checks on **29 of 35**, compared with **7 of 35** for **Qwen3 4B**. These figures apply to the three programmes and questions in this benchmark.

- [Technical report](presentations/Team5_Technical_Report.pdf)
- [Main notebook](rag_polimi.ipynb)
- [Benchmark questions and expected evidence](evaluation/polimi_questions.csv)
- [RAGAS faithfulness scores for the evaluated subset](evaluation/ragas_faithfulness_snapshot.csv)

To rerun the comparison, start Jupyter with the repository root as the working directory. Install the notebook dependencies in its Python environment and pull the smaller model in addition to `qwen3:8b`.

```sh
python -m pip install ipykernel ipywidgets pymupdf beautifulsoup4 nltk rank-bm25 sentence-transformers
ollama pull qwen3:4b
```

Open `rag_polimi.ipynb` and run the cells in order. The notebook also includes saved results from the benchmark run.
