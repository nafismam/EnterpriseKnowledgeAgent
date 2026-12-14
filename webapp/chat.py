"""Shared chat service for terminal and browser sessions."""

from . import agent


class PolimiChat:
    """Keep one conversation and use the same search engine as the web chat."""

    def __init__(self):
        # Import the retrieval dependencies only when opening a chat.
        from . import polimi_search

        self.search = polimi_search
        self.search.load_corpus()
        self.reset()

    def reset(self):
        self.state = agent.new_conversation()

    def ask(self, message):
        message = message.strip()
        if not message:
            return agent.clarification("Enter a question about the study regulations.", "Waiting for a question.")
        return agent.respond(
            message,
            self.state,
            self.search.question_scope,
            self.search.PROGRAMME_NAMES,
            self.search.lookup_course,
            self.search.search_and_answer,
        )
