"""Credit rules are taken from the cited passage."""

import unittest
from webapp.credit_rules import lookup_credit_minimum


class CreditRulesTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "kind": "prose", "track": "T2A", "programme": "Programme",
            "pdf": "regulations.pdf", "page": 40, "section_title": "Rules",
            "text": "almeno 55 cfu complessivi nei Gruppi TABA e TABB,\n di cui almeno 45 cfu dal gruppo TABA",
        }

    def test_extracts_the_source_values(self):
        reply = lookup_credit_minimum("How many TABA ects do I need to take?", [self.row], "EN")
        self.assertIn("45 ECTS from TABA", reply["answer"])
        self.assertIn("55 ECTS across TABA and TABB", reply["answer"])
        self.assertEqual(reply["sources"][0]["page"], 40)

    def test_does_not_override_other_questions_or_conflicting_rules(self):
        for question in (
            "How many courses are listed in TABA?",
            "What is the total ECTS in TABA?",
            "How many TABA ECTS do I need if I already took a course?",
        ):
            self.assertIsNone(lookup_credit_minimum(question, [self.row], "EN"))
        different = {**self.row, "text": self.row["text"].replace("45", "40")}
        self.assertIsNone(lookup_credit_minimum("Minimum TABA credits?", [self.row, different], "EN"))
