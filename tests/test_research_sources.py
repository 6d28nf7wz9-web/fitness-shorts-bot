import unittest
from research_sources import references_block, queries_for_topic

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

if __name__ == "__main__": unittest.main()
