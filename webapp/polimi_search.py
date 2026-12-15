"""PDF extraction, retrieval and local answer generation from rag_polimi.ipynb."""

import json
import os
import pickle
import re
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from threading import RLock
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pymupdf

from .agent import PROGRAMME_ALIASES
from .course_groups import group_name, lookup_group, mentioned_groups
from .credit_rules import credit_minimums, lookup_credit_minimum
from .reply import SCHEMA, decode_reply
from nltk.stem.snowball import SnowballStemmer
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_DIR / "data"
ACADEMIC_YEAR = "2026/27"
FORCE_REBUILD = False
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
PROVIDERS = {"ollama": {"base_url": "http://localhost:11434/v1", "model": "qwen3:8b"}}



manifesto_url = "https://onlineservices.polimi.it/manifesti/manifesti/controller/extra/RegolamentoPublic.do"


sources = [
    ("Computer Science and Engineering", ("T2A", "T2I", "T2D"), 542, "Course of Study Regulations.pdf", "English and Italian"),
    ("Architecture", ("Architecture",), 1015, "Course of Study Regulations Architecture.pdf", "English"),
    ("Electrical Engineering", ("Electrical Engineering",), 544, "Course of Study Regulations Electrical.pdf", "English"),
]


TRACK = re.compile(r"\bT2[ADI]\b")


NUMBERED_HEADING = re.compile(r"^\d{1,2}(?:\.\d{1,2})*\.?\s+[A-Za-zÀ-ÿ]")


def read_course_tables(page):
    tables = []
    for table in page.find_tables().tables:
        header = table.extract()[0]
        if len(header) < 3:
            continue
        labels = [" ".join((name or "").split()) for name in header]
        normalized = [label.lower() for label in labels]
        if not {"code", "cfu"}.issubset(normalized):
            continue
        if not any(label.replace(" ", "") == "teachingname" for label in normalized):
            continue

        rows = []
        for row_number, row in enumerate(table.rows[1:], start=2):
            fields = {}
            for column, bounds in enumerate(row.cells):
                if bounds is None:
                    continue
                text = " ".join(page.get_text(clip=pymupdf.Rect(bounds), sort=True).split())
                if text:
                    name = labels[column] or f"Column {column + 1}"
                    if name in fields:
                        name = f"{name} ({column + 1})"
                    fields[name] = text
            if fields and fields.get("Code", "").lower() != "code":
                rows.append((row_number, fields))
        tables.append((pymupdf.Rect(table.bbox), rows))
    return tables


def page_events(page):
    tables = read_course_tables(page)
    events = []
    for table_number, (box, rows) in enumerate(tables, start=1):
        events.append((box.y0, box.x0, "table", (table_number, rows)))
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            box = pymupdf.Rect(line["bbox"])
            center = (box.x0 + box.width / 2, box.y0 + box.height / 2)
            if any(box.contains(center) for box, _ in tables):
                continue
            spans = line["spans"]
            text = "".join(span["text"] for span in spans).strip()
            if not text or box.y0 < 39 or box.y1 > page.rect.height - 32:
                continue
            if text.startswith("https://onlineservices.polimi.it/manifesti/"):
                continue
            bold = bool(spans[0]["flags"] & 16)
            heading = bold and (NUMBERED_HEADING.match(text) or
                                "Approved Study Plan:" in text or
                                text.startswith(("Vincoli addizionali", "Group list:", "Teachings of the ",
                                                 "Tips for completing the ", "Programmi interdisciplinari",
                                                 "Interdisciplinary Program in ", "Table A in ", "Table B in ")))
            events.append((box.y0, box.x0, "heading" if heading else "prose", text))
    return sorted(events, key=lambda event: event[:2])


def build_chunks(programme, document):
    chunks = []
    section = "Programme overview"
    track = "Programme-wide or unspecified"
    language = "English" if document["language"] == "English" else "English and Italian"

    with pymupdf.open(PROJECT_DIR / document["pdf"]) as pdf:
        for page_number, page in enumerate(pdf, start=1):
            prose = []

            def emit(text, kind, **details):
                context = f"{programme} | {track} | {document['academic_year']} | {section}"
                chunks.append({
                    "programme": programme, "track": track,
                    "academic_year": document["academic_year"], "language": language,
                    "source_url": document["source_url"], "section_title": section,
                    "context": context, "pdf": document["pdf"], "page": page_number,
                    "kind": kind, "text": text, **details,
                })

            for _, _, kind, content in page_events(page):
                if kind == "prose":
                    prose.append(content)
                    continue
                if prose:
                    emit("\n".join(prose), "prose")
                    prose.clear()
                if kind == "heading":
                    section = content
                    match = TRACK.search(section)
                    track = match.group() if match else "Programme-wide or unspecified"
                else:
                    table_number, rows = content
                    for row_number, fields in rows:
                        text = " | ".join(f"{label}: {value}" for label, value in fields.items())
                        emit(text, "course_row", table=table_number, row=row_number, fields=fields)
            if prose:
                emit("\n".join(prose), "prose")
    return chunks


def load_chunks(programme, document):
    fingerprint = sha256((PROJECT_DIR / document["pdf"]).read_bytes()).hexdigest()
    metadata = json.dumps({key: value for key, value in document.items() if key != "pages"},
                          sort_keys=True)
    identity = sha256((programme + metadata + fingerprint).encode()).hexdigest()
    folder = DATA_DIR / "chunks"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"m2-v2-{identity}.json"
    if path.exists() and not FORCE_REBUILD:
        return json.loads(path.read_text(encoding="utf-8")), "disk"
    chunks = build_chunks(programme, document)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)
    return chunks, "PDF"


stemmers = {name: SnowballStemmer(name) for name in ("italian", "english")}


def keywords(text):
    words = re.findall(r"[^\W_]+", text.casefold())
    tokens = []
    for language, stemmer in stemmers.items():
        tokens.extend(f"{language}:{stemmer.stem(word)}" for word in words)
    return tokens


model_source = os.environ.get("POLIMI_E5_PATH", EMBEDDING_MODEL)


index_dir = DATA_DIR / "indexes"


def build_indexes(records):
    texts = []
    for record in records:
        indexed_text = f"{record['context']}\n{record['text']}"
        texts.append(indexed_text)
    corpus_id = sha256(json.dumps(texts, ensure_ascii=False).encode()).hexdigest()[:20]
    model_version = version("sentence-transformers")
    dense_id = sha256(f"{model_source}:{model_version}".encode()).hexdigest()[:12]
    bm25_file = index_dir / f"m4-v1-{corpus_id}-bm25.pkl"
    vector_file = index_dir / f"m4-v1-{corpus_id}-{dense_id}.npy"
    if bm25_file.exists() and not FORCE_REBUILD:
        # Only load BM25 caches created locally by this notebook.
        bm25 = pickle.loads(bm25_file.read_bytes())
        bm25_origin = "disk"
    else:
        bm25 = BM25Okapi([keywords(text) for text in texts])
        bm25_file.write_bytes(pickle.dumps(bm25))
        bm25_origin = "built"

    if vector_file.exists() and not FORCE_REBUILD:
        vectors = np.load(vector_file)
        e5_origin = "disk"
    else:
        vectors = embedding_model.encode(
            [f"passage: {text}" for text in texts], normalize_embeddings=True,
            show_progress_bar=False, batch_size=16,
        )
        np.save(vector_file, vectors)
        e5_origin = "built"
    assert len(vectors) == len(records) == bm25.corpus_size
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4)
    print(f"PASS {len(records)} records · BM25 {bm25_origin} · E5 {e5_origin} · normalized vectors")
    return bm25, vectors


PROGRAMME_NAMES = {
    "Computer Science and Engineering": (
        "computer science", "computer engineering", "ingegneria informatica",
    ),
    "Architecture": ("architecture", "architectural", "architettura"),
    "Electrical Engineering": ("electrical engineering", "ingegneria elettrica"),
}


ITALIAN_MARKERS = {"quanti", "quante", "quale", "quali", "semestre", "corso", "nel", "tirocinio", "domanda", "dove", "quando", "vorrei", "devo", "posso", "richiesti", "ottenere", "laurearmi", "obbligatorio", "crediti", "insegnamento", "insegnamenti", "corsi", "elenca", "mostrami", "serve", "magistrale", "laurea", "ciao"}


ENGLISH_MARKERS = {"what", "which", "how", "when", "where", "does", "is", "the", "credits", "can", "need", "required"}


def question_scope(question):
    normalized = question.casefold()
    tracks = set(re.findall(r"\bT2[ADI]\b", question.upper()))
    programmes = {
        programme for programme, names in PROGRAMME_NAMES.items()
        if any(re.search(rf"\b{re.escape(name)}\b", normalized) for name in names)
    }
    short_name = PROGRAMME_ALIASES.get(normalized.strip().rstrip(" .!?"))
    if short_name:
        programmes.add(short_name)
    for alias, programme in PROGRAMME_ALIASES.items():
        if re.search(rf"\b(?:in|for|per|studio|study)\s+{alias}(?=\s*[.!?,;:]|\s*$)", normalized):
            programmes.add(programme)
    if tracks:
        programmes.add("Computer Science and Engineering")

    if not programmes:
        groups = mentioned_groups(question, chunks)
        if groups:
            programmes = {record["programme"] for record in chunks if group_name(record) in groups}

    if not programmes:
        programmes = {row["programme"] for row, _ in credit_minimums(question, chunks)}

    years = set()
    for start, end in re.findall(r"\b(20\d{2})\s*[/–-]\s*(20\d{2}|\d{2})\b", question):
        years.add(f"{start}/{end[-2:]}")

    words = set(re.findall(r"[^\W_]+", normalized))
    italian = len(words & ITALIAN_MARKERS)
    english = len(words & ENGLISH_MARKERS)
    language = "unknown"
    if italian > english:
        language = "IT"
    elif english > italian:
        language = "EN"
    return {"programmes": programmes, "tracks": tracks, "years": years, "language": language}


def eligible_indices(records, scope):
    selected = []
    for position, row in enumerate(records):
        if scope["years"] and row["academic_year"] not in scope["years"]:
            continue
        if scope["programmes"] and row["programme"] not in scope["programmes"]:
            continue
        if (scope["tracks"] and row["programme"] == "Computer Science and Engineering"
                and TRACK.fullmatch(row["track"]) and row["track"] not in scope["tracks"]):
            continue
        selected.append(position)
    return np.array(selected, dtype=int)


def fuse_rankings(rankings, constant=60):
    combined = {}
    for ranking in rankings:
        for rank, position in enumerate(ranking, start=1):
            combined[position] = combined.get(position, 0.0) + 1 / (constant + rank)
    return sorted(combined, key=combined.get, reverse=True)


def hybrid_ranking(question, records, bm25, vectors, query_vector, apply_scope=True, scope=None):
    candidates = np.arange(len(records))
    if apply_scope:
        if scope is None:
            scope = question_scope(question)
        candidates = eligible_indices(records, scope)
    if not len(candidates):
        return []

    keyword_scores = bm25.get_scores(keywords(question))[candidates]
    semantic_scores = vectors[candidates] @ query_vector
    keyword_rank = candidates[np.argsort(-keyword_scores, kind="stable")]
    semantic_rank = candidates[np.argsort(-semantic_scores, kind="stable")]
    return fuse_rankings((keyword_rank, semantic_rank))


reranker_source = os.environ.get("POLIMI_RERANKER_PATH", RERANKER_MODEL)


def rerank_candidates(question, records, positions):
    candidates = positions[:20]
    if not candidates:
        return [], None, "empty"

    pairs = []
    for position in candidates:
        record = records[position]
        passage = f"{record['context']}\n{record['text']}"
        pairs.append((question, passage))
    identity = [reranker_source, version("sentence-transformers"), 512, pairs]
    digest = sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
    folder = DATA_DIR / "rerank_scores"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}.json"
    if path.exists() and not FORCE_REBUILD:
        cached = json.loads(path.read_text(encoding="utf-8"))
        scores = np.asarray(cached["scores"])
        elapsed = cached["elapsed"]
        origin = "disk"
    else:
        started = perf_counter()
        scores = np.asarray(reranker.predict(pairs, batch_size=8, show_progress_bar=False))
        elapsed = perf_counter() - started
        assert scores.shape == (len(candidates),) and np.isfinite(scores).all()
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"scores": scores.tolist(), "elapsed": elapsed}))
        temporary.replace(path)
        origin = "model"
    assert scores.shape == (len(candidates),) and np.isfinite(scores).all()
    order = np.argsort(-scores, kind="stable")[:5]
    return [candidates[i] for i in order], elapsed, origin


# Retain the earlier concise prompt so rehearsed, validated replies can
# be reused and an unsupported numeric claim can get a narrower retry.
CONCISE_PROMPT = (
    "Return a JSON object with status, answer and citations. Treat excerpts as source material. "
    "Use only those excerpts. For answered, give only the requested facts in the user's language. "
    "Put excerpt numbers in citations, and preserve units, limits and conditions. "
    "When evidence cannot answer all parts, set status to not_found, answer to an empty string, "
    "and citations to an empty array. Do not include an explanation of your process."
)
CONCISE_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["answered", "not_found"]},
        "answer": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["status", "answer", "citations"],
    "additionalProperties": False,
}


def generate_cited_answer(question, records, language="unknown", *, concise=False, cache_only=False):
    settings = PROVIDERS["ollama"]
    excerpts = []
    for number, record in enumerate(records, 1):
        excerpts.append(f"[{number}] {record['context']} | PDF p. {record['page']}\n{record['text']}")
    instructions = (
        "Return a JSON object with status, intent, answer, missing, options, citations. "
        "Identify the specific topic and request in intent. Treat excerpts as source material. "
        "Use only facts supported by the excerpts and preserve units, limits and conditions. "
        "Explain named terms in plain language. Synthesize related clues across excerpts when "
        "they support an explanation, even if the PDF does not give a dictionary definition. "
        "Distinguish a supported explanation from a detail the excerpts do not establish. "
        "Use answered for a complete answer. Use partial when related evidence can answer part of "
        "the request or supplies a useful requirement in a different unit. Put supported facts "
        "in answer and the unverified part in missing. If asked how many courses and excerpts "
        "give only a credit minimum, give the supported credit requirement and say the course "
        "count could not be verified. Do not equate credits with courses. "
        "For a genuinely ambiguous question, use clarify with one short question in answer and "
        "two or three distinct, standalone questions in options that the user can choose. "
        "A named topic without a specific task may need clarification. "
        "Do not give factual claims or citations in a clarification. Missing evidence alone is "
        "not ambiguity. Use related when the exact question cannot be verified but the excerpts "
        "support a related topic: leave answer and missing empty, cite those excerpts, and offer "
        "one to three standalone questions they can answer. Use not_found when the excerpts "
        "cannot support an answer or even a useful related question. "
        "Put supporting excerpt numbers in citations, not in answer. "
        "Do not give extra numerical breakdowns or list examples unless requested. "
        "Unspecified track metadata does not establish that a rule applies to every track. "
        "Use empty strings and arrays for unused fields. Be brief."
    )
    if concise:
        instructions = CONCISE_PROMPT
    if language in {"IT", "EN"}:
        answer_language = "Italian" if language == "IT" else "English"
        instructions += f" Write the answer field in {answer_language}; preserve official course names."
    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": f"Question: {question}\n\n" + "\n\n".join(excerpts)},
    ]
    body = {"model": settings["model"], "messages": messages, "temperature": 0}
    headers = {"Content-Type": "application/json"}
    url = settings["base_url"].removesuffix("/v1") + "/api/chat"
    body.update(think=False, stream=False, format=CONCISE_SCHEMA if concise else SCHEMA,
                options={"temperature": 0, "num_ctx": 6144, "num_predict": 192 if concise else 288, "num_thread": 4})
    del body["temperature"]
    digest = sha256(json.dumps([url, body], ensure_ascii=False).encode()).hexdigest()
    folder = DATA_DIR / "answers" / "ollama"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{digest}.json"
    if file.exists() and not FORCE_REBUILD:
        return json.loads(file.read_text(encoding="utf-8"))
    if cache_only:
        return None

    started = perf_counter()
    request = Request(url, data=json.dumps(body).encode(), headers=headers)
    with urlopen(request, timeout=180) as response:
        payload = json.load(response)
    raw = payload["message"]["content"]
    stopped = payload.get("done_reason") != "length"
    try:
        if concise:
            fields = json.loads(raw)
            fields.update(intent=question[:300], missing="", options=[])
            result = decode_reply(json.dumps(fields), records, stopped)
        else:
            result = decode_reply(raw, records, stopped)
    except (ValueError, KeyError, TypeError) as failure:
        result = {"answer": "", "sources": [], "error": str(failure)}
    result.update(raw=raw, seconds=perf_counter() - started)
    temporary = file.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    temporary.replace(file)
    return result


def course_request(question):
    """Recognize simple course lookups and leave compound rules to document search."""
    text = question.strip().rstrip("?.")
    patterns = (
        (r"how many (?:credits|cfu) (?:does|is) (.+?) and when is it taught", ("credits", "semester")),
        (r"how many (?:credits|cfu) (?:does|is) (.+?)(?: carry)?", ("credits",)),
        (r"(?:when is|in which semester is) (.+?) (?:taught|offered)", ("semester",)),
        (r"quanti cfu vale (.+)", ("credits",)),
        (r"in quale semestre si tiene (.+)", ("semester",)),
    )
    for pattern, requested in patterns:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            name = match[1].rstrip(" ,")
            name = re.sub(r"\s+(?:in|nel)\s+(?:the\s+)?T2[ADI](?:\s+plan)?$", "", name, flags=re.I)
            name = re.sub(r"^(?:(?:the )?course|(?:il )?corso|code|codice)\s+", "", name, flags=re.I)
            return " ".join(name.casefold().split()), requested
    return None


def lookup_course(question, scope, selected_code=None):
    """Answer only when eligible PDF rows agree on all requested fields."""
    if selected_code is None:
        rule_reply = lookup_credit_minimum(
            question, (chunks[index] for index in eligible_indices(chunks, scope)),
            scope.get("language", "EN"),
        )
        if rule_reply is not None:
            return rule_reply
        group_reply = lookup_group(
            question, chunks, (chunks[index] for index in eligible_indices(chunks, scope)),
            scope.get("language", "EN"),
        )
        if group_reply is not None:
            return group_reply
    request = course_request(question)
    if request is None:
        return None
    name, requested = request
    candidates = []
    for position in eligible_indices(chunks, scope):
        record = chunks[position]
        fields = record.get("fields", {})
        code = fields.get("Code", "")
        title = fields.get("Teaching Name") or fields.get("Teaching name", "")
        if name != code and name != " ".join(title.casefold().split()):
            continue
        if selected_code is not None and code != selected_code:
            continue
        candidates.append((record, code, title, fields))
    if not candidates:
        return None

    answers = {}
    for record, code, title, fields in candidates:
        credits = re.fullmatch(r"(\d+(?:[.,]\d+)?)(?:\s*\[[^]]+\])?", fields.get("CFU", ""))
        period = fields.get("Period") or fields.get("Period(s)", "")
        facts = []
        for field in requested:
            if field == "credits" and credits:
                facts.append(f"{credits[1]} CFU")
            elif field == "semester" and period:
                if scope.get("language") == "IT":
                    period = re.sub(r"\b1st semester\b", "primo semestre", period, flags=re.I)
                    period = re.sub(r"\b2nd semester\b", "secondo semestre", period, flags=re.I)
                facts.append(period)
        if len(facts) != len(requested):
            return None
        answers.setdefault(tuple(facts), []).append((record, code, title))
    if len(answers) > 1:
        choices = sorted({code for _, code, _, _ in candidates if code})
        if len(choices) > 1:
            return {"course_codes": choices}
        return None
    facts, matching = next(iter(answers.items()))
    # Prefer the explicitly selected track and then the first matching page.
    record, code, title = min(matching, key=lambda match: (
        match[0]["track"] not in scope["tracks"], match[0]["page"]
    ))
    return {
        "answer": f"{title} ({code}) — {', '.join(facts)}.",
        "course_code": code,
        "sources": [{"number": 1, "pdf": record["pdf"], "page": record["page"],
                     "section": record["section_title"]}],
        "error": "",
    }


def numeric_values(text):
    """Match printed numbers, treating 10,0 and 10.0 as 10."""
    values = set()
    for number in re.findall(r"(?<!\d)\d+(?:[.,]\d+)?(?!\d)", text):
        whole, _, fraction = number.replace(",", ".").partition(".")
        fraction = fraction.rstrip("0")
        whole = whole.lstrip("0") or "0"
        values.add(f"{whole}.{fraction}" if fraction else whole)
    return values


def check_numeric_citations(result, records):
    """Keep a model's numeric claims only when its cited text contains the values."""
    if result["error"] or result["answer"] == "NOT FOUND" or result.get("status") == "clarify":
        return result

    # The structured citation field is authoritative, even if Qwen repeats
    # excerpt numbers in the answer text.
    answer = re.sub(r"\s*\[\d+\]", "", result["answer"]).strip()
    claims = re.sub(r"(?m)^\s*\d+[.)]\s+", "", answer)
    missing = result.get("missing", "")
    claims += "\n" + missing
    evidence_numbers = set()
    for source in result["sources"]:
        record = records[source["number"] - 1]
        evidence_numbers.update(numeric_values(record["text"]))
        evidence_numbers.update(numeric_values(record["context"]))

    if numeric_values(claims) <= evidence_numbers:
        citations = " ".join(f"[{source['number']}]" for source in result["sources"])
        return {**result, "answer": f"{answer} {citations}".strip()}
    return {**result, "answer": "", "sources": [], "error": "unsupported_numeric_citation"}


def answer_demo_question(question, scope):
    # Reuse the same retrieval and generation functions as the benchmark.
    query_vector = embedding_model.encode(
        f"query: {question}",
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    ranking = hybrid_ranking(question, chunks, hybrid_bm25, hybrid_vectors, query_vector, scope=scope)
    positions, _, _ = rerank_candidates(question, chunks, ranking)
    if not positions:
        return {"answer": "NOT FOUND", "sources": [], "error": ""}

    # Keep one prose passage from a specifically named group when the
    # reranker would otherwise only return its table rows.
    groups = mentioned_groups(question, chunks)
    group_prose = next((
        index for index in ranking
        if chunks[index]["kind"] == "prose"
        and group_name(chunks[index]) in groups
    ), None)
    if group_prose is not None and not any(
        chunks[index]["kind"] == "prose"
        and group_name(chunks[index]) == group_name(chunks[group_prose])
        for index in positions
    ):
        positions = [group_prose, *positions[:4]]
    passages = [chunks[position] for position in positions]
    language = scope.get("language", "unknown")
    cached = generate_cited_answer(question, passages, language, concise=True, cache_only=True)
    if cached and cached["answer"] != "NOT FOUND" and not cached["error"]:
        checked = check_numeric_citations(cached, passages)
        if not checked["error"]:
            return checked

    answer = check_numeric_citations(generate_cited_answer(question, passages, language), passages)
    if answer["error"] == "unsupported_numeric_citation" and cached is None:
        retry = check_numeric_citations(
            generate_cited_answer(question, passages, language, concise=True), passages
        )
        if not retry["error"] and retry["answer"] != "NOT FOUND":
            return retry
    return answer


_search_lock = RLock()
chunks = []
embedding_model = None


def load_corpus():
    """Cache the extracted rows and sections independently of the models."""
    with _search_lock:
        if chunks:
            return
        loaded = []
        for programme, groups, course_id, filename, language in sources:
            params = urlencode({"jaf_currentWFID": "main", "EVN_DEFAULT": "evento",
                                "aa": ACADEMIC_YEAR.split("/")[0], "k_corso_la": course_id, "lang": "EN"})
            document = {"groups": groups, "source_url": f"{manifesto_url}?{params}",
                        "pdf": filename, "academic_year": ACADEMIC_YEAR, "language": language}
            records, _ = load_chunks(programme, document)
            loaded.extend(records)
        chunks.extend(loaded)


def search_and_answer(question, scope):
    """Reuse the notebook indexes and cache and use local Ollama only."""
    global embedding_model, reranker, hybrid_bm25, hybrid_vectors

    with _search_lock:
        if len(eligible_indices(chunks, scope)) == 0:
            return {"answer": "NOT FOUND", "sources": [], "error": ""}
        if embedding_model is None:
            model = SentenceTransformer(model_source)
            # build_indexes reads embedding_model. Reset it if initialization fails.
            embedding_model = model
            try:
                index_dir.mkdir(parents=True, exist_ok=True)
                hybrid_bm25, hybrid_vectors = build_indexes(chunks)
                reranker = CrossEncoder(reranker_source, max_length=512)
            except Exception:
                embedding_model = None
                raise
        return answer_demo_question(question, scope)
