import unittest
from research_sources import references_block, queries_for_topic, with_conclusion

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

    def test_a_long_abstract_keeps_its_conclusion(self):
        abstract = ("RESULTS: " + "glucose fell in the pooled trials. " * 80
                    + "CONCLUSIONS: The manipulation of microstructures may improve glycemia, "
                      "and sufficient evidence was not found for appetite.")
        kept = with_conclusion(abstract)
        self.assertLessEqual(len(kept), 1900)
        self.assertIn("sufficient evidence was not found for appetite", kept)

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
