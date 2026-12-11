import unittest
from pathlib import Path

from research_sources import references_block, queries_for_topic, with_conclusion

ROOT = Path(__file__).resolve().parent.parent

class PubMedReferenceTests(unittest.TestCase):
    def test_reference_has_pubmed_link_and_pmid(self):
        block=references_block([{"pmid":"12345","title":"Resistance training review","journal":"Sports Medicine","year":"2024","doi":"10.1000/test","url":"https://pubmed.ncbi.nlm.nih.gov/12345/"}])
        self.assertIn("PMID: 12345",block)
        self.assertIn("https://pubmed.ncbi.nlm.nih.gov/12345/",block)
        self.assertIn("10.1000/test",block)

    def test_empty_sources_do_not_invent_references(self):
        self.assertEqual(references_block([]),"")

    def test_an_angle_naming_several_domains_asks_each_one(self):
        queries=queries_for_topic("a fresh question about natural progress, training, recovery, genetics, or supplement claims")
        self.assertGreater(len(queries),1)
        self.assertTrue(any("hypertrophy" in q or "training" in q for q in queries))
        self.assertLessEqual(len(queries),3)

    def test_an_unmatched_angle_still_asks_one_query(self):
        self.assertEqual(len(queries_for_topic("something else entirely")),1)


class ConclusionPreservationTests(unittest.TestCase):
    """A cut abstract must keep the sentence that says what the paper found."""

    def test_a_long_abstract_is_stored_whole(self):
        # The stored record is what quoted sentences are checked against, so it
        # must not be cut: a quote that crossed an old "[...]" marker could never
        # be verified and the whole script was refused (2026-12-11).
        abstract = ("RESULTS: " + "glucose fell in the pooled trials. " * 80
                    + "CONCLUSIONS: The manipulation of microstructures may improve glycemia, "
                      "and sufficient evidence was not found for appetite.")
        kept = with_conclusion(abstract)
        self.assertEqual(kept, abstract)
        self.assertIn("sufficient evidence was not found for appetite", kept)
        self.assertNotIn("[...]", kept)

    def test_a_short_abstract_is_untouched(self):
        abstract = "CONCLUSIONS: Protein at breakfast did not change total intake."
        self.assertEqual(with_conclusion(abstract), abstract)

    def test_an_abstract_without_a_conclusion_label_keeps_its_ending(self):
        abstract = "RESULTS: " + "hunger scores were unchanged. " * 100
        kept = with_conclusion(abstract)
        self.assertTrue(kept.endswith("hunger scores were unchanged."))


class WriterSeesTheConclusionTests(unittest.TestCase):
    def setUp(self):
        try:
            from gen_script import evidence_snippet
        except Exception as error:  # the model SDK is not installed everywhere
            self.skipTest("gen_script needs its model SDK: %s" % error)
        self.evidence_snippet = evidence_snippet

    def test_the_writer_is_shown_the_papers_ending(self):
        abstract = "BACKGROUND: " + "starch structure matters. " * 60 + "CONCLUSIONS: appetite evidence was not sufficient."
        snippet = self.evidence_snippet(abstract)
        self.assertIn("appetite evidence was not sufficient", snippet)
        self.assertLess(len(snippet), 900)

    def test_a_short_abstract_is_shown_whole(self):
        abstract = "CONCLUSIONS: twice a week grew more than once at equal volume."
        self.assertEqual(self.evidence_snippet(abstract), abstract)

if __name__ == "__main__": unittest.main()


class EvidenceSnippetTest(unittest.TestCase):
    """Owner's rule, 2026-12-10: a quote must be a sentence the paper wrote."""

    def snippet(self, abstract):
        import ast
        import re as _re
        source = (ROOT / "gen_script.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "evidence_snippet")
        ns = {"re": _re}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "<t>", "exec"), ns)
        return ns["evidence_snippet"](abstract)

    def test_a_long_abstract_is_cut_on_sentence_boundaries(self):
        filler = " ".join(
            "The literature on this subject has grown considerably over the past two decades "
            "and many trials have addressed it in different populations." for _ in range(8)
        )
        abstract = (
            "The present paper endeavored to elucidate the topic on the effects of morning "
            "versus evening resistance training on muscle strength and hypertrophy by "
            "conducting a systematic review and a meta-analysis of the literature that "
            "has been published on this subject over the past two decades. "
            + filler + " "
            "The primary findings are that strength gains are similar in both groups and "
            "that muscle size increases are similar irrespective of the time of day at "
            "which the training is performed by the participants in these trials."
        )
        opening, closing = self.snippet(abstract).split(" [...] ")
        self.assertTrue(opening.endswith("."), opening)
        self.assertTrue(closing[0].isupper(), closing)

    def test_index_lines_are_not_part_of_the_quote_material(self):
        filler = " ".join(
            "Sentence one of the abstract is long enough to fill the opening of the prompt "
            "so that the split actually happens in this test case and not somewhere else."
            for _ in range(8)
        )
        abstract = (
            filler + " "
            "Sentence two carries the finding that matters for the episode being written. "
            "DOI: 10.1080/07420528.2019.1567524 PMID: 30704301 [Indexed for MEDLINE]"
        )
        _, closing = self.snippet(abstract).split(" [...] ")
        self.assertNotIn("PMID", closing)
