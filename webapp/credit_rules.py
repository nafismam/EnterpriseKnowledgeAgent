"""Read paired credit minimums from the regulations text."""

import re

REQUEST = re.compile(
    r"\b(?:minimum|at least|need|required|must|should|minim[oi]|almeno|devo|servono|richiest[io])\b",
    re.I,
)
CREDITS = re.compile(r"\b(?:ects|cfu|credits?|crediti)\b", re.I)
OTHER_TASK = re.compile(r"\b(?:list|elenca|total value|sum|how many courses|quanti corsi)\b", re.I)
CONDITION = re.compile(r"\b(?:if|without|instead|except|unless|se|senza|eccetto)\b", re.I)
PAIR = re.compile(
    r"\balmeno (\d+(?:[.,]\d+)?) cfu complessivi nei gruppi (\w+) e (\w+), "
    r"di cui almeno (\d+(?:[.,]\d+)?) cfu dal gruppo (\w+)\b",
    re.I,
)


def credit_minimums(question, records):
    """Yield sourced paired minimums relevant to this credit question."""
    if (not REQUEST.search(question) or not CREDITS.search(question)
            or CONDITION.search(question) or OTHER_TASK.search(question)):
        return
    words = set(re.findall(r"\w+", question.upper()))
    for record in records:
        if record["kind"] != "prose":
            continue
        for match in PAIR.finditer(" ".join(record["text"].split())):
            total, first, second, minimum, individual = match.groups()
            first, second, individual = first.upper(), second.upper(), individual.upper()
            if individual in {first, second} and words.intersection({first, second}):
                yield record, (total, first, second, minimum, individual)


def lookup_credit_minimum(question, records, language):
    matches = list(credit_minimums(question, records))
    if not matches:
        return None
    record, rule = matches[0]
    # Different tracks or totals require clarification or an ordinary search.
    if any((row["programme"], row["track"], values) != (record["programme"], record["track"], rule)
           for row, values in matches[1:]):
        return None

    total, first, second, minimum, individual = rule
    track = record["track"]
    if language == "IT":
        answer = (
            f"Nel piano {track} servono almeno {minimum} CFU dal gruppo {individual} "
            f"e almeno {total} CFU complessivi tra {first} e {second}."
        )
        action = "Consultati i vincoli sui crediti del piano di studi."
    else:
        answer = (
            f"For {track}, you need at least {minimum} ECTS from {individual} "
            f"and at least {total} ECTS across {first} and {second} combined."
        )
        action = "Read the study-plan credit requirements."
    source = {"number": 1, "pdf": record["pdf"], "page": record["page"],
              "section": record["section_title"]}
    return {"answer": answer, "sources": [source], "error": "", "action": action}
