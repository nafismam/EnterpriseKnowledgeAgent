"""Handle one turn of the regulations chat."""

import re
from urllib.error import URLError


PROGRAMME_ALIASES = {
    "cs": "Computer Science and Engineering",
    "computer": "Computer Science and Engineering",
    "arch": "Architecture",
    "electrical": "Electrical Engineering",
}


def new_conversation():
    return {
        "programme": None, "pending_question": None, "course_codes": [],
        "tracks": set(), "last_course": None, "language": "EN",
    }


def clarification(message, action, options=()):
    reply = {"answer": message, "action": action, "sources": []}
    if options:
        reply.update(status="clarify", options=list(options))
    return reply


def respond(message, state, question_scope, programme_names, lookup_course, search):
    """Choose the next action using this session's programme and course context."""
    follow_up = message.casefold().rstrip("? .")
    italian_follow_up = re.fullmatch(r"(?:e )?(?:quando si tiene|in quale semestre si tiene|in che semestre si tiene)", follow_up)
    field = re.fullmatch(
        r"(?:and )?(?:when is it (?:taught|offered)|in which semester is it taught|what about the semester)",
        follow_up,
    )
    if state["last_course"] and (italian_follow_up or field):
        code = state["last_course"]
        message = f"In quale semestre si tiene {code}" if italian_follow_up else f"In which semester is {code} taught"
    scope = question_scope(message)
    # An opening topic switch names the target of the follow-up. Later
    # references to other programmes may only be points of comparison.
    topic = re.match(
        r"^(?:and\s+)?(?:what about|how about|check|e per|per quanto riguarda)"
        r"\s+([^?!:.,]+)(?:[?!:.,](?:\s|$)|$)",
        message,
        re.I,
    )
    focus = question_scope(topic[1]) if topic else None
    if focus and len(focus["programmes"]) == 1:
        scope["programmes"] = focus["programmes"]
        scope["tracks"] = focus["tracks"] or scope["tracks"]
    else:
        focus = None
    pending = state["pending_question"]
    original_scope = question_scope(pending) if pending else scope
    language = original_scope["language"]
    if language != "unknown":
        state["language"] = language
    scope["language"] = state["language"]

    def say(english, italian):
        return italian if state["language"] == "IT" else english

    programme = state["programme"]
    course_codes = state["course_codes"]
    selected_code = None

    if course_codes:
        code_reply = re.fullmatch(r"(?:course code |code |codice )?(\d{6})[.!]?", message, re.I)
        if code_reply is None or code_reply[1] not in course_codes:
            return clarification(say("Please choose a course code: ", "Scegli un codice del corso: ") + ", ".join(course_codes), say("Asked for the course code.", "Richiesto il codice del corso."), course_codes)
        selected_code = code_reply[1]
        scope = {**original_scope, "language": state["language"]}
    elif len(scope["programmes"]) == 1:
        programme = next(iter(scope["programmes"]))
    elif scope["programmes"] or pending is not None:
        programme = None

    if programme is None:
        if pending is None:
            state["pending_question"] = message
            state["last_course"] = None
        options = ", ".join(programme_names)
        return clarification(say(f"Which programme do you mean? {options}.", f"A quale corso di laurea ti riferisci? {options}."), say("Asked for the programme.", "Richiesto il corso di laurea."), programme_names)

    label = message.casefold().rstrip(" .!?")
    programme_labels = set(programme_names[programme]) | {programme.casefold()}
    if focus and topic.end() == len(message):
        label = topic[1].casefold().strip()
    if pending is None and (label in programme_labels or PROGRAMME_ALIASES.get(label) == programme):
        state.update(programme=programme, tracks=set(), last_course=None)
        return clarification(say(f"What would you like to know about {programme}?", f"Cosa vuoi sapere su {programme}?"), say("Selected the programme.", "Corso di laurea selezionato."))

    scope["programmes"] = {programme}
    question = pending or message
    if pending is not None:
        scope["years"] = scope["years"] or original_scope["years"]
        if programme == "Computer Science and Engineering":
            scope["tracks"] = scope["tracks"] or original_scope["tracks"]

    if programme == "Computer Science and Engineering" and programme == state["programme"]:
        scope["tracks"] = scope["tracks"] or state["tracks"]
    state["programme"] = programme
    state["tracks"] = scope["tracks"] if programme == "Computer Science and Engineering" else set()
    state["last_course"] = None
    reply = lookup_course(question, scope, selected_code)
    if reply is not None and "course_codes" in reply:
        state["pending_question"] = question
        state["course_codes"] = reply["course_codes"]
        return clarification(say("Which course code do you mean? ", "A quale codice del corso ti riferisci? ") + ", ".join(reply["course_codes"]),
                             say("Asked for the course code.", "Richiesto il codice del corso."), reply["course_codes"])

    if reply is None:
        search_question = question
        if focus or programme not in question_scope(question)["programmes"]:
            label = say("Programme", "Corso di laurea")
            search_question = f"{question} {label}: {programme}."
        try:
            reply = search(search_question, scope)
        except (URLError, TimeoutError):
            return clarification(say("The local model could not respond. Check that Ollama is running and Qwen3 8B is installed.", "Il modello locale non ha risposto. Verifica che Ollama sia in esecuzione e che Qwen3 8B sia installato."),
                                 say("Tried to search the regulations.", "Tentativo di ricerca nel regolamento."))
        action = say(f"Searched the {programme} regulations.", f"Consultato il regolamento di {programme}.")
    else:
        state["last_course"] = reply.get("course_code")
        action = reply.get("action") or say(f"Read a course table in the {programme} regulations.", f"Consultata la tabella degli insegnamenti di {programme}.")

    state.update(pending_question=None, course_codes=[])
    if reply["error"] == "unsupported_numeric_citation":
        return clarification(say("I couldn't verify all the numbers from the cited passages.", "Non ho potuto verificare tutti i numeri nei passaggi citati."), action)
    if reply["error"]:
        return clarification(say("I couldn't verify the model's reply.", "Non ho potuto verificare la risposta del modello."), action)
    status = reply.get("status", "answered")
    if status == "related":
        result = {
            "status": status, "action": action, "sources": reply["sources"],
            "answer": say(
                "I couldn't verify the exact answer. I found related passages. Which question would you like to explore?",
                "Non ho potuto verificare la risposta esatta. Ho trovato dei passaggi pertinenti. Quale domanda vuoi approfondire?",
            ),
        }
    elif reply["answer"] == "NOT FOUND":
        result = clarification(say("I couldn't find enough evidence in the loaded regulations.", "Non ho trovato informazioni sufficienti nei regolamenti caricati."), action)
        result["status"] = "not_found"
    else:
        result = {"answer": reply["answer"], "action": action, "sources": reply["sources"], "status": status}
    for key in ("intent", "missing", "options"):
        if reply.get(key):
            result[key] = reply[key]
    return result
