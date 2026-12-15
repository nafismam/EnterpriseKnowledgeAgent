"""Regression cases for course-group counts and exact filters."""

import unittest

from webapp.course_groups import lookup_group


def course(code, page, credits="5.0", period="2nd semester", group="TABA"):
    return {
        "section_title": f"Teachings of the {group} Group",
        "pdf": "regulations.pdf",
        "page": page,
        "kind": "course_row",
        "fields": {"Code": code, "Teaching Name": f"Course {code}", "CFU": credits, "Period": period},
    }


class CourseGroupTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            course("095903", 19, period="1st semester"),
            course("097683", 19),
            course("097683", 20),
            course("053879", 20, credits="10.0 [5.0]"),
            course("056892", 20, group="TABB"),
        ]

    def lookup(self, question, language="EN", scoped=None):
        rows = self.rows if scoped is None else scoped
        return lookup_group(question, self.rows, iter(rows), language)

    def test_count_deduplicates_and_cites_all_pages(self):
        reply = self.lookup("How many distinct courses are listed in TABA?")
        self.assertIn("3 distinct courses", reply["answer"])
        self.assertEqual([source["page"] for source in reply["sources"]], [19, 20])

    def test_filter_both_fields_and_exclude_bracketed_credit_annotation(self):
        reply = self.lookup("Elenca i corsi del gruppo TABA da 5 CFU del secondo semestre.", "IT")
        self.assertIn("1 insegnamento", reply["answer"])
        self.assertIn("097683", reply["answer"])
        self.assertNotIn("053879", reply["answer"])
        self.assertNotIn("095903", reply["answer"])

    def test_rule_questions_and_unsupported_filters(self):
        self.assertIsNone(self.lookup("How many courses must I take from TABA?"))
        self.assertIsNone(self.lookup("How many courses can I take from TABA?"))
        self.assertIn("one exact credit", self.lookup("List courses in TABA worth at least 5 CFU")["answer"])
        self.assertIn("one exact credit", self.lookup("List courses in TABA taught in English")["answer"])

    def test_unavailable_year_and_missing_filter_values(self):
        reply = self.lookup("How many courses are in TABA in 2024/25?", scoped=[])
        self.assertIn("couldn't find", reply["answer"])
        rows = [course("095903", 19, credits="")]
        self.assertIn("couldn't verify", self.lookup("List courses in TABA worth 5 CFU.", scoped=rows)["answer"])
