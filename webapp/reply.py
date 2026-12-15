"""Validate the model's structured regulation reply and resolve its citations."""

import json

STATUSES = ("answered", "partial", "clarify", "related", "not_found")
SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": list(STATUSES)},
        "intent": {"type": "string"},
        "answer": {"type": "string"},
        "missing": {"type": "string"},
        "options": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
        "citations": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["status", "intent", "answer", "missing", "options", "citations"],
    "additionalProperties": False,
}


def decode_reply(raw, records, stopped):
    if not stopped:
        raise ValueError("Output reached the generation limit")
    reply = json.loads(raw)
    if not isinstance(reply, dict):
        raise ValueError("Expected a JSON reply object")
    status = reply["status"]
    if status not in STATUSES:
        raise ValueError("Unknown reply status")

    fields = {}
    for key in ("intent", "answer", "missing"):
        value = reply[key]
        if not isinstance(value, str):
            raise ValueError(f"Invalid {key} field")
        fields[key] = value.strip()
    if not fields["intent"] or len(fields["intent"]) > 300:
        raise ValueError("Missing or invalid intent")

    options = reply["options"]
    if not isinstance(options, list) or len(options) > 3 or any(
        not isinstance(option, str) or not option.strip().endswith("?") or len(option) > 180
        for option in options
    ):
        raise ValueError("Invalid clarification options")
    options = list(dict.fromkeys(option.strip() for option in options))

    numbers = reply["citations"]
    if not isinstance(numbers, list) or any(
        type(number) is not int or not 1 <= number <= len(records) for number in numbers
    ):
        raise ValueError("Citation outside the supplied excerpts")

    answer = fields["answer"]
    missing = fields["missing"]
    if status in {"answered", "partial"}:
        if not answer or not numbers or (status == "partial" and not missing):
            raise ValueError("A factual reply requires evidence and must identify any gap")
    elif status == "clarify":
        if not answer.endswith("?") or len(options) < 2 or numbers or missing:
            raise ValueError("A clarification requires one question and at least two options")
    elif status == "related":
        if answer or missing or not numbers or not options:
            raise ValueError("Related suggestions require a source and at least one follow-up question")
    elif answer or numbers or options or missing:
        raise ValueError("An abstention cannot include an answer")

    sources = []
    for number in dict.fromkeys(numbers):
        record = records[number - 1]
        sources.append({
            "number": number, "pdf": record["pdf"], "page": record["page"],
            "section": record["section_title"],
        })
    return {
        "status": status, "intent": fields["intent"], "answer": answer or "NOT FOUND",
        "missing": missing, "options": options, "sources": sources, "error": "",
    }
