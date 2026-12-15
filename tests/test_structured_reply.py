"""Model reply validation for partial answers and actionable clarification."""

import json
import unittest

from webapp.reply import decode_reply


class StructuredReplyTests(unittest.TestCase):
    def setUp(self):
        self.records = [{"pdf": "regulations.pdf", "page": 7, "section_title": "Degree requirements"}]

    def decode(self, **fields):
        defaults = {
            "status": "answered", "intent": "Degree requirements", "answer": "", "missing": "",
            "options": [], "citations": [],
        }
        return decode_reply(json.dumps({**defaults, **fields}), self.records, True)

    def test_partial_keeps_citation_and_explicit_gap(self):
        reply = self.decode(
            status="partial", answer="The degree requires 120 ECTS.", citations=[1],
            missing="I could not verify a fixed number of courses.",
        )
        self.assertEqual(reply["sources"][0]["page"], 7)
        self.assertEqual(reply["status"], "partial")
        self.assertIn("fixed number", reply["missing"])

    def test_clarify_routes_only_question_options(self):
        reply = self.decode(
            status="clarify", answer="Which part of the internship rules are you interested in?",
            options=["Is the internship compulsory?", "When can I start the internship?"],
        )
        self.assertEqual(len(reply["options"]), 2)
        self.assertEqual(reply["sources"], [])
        with self.assertRaises(ValueError):
            self.decode(status="clarify", answer="Which aspect?", options=["It is compulsory."])

    def test_related_suggests_only_with_a_cited_passage(self):
        reply = self.decode(
            status="related", citations=[1], options=["How many ECTS does the degree require?"],
        )
        self.assertEqual(reply["sources"][0]["page"], 7)
        self.assertEqual(reply["options"], ["How many ECTS does the degree require?"])
        with self.assertRaises(ValueError):
            self.decode(status="related", options=["How many ECTS does the degree require?"])

    def test_refuses_unsubstantiated_or_invalid_citations(self):
        with self.assertRaises(ValueError):
            self.decode(status="partial", answer="120 ECTS.", missing="Course count unknown.")
        with self.assertRaises(ValueError):
            self.decode(answer="120 ECTS.", citations=[2])
        with self.assertRaises(ValueError):
            self.decode(status="partial", answer="120 ECTS.", citations=[1])
        self.assertEqual(self.decode(status="not_found")["answer"], "NOT FOUND")
