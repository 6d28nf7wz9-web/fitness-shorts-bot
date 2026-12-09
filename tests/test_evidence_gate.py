"""Every line must be traced to a sentence the cited paper actually wrote.

The appetite episode of 2026-12-09 cited a review whose own conclusion says the
appetite evidence was not sufficient, and nothing in the pipeline compared the
two. These are the rules that now stand in front of staging and publishing.
"""

import unittest

import quality_check

ABSTRACT = (
    "BACKGROUND: Starchy foods affect metabolism. METHODS: 25 crossover trials. "
    "RESULTS: intact particles lowered postprandial glucose. "
    "CONCLUSIONS: The manipulation of microstructures may improve postprandial glycemia, "
    "and sufficient evidence was not found for appetite."
)


def script(claims=None, conclusion=None, references=None):
    return {
        "title": "Why starch structure matters",
        "scenes": [{"narration": "One."}, {"narration": "Two."}],
        "sources": ["34049391"],
        "references": references
        if references is not None
        else [{"pmid": "34049391", "abstract": ABSTRACT,
               "conclusion": conclusion if conclusion is not None
               else "The manipulation of microstructures may improve postprandial glycemia, and sufficient evidence was not found for appetite."}],
        "claims": claims
        if claims is not None
        else [
            {"scene": 1, "pmid": "34049391", "quote": "intact particles lowered postprandial glucose"},
            {"scene": 2, "pmid": "34049391", "quote": "The manipulation of microstructures may improve postprandial glycemia"},
        ],
    }


class EvidenceGate(unittest.TestCase):
    def test_a_traced_script_passes(self):
        self.assertEqual(quality_check.evidence_problems(script()), [])

    def test_a_missing_conclusion_is_refused(self):
        problems = quality_check.evidence_problems(script(conclusion=""))
        self.assertTrue(any("conclusion is not quoted" in p for p in problems), problems)

    def test_a_conclusion_the_abstract_does_not_contain_is_refused(self):
        problems = quality_check.evidence_problems(script(conclusion="Starch cures hunger."))
        self.assertTrue(any("does not appear in the stored abstract" in p for p in problems), problems)

    def test_a_quote_the_paper_does_not_contain_is_refused(self):
        claims = [{"scene": 1, "pmid": "34049391", "quote": "starch switches off hunger"},
                  {"scene": 2, "pmid": "34049391", "quote": "intact particles lowered postprandial glucose"}]
        problems = quality_check.evidence_problems(script(claims=claims))
        self.assertTrue(any("does not contain" in p for p in problems), problems)

    def test_an_untraced_scene_is_refused(self):
        claims = [{"scene": 1, "pmid": "34049391", "quote": "intact particles lowered postprandial glucose"}]
        problems = quality_check.evidence_problems(script(claims=claims))
        self.assertTrue(any("Scene 2 is not traced" in p for p in problems), problems)

    def test_a_pmid_outside_the_sources_list_is_refused(self):
        claims = [{"scene": 1, "pmid": "99999999", "quote": "intact particles lowered postprandial glucose"},
                  {"scene": 2, "pmid": "34049391", "quote": "intact particles lowered postprandial glucose"}]
        problems = quality_check.evidence_problems(script(claims=claims))
        self.assertTrue(any("not in the sources list" in p for p in problems), problems)

    def test_a_script_with_no_cited_paper_is_refused(self):
        problems = quality_check.evidence_problems({"title": "x", "scenes": [{"narration": "y"}]})
        self.assertTrue(problems)


if __name__ == "__main__":
    unittest.main()
