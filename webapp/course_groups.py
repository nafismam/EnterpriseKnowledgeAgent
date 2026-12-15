"""Count and filter named course-group tables without using generation."""

import re
from decimal import Decimal

GROUP_HEADING = re.compile(r"Teachings of the (.+?) Group", re.IGNORECASE)
ACTION = re.compile(r"\b(?:how many|count|list|show me|elenca|quanti|quante|conta|mostrami)\b", re.IGNORECASE)
COURSES = re.compile(r"\b(?:courses?|insegnament[oi]|cors[oi])\b", re.IGNORECASE)
RULE = re.compile(r"\b(?:must|required|minimum|need|can i (?:take|choose|select)|allowed to|posso|devo|deve|minim[oi]|obbligatori[oi])\b", re.IGNORECASE)
CREDITS = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:cfu|ects|credits?|crediti)\b", re.IGNORECASE)
SEMESTER = re.compile(r"\b(?:(1st|2nd|first|second|primo|secondo|1|2)\s+semest(?:er|re)|semest(?:er|re)\s+([12]))\b", re.IGNORECASE)
ORDINAL = {"1st": 1, "2nd": 2, "first": 1, "second": 2, "primo": 1, "secondo": 2, "1": 1, "2": 2}


def group_name(record):
    match = GROUP_HEADING.fullmatch(record["section_title"].strip())
    return match[1].upper() if match else None


def mentioned_groups(question, records):
    groups = {name for record in records if (name := group_name(record))}
    return {
        name for name in groups
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", question, re.IGNORECASE)
    }


def requested_groups(question, records):
    """Recognize counts and lists of published groups, leaving rules to RAG."""
    if not ACTION.search(question) or not COURSES.search(question) or RULE.search(question):
        return set()
    return mentioned_groups(question, records)


def lookup_group(question, all_records, scoped_records, language):
    groups = requested_groups(question, all_records)
    if not groups:
        return None

    italian = language == "IT"
    result = {"error": "", "sources": [], "action": (
        "Consultate le tabelle dei gruppi." if italian else "Queried the course-group tables."
    )}
    if len(groups) != 1:
        result["answer"] = (
            "Indica un solo gruppo di insegnamenti." if italian else "Please ask about one course group at a time."
        )
        return result

    group = next(iter(groups))
    rows = [
        record for record in scoped_records
        if record["kind"] == "course_row" and group_name(record) == group
    ]
    if not rows:
        result["answer"] = (
            f"Non ho trovato la tabella del gruppo {group} nel regolamento selezionato."
            if italian else f"I couldn't find the {group} table in the selected regulations."
        )
        return result

    credit_filters = {Decimal(value.replace(",", ".")) for value in CREDITS.findall(question)}
    semester_filters = {ORDINAL[(before or after).lower()] for before, after in SEMESTER.findall(question)}
    unsupported = (
        len(credit_filters) > 1 or len(semester_filters) > 1
        or re.search(r"\b(?:at least|at most|more than|less than|almeno|al massimo|più di|meno di)\b", question, re.I)
        or (re.search(r"\bsemest(?:er|re)\b", question, re.I) and not semester_filters)
        or re.search(r"\b(?:taught in|in english|in italian|in inglese|in italiano|"
                     r"excluding|escludendo|first year|second year|primo anno|secondo anno)\b", question, re.I)
    )
    if unsupported:
        result["answer"] = (
            "Posso filtrare per un valore esatto di CFU e per il primo o il secondo semestre."
            if italian else "I can filter by one exact credit value and by the first or second semester."
        )
        return result

    courses = {}
    unknown = set()
    pages = {}
    for record in rows:
        fields = record["fields"]
        code = fields.get("Code", "")
        if not re.fullmatch(r"\d{6}", code):
            continue
        pages.setdefault((record["pdf"], record["page"]), record["section_title"])
        credit = re.match(r"\d+(?:[.,]\d+)?", fields.get("CFU", ""))
        period = fields.get("Period") or fields.get("Period(s)", "")
        periods = {ORDINAL[(before or after).lower()] for before, after in SEMESTER.findall(period)}
        if (credit_filters and credit and Decimal(credit[0].replace(",", ".")) not in credit_filters
                or semester_filters and periods and periods.isdisjoint(semester_filters)):
            continue
        if (credit_filters and not credit) or (semester_filters and not periods):
            unknown.add(code)
            continue
        title = fields.get("Teaching Name") or fields.get("Teaching name") or code
        courses.setdefault(code, title)

    if unknown - courses.keys() or not pages:
        result["answer"] = (
            "Non ho potuto verificare tutte le righe necessarie per il conteggio."
            if italian else "I couldn't verify all the table rows needed for that count."
        )
        return result

    filters = []
    if credit_filters:
        filters.append(f"{next(iter(credit_filters)):f} CFU")
    if semester_filters:
        first = next(iter(semester_filters)) == 1
        filters.append(("primo semestre" if first else "secondo semestre") if italian
                       else ("first semester" if first else "second semester"))
    details = f" ({', '.join(filters)})" if filters else ""
    if italian:
        noun = "insegnamento distinto" if len(courses) == 1 else "insegnamenti distinti"
        answer = f"Nel gruppo {group}{details}: {len(courses)} {noun} per codice."
    else:
        noun = "distinct course" if len(courses) == 1 else "distinct courses"
        answer = f"Group {group}{details}: {len(courses)} {noun} by course code."
    wants_count = re.search(r"\b(?:how many|quanti|quante)\b", question, re.IGNORECASE)
    wants_list = re.search(r"\b(?:list|show me|elenca|mostrami)\b", question, re.IGNORECASE)
    if wants_list and not wants_count and courses:
        answer += "\n\n" + "\n".join(f"{code} — {title}" for code, title in courses.items())
    result["answer"] = answer
    result["sources"] = [
        {"number": number, "pdf": pdf, "page": page, "section": section}
        for number, ((pdf, page), section) in enumerate(sorted(pages.items()), start=1)
    ]
    return result
