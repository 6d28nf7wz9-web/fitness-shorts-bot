"""A requested episode's subject reaches the writer, not just the series label.

On 2026-12-10 the alcohol test was requested twice and both staging runs wrote a
morning against evening episode: series_engine.next_episode() returned the
requested label, but the comparison rotation then replaced both the series and
the angle the writer was given. These tests fail if the request stops reaching
the subject the writer is asked for, or if a script on another subject is
accepted.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import series_engine  # noqa: E402
import topic_intelligence  # noqa: E402

ALCOHOL_BRIEF = (
    "Alcohol against dry weeks. Does drinking destroy the muscle you are training for? "
    "A comparison with a cited paper on each side and a verdict the evidence supports. "
    "The title carries a loss verb. The first line must be a question that names a number "
    "and puts the cost on the viewer's own group, for example 'Does alcohol cost natural "
    "lifters twice the gains of a dry month?' Four scenes, about twenty seconds of narration."
)


def _alcohol_script():
    return {
        "title": "Alcohol Steals Your Gains",
        "topic": "alcohol and muscle",
        "scenes": [
            {"narration": "Does drinking cost you twice the muscle of a dry month?"},
            {"narration": "A dry month let lifters add more lean mass than drinkers did."},
        ],
    }


def _morning_script():
    return {
        "title": "Morning vs Evening Training: Which Wins?",
        "topic": "morning versus evening",
        "scenes": [
            {"narration": "Two groups trained the same muscle at different times of day."},
            {"narration": "Long term muscle growth came out similar at both times."},
        ],
    }


class RequestedEpisodeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.path = self.tmp / "topic_override.json"

    def tearDown(self):
        self._tmp.cleanup()

    def _write_override(self, payload):
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        return mock.patch.object(series_engine, "OVERRIDE_PATH", str(self.path))

    def test_a_requested_episode_is_read_from_the_override_file(self):
        with self._write_override({"series": "Head to Head", "topic": ALCOHOL_BRIEF}):
            override = series_engine.requested_override()
        self.assertEqual(override["series"], "Head to Head")
        self.assertEqual(override["topic"], ALCOHOL_BRIEF)

    def test_a_retired_series_cannot_be_requested(self):
        with self._write_override({"series": "Gym Myth Court", "topic": ALCOHOL_BRIEF}):
            self.assertIsNone(series_engine.requested_override())

    def test_the_written_subject_must_match_the_requested_one(self):
        self.assertEqual(series_engine.subject_conflict(_alcohol_script(), ALCOHOL_BRIEF), "")

    def test_a_script_on_another_subject_is_refused(self):
        problem = series_engine.subject_conflict(_morning_script(), ALCOHOL_BRIEF)
        self.assertTrue(problem, "a morning against evening script must not pass as the alcohol episode")
        self.assertIn("requested subject", problem)

    def test_the_requested_subject_is_the_whole_shortlist(self):
        shortlist = topic_intelligence.recommend_topics({}, used=[], trends=[], required=ALCOHOL_BRIEF)
        self.assertEqual(len(shortlist), 1)
        self.assertEqual(shortlist[0]["topic"], ALCOHOL_BRIEF)
        self.assertEqual(shortlist[0]["category"], "requested")

    def test_the_prompt_gives_the_writer_the_requested_subject(self):
        import gen_script

        prompt = gen_script.build_prompt(
            ALCOHOL_BRIEF, [], [], {}, [], "Head to Head", [], pair=None, requested=ALCOHOL_BRIEF,
        )
        self.assertIn("ITS SUBJECT IS FIXED", prompt)
        self.assertIn(ALCOHOL_BRIEF, prompt)
        self.assertIn("Do not replace it", prompt)

    def test_a_comparison_prompt_asks_for_a_question_with_stakes(self):
        import gen_script

        pair = {"a": "high-intensity intervals", "b": "steady moderate cardio"}
        prompt = gen_script.build_prompt(
            "an angle", [], [], {}, [], "Head to Head", [], pair=pair
        )
        # The owner's rule, 2026-12-12: a pair is only worth making if the
        # answer is surprising or the stake is personal, so the opening question
        # must carry one of those. "Which one wins" alone is not enough.
        self.assertIn("cannot leave half-answered", prompt)
        self.assertIn("Retention is the first job", prompt)
        self.assertNotIn("The first line asks which one wins, as one spoken question.", prompt)

    def test_the_prompt_without_a_request_keeps_the_normal_shortlist(self):
        import gen_script

        prompt = gen_script.build_prompt("an angle", [], [], {}, [], "Head to Head", [], pair=None)
        self.assertNotIn("ITS SUBJECT IS FIXED", prompt)


if __name__ == "__main__":
    unittest.main()

class RepeatedSubjectTest(unittest.TestCase):
    """The seven-day subject rule must not refuse the subject that was requested."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "topic_override.json"

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, override_payload, script):
        import gen_script

        if override_payload is None:
            patch = mock.patch.object(series_engine, "OVERRIDE_PATH", str(self.path))
        else:
            self.path.write_text(json.dumps(override_payload), encoding="utf-8")
            patch = mock.patch.object(series_engine, "OVERRIDE_PATH", str(self.path))
        with patch, mock.patch.object(gen_script, "recent_subjects", lambda days=7: {"alcohol"}):
            return gen_script.repeated_subject_problem(script)

    def test_the_requested_subject_is_not_a_repeat(self):
        problem = self._run({"series": "Head to Head", "topic": ALCOHOL_BRIEF}, _alcohol_script())
        self.assertEqual(problem, "")

    def test_another_subject_is_still_a_repeat(self):
        problem = self._run(
            {"series": "Head to Head", "topic": "Creatine timing against placebo. A cited paper each side."},
            _alcohol_script(),
        )
        self.assertIn("repeats a subject covered in the last seven days", problem)

    def test_without_a_request_the_rule_still_refuses(self):
        problem = self._run(None, _alcohol_script())
        self.assertIn("repeats a subject covered in the last seven days", problem)

class ResearchQueryTest(unittest.TestCase):
    """A requested alcohol episode must search alcohol, not the brief's prose."""

    def test_the_alcohol_brief_searches_alcohol_first(self):
        import research_sources

        queries = research_sources.queries_for_topic(
            "alcohol weeks drinking destroy muscle training"
        )
        self.assertIn("alcohol", queries[0].lower())

    def test_a_plain_training_angle_keeps_its_own_query(self):
        import research_sources

        queries = research_sources.queries_for_topic("muscle hypertrophy")
        self.assertTrue(all("alcohol" not in q.lower() for q in queries))

class SubjectFilterTest(unittest.TestCase):
    """A requested subject must not be built on papers about something else."""

    def test_papers_that_never_mention_the_subject_are_dropped(self):
        import research_sources

        papers = [
            {"pmid": "111", "title": "Alcohol and muscle protein synthesis",
             "abstract": "Ethanol blunts muscle protein synthesis."},
            {"pmid": "222", "title": "Low versus high load training",
             "abstract": "Loads and hypertrophy in trained men."},
        ]
        with mock.patch.object(research_sources, "fetch_pubmed", lambda q, n: papers):
            kept = research_sources.research_for_topic(
                "alcohol drinking muscle", limit=5, require=["alcohol"], first_query_only=True
            )
        self.assertEqual([p["pmid"] for p in kept], ["111"])

class SubjectSearchWidensTest(unittest.TestCase):
    """A narrow subject query that finds nothing widens instead of ending the run."""

    def test_subject_queries_start_narrow_and_stay_on_subject(self):
        import research_sources

        queries = research_sources.subject_queries(["alcohol", "weeks"])
        self.assertEqual(queries[0], "alcohol muscle protein synthesis")
        self.assertTrue(all("alcohol" in q for q in queries))
        self.assertGreater(len(queries), 1)

    def test_empty_first_query_falls_through_to_the_next(self):
        import research_sources

        calls = []

        def fake_fetch(query, limit):
            calls.append(query)
            if len(calls) == 1:
                return []
            return [{"pmid": "333", "title": "Alcohol and muscle protein synthesis",
                     "abstract": "Ethanol lowered muscle protein synthesis."}]

        with mock.patch.object(research_sources, "fetch_pubmed", fake_fetch), \
                mock.patch.object(research_sources, "save_papers", lambda papers: papers):
            kept = research_sources.research_for_topic(
                "alcohol muscle protein synthesis", limit=5, require=["alcohol"],
                queries=research_sources.subject_queries(["alcohol"]),
            )
        self.assertEqual([p["pmid"] for p in kept], ["333"])
        self.assertGreater(len(calls), 1)

class AcceptanceChecksTest(unittest.TestCase):
    """A provider response is checked here against what staging will check."""

    def test_a_missing_side_is_caught_before_staging(self):
        import gen_script

        script = {
            "scenes": [{"narration": "Do machines build less muscle?"}],
            "sides": {"a": {"label": "free weights", "pmids": ["37582807"]}},
            "sources": ["37582807"],
        }
        with mock.patch.object(gen_script, "validate", lambda data: ""):
            problems = gen_script.response_problems(script)
        self.assertIn("Side B is missing", problems)

    def test_the_caption_shape_is_named_in_the_prompt(self):
        import gen_script

        prompt = gen_script.build_prompt("training", [], [], {}, [], "Head to Head")
        self.assertIn('Never open a line with "A" or "An"', prompt)

    def test_a_single_subject_episode_is_not_asked_for_two_sides(self):
        import gen_script

        script = {"scenes": [{"narration": "Do machines build less muscle?"}]}
        with mock.patch.object(gen_script, "validate", lambda data: ""):
            problems = gen_script.response_problems(script, comparison=False)
        self.assertEqual(problems, "")
