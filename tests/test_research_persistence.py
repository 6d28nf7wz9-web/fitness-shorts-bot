"""Whichever path fetched the papers has to write them where the citation gate looks.

The comparison path fetches its pair by PMID and skipped the write, so
output/research_sources.json still held the previous run's papers and every
citation the writer made was refused as "PMID not retrieved from PubMed". That
is what killed the 19:17 stage on 2026-12-10.
"""

import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

# gen_script imports the Gemini SDK at module load; the citation checks below
# never call it, so a stub keeps the test runnable without the package.
try:  # the SDK is installed in CI and may be missing locally
    import gen_script  # noqa: F401
except ImportError:
    google = types.ModuleType("google")
    google.__path__ = []  # keep it usable as a package for other modules
    genai = types.ModuleType("google.genai")
    genai_types = types.ModuleType("google.genai.types")
    google.genai = genai
    genai.types = genai_types
    sys.modules["google"] = google
    sys.modules["google.genai"] = genai
    sys.modules["google.genai.types"] = genai_types

import gen_script
import research_sources


PAPER = {"pmid": "30704301", "title": "Time of day and training", "journal": "J Test",
         "year": "2024", "doi": "", "abstract": "A. CONCLUSIONS: similar.",
         "url": "https://pubmed.ncbi.nlm.nih.gov/30704301/"}


def script_citing(pmid):
    """A complete comparison script, so validation reaches the citation check."""
    return {
        "title": "Morning or evening?",
        "series": "Head to Head",
        "topic": "Morning vs Evening Training",
        "description": "Two sides, one verdict.",
        "hashtags": ["#fitness", "#gym", "#training", "#shorts"],
        "scenes": [
            {"narration": "Morning or evening: which one builds more muscle?",
             "keyword": "gym", "visual_title": "A vs B", "visual_instruction": "two panels"},
            {"narration": "Morning training produced the same size gains as evening training across the trials we have.",
             "keyword": "dumbbell", "visual_title": "A", "visual_instruction": "one panel"},
            {"narration": "Evening training also produced similar strength gains, so neither hour had the edge on the outcome.",
             "keyword": "barbell", "visual_title": "B", "visual_instruction": "one panel"},
            {"narration": "Train at the hour you will actually keep showing up for, because the evidence does not pick one for you.",
             "keyword": "training", "visual_title": "Do", "visual_instruction": "one panel"},
        ],
        "sources": [pmid],
        "sides": {"a": {"label": "morning", "pmids": [pmid]},
                  "b": {"label": "evening", "pmids": [pmid]}},
        "verdict": "no_difference",
        "action": "Pick the hour you will keep.",
        "claims": [{"scene": 1, "pmid": pmid, "quote": "similar."}],
    }


class ResearchPersistenceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.cwd = os.getcwd()
        os.chdir(self.dir)
        os.makedirs("output", exist_ok=True)

    def tearDown(self):
        os.chdir(self.cwd)

    def test_save_papers_is_what_the_citation_gate_reads(self):
        research_sources.save_papers([PAPER])
        with open("output/research_sources.json", encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["pmid"], "30704301")

    def test_a_pair_paper_saved_first_is_not_called_unretrieved(self):
        research_sources.save_papers([PAPER])
        problems = gen_script.validate(script_citing("30704301"))
        self.assertNotIn("sources contains PMID not retrieved from PubMed", problems)

    def test_an_invented_pmid_is_still_refused(self):
        research_sources.save_papers([PAPER])
        problems = gen_script.validate(script_citing("99999999"))
        self.assertIn("sources contains PMID not retrieved from PubMed", problems)


if __name__ == "__main__":
    unittest.main()
