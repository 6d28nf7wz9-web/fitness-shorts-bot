"""The series line in a published description comes from the slot, never the model.

Two published videos went out carrying series names the channel no longer uses
(Natural vs Enhanced, Gym Myth Court). The writer was asked for the assigned
series but the template printed whatever the model echoed back.
"""

import json
import os
import sys
import tempfile
import types
import unittest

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
import series_engine


def script(series="Head to Head"):
    return {
        "series": series,
        "title": "Morning or evening?",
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
        "sources": ["30704301"],
        "sides": {"a": {"label": "morning", "pmids": ["30704301"]},
                  "b": {"label": "evening", "pmids": ["30704301"]}},
        "verdict": "no_difference",
        "action": "Pick the hour you will keep.",
        "claims": [{"scene": 1, "pmid": "30704301", "quote": "similar."}],
    }


class SeriesLabelTests(unittest.TestCase):
    def test_retired_names_are_gone_from_the_rotation(self):
        self.assertNotIn("Natural vs Enhanced", series_engine.SERIES)
        self.assertNotIn("Gym Myth Court", series_engine.SERIES)
        self.assertIn("Head to Head", series_engine.SERIES)

    def test_assigned_series_replaces_the_models_echo(self):
        data = gen_script.assign_series(script("Natural vs Enhanced"), "Head to Head")
        self.assertEqual(data["series"], "Head to Head")

    def test_a_retired_name_is_refused_by_the_gate(self):
        self.assertEqual(
            gen_script.validate(script("Gym Myth Court")),
            "series is retired: Gym Myth Court",
        )

    def test_the_description_prints_the_assigned_series(self):
        cwd = os.getcwd()
        tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(tmp, "output"), exist_ok=True)
        with open(os.path.join(tmp, "output", "research_sources.json"), "w") as f:
            json.dump([{"pmid": "30704301", "title": "T", "journal": "J", "year": "2024",
                        "abstract": "A. CONCLUSIONS: similar.", "url": "u"}], f)
        os.chdir(tmp)
        try:
            out = gen_script.finalize(gen_script.assign_series(script("Natural vs Enhanced"), "Head to Head"))
        finally:
            os.chdir(cwd)
        self.assertTrue(out["description"].startswith("Series: Head to Head\n"), out["description"][:80])


if __name__ == "__main__":
    unittest.main()
