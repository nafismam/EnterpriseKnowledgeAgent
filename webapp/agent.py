"""Handle one turn of the regulations chat."""

from urllib.error import URLError


def new_conversation():
    return {"programme": None, "pending_question": None, "course_codes": []}


def clarification(message, action):
    return {"answer": message, "action": action, "sources": []}


def respond(message, state, question_scope, programme_names, lookup_course, search):
    """Use a browser session's context and choose the next action."""
    scope = question_scope(message)
    pending = state["pending_question"]
    programme = state["programme"]
    course_codes = state["course_codes"]
    selected_code = None

    if course_codes:
        if message not in course_codes:
            return clarification("Please choose a course code: " + ", ".join(course_codes), "Asked for the course code.")
        selected_code = message
        scope = question_scope(pending)
    elif len(scope["programmes"]) == 1:
        programme = next(iter(scope["programmes"]))
    elif scope["programmes"] or pending is not None:
        programme = None

    if programme is None:
        if pending is None:
            state["pending_question"] = message
        options = ", ".join(programme_names)
        return clarification(f"Which programme do you mean? {options}.", "Asked for the programme.")

    scope["programmes"] = {programme}
    question = pending or message
    if pending is not None:
        original_scope = question_scope(pending)
        scope["years"] = scope["years"] or original_scope["years"]
        if programme == "Computer Science and Engineering":
            scope["tracks"] = scope["tracks"] or original_scope["tracks"]

    state["programme"] = programme
    reply = lookup_course(question, scope, selected_code)
    if reply is not None and "course_codes" in reply:
        state["pending_question"] = question
        state["course_codes"] = reply["course_codes"]
        return clarification("Which course code do you mean? " + ", ".join(reply["course_codes"]),
                             "Asked for the course code.")

    if reply is None:
        search_question = question
        if programme not in question_scope(question)["programmes"]:
            search_question = f"{question} Programme: {programme}."
        try:
            reply = search(search_question, scope)
        except (URLError, TimeoutError):
            return clarification("The local model could not respond. Check that Ollama is running and Qwen3 8B is installed.",
                                 "Tried to search the regulations.")
        action = f"Searched the {programme} regulations."
    else:
        action = f"Read a course table in the {programme} regulations."

    state.update(pending_question=None, course_codes=[])
    if reply["error"]:
        return clarification("I couldn't verify the model's reply.", action)
    if reply["answer"] == "NOT FOUND":
        return clarification("I couldn't find enough evidence in the loaded regulations.", action)
    return {"answer": reply["answer"], "action": action, "sources": reply["sources"]}
