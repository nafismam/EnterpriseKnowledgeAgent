"""Focused follow-ups use the programme named at the start."""

import re
import unittest

from webapp.agent import PROGRAMME_ALIASES, new_conversation, respond


class ProgrammeRoutingTests(unittest.TestCase):
    def test_comparison_does_not_override_follow_up_target(self):
        names = {
            "Architecture": ("architecture",),
            "Electrical Engineering": ("electrical engineering",),
        }

        def scope(question):
            text = question.casefold()
            programmes = {
                name for name, aliases in names.items()
                if any(re.search(rf"\b{re.escape(alias)}\b", text) for alias in aliases)
            }
            alias = PROGRAMME_ALIASES.get(text.strip())
            if alias:
                programmes.add(alias)
            return {"programmes": programmes, "tracks": set(), "years": set(), "language": "EN"}

        searches = []

        def search(question, selected):
            searches.append((question, selected["programmes"]))
            return {"answer": "NOT FOUND", "sources": [], "error": ""}

        state = new_conversation()
        state["programme"] = "Architecture"
        reply = respond(
            "what about electrical? do i need to do an internship like architecture?",
            state, scope, names, lambda *_: None, search,
        )
        self.assertEqual(state["programme"], "Electrical Engineering")
        self.assertEqual(searches[0][1], {"Electrical Engineering"})
        self.assertTrue(searches[0][0].endswith("Programme: Electrical Engineering."))
        self.assertIn("Searched the Electrical Engineering", reply["action"])

        selection = respond("Check electrical", state, scope, names, lambda *_: None, search)
        self.assertIn("What would you like to know about Electrical Engineering?", selection["answer"])
        self.assertEqual(len(searches), 1)

        response = respond(
            "Compare Architecture and Electrical Engineering.",
            state, scope, names, lambda *_: None, search,
        )
        self.assertIn("Which programme", response["answer"])
        self.assertEqual(len(searches), 1)
