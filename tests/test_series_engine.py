import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import series_engine as engine
from series_engine import (CYCLE_SLOTS, RENEWAL_ANGLES, SERIES, _series_weights,
                            next_episode, series_cycle)


class SeriesEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        os.makedirs("output", exist_ok=True)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def write_uploads(self, rows):
        with open("output/uploaded_videos.json", "w", encoding="utf-8") as f:
            json.dump(rows, f)

    def test_first_run_starts_first_planned_series(self):
        name, number, topic = next_episode()
        self.assertEqual(name, list(SERIES)[0])
        self.assertEqual(number, 1)
        self.assertEqual(topic, SERIES[name][0])

    def test_first_upload_moves_to_the_next_series_in_the_cycle(self):
        name = list(SERIES)[0]
        self.write_uploads([{"series": name, "episode_number": 1}])
        selected, number, topic = next_episode()
        self.assertNotEqual(selected, name)
        self.assertEqual(number, 1)
        self.assertEqual(topic, SERIES[selected][0])

    def test_preview_does_not_advance_without_upload_record(self):
        first = next_episode()
        second = next_episode()
        self.assertEqual(first, second)

    def test_an_exhausted_catalog_never_repeats_a_used_episode(self):
        name = list(SERIES)[0]
        rows = [{"series": name, "episode_number": i + 1} for i in range(len(SERIES[name]))]
        self.write_uploads(rows)
        selected, number, topic = next_episode()
        self.assertIn(selected, SERIES)
        if selected == name:
            self.assertIn("fresh angle", topic.lower())
        else:
            self.assertEqual(topic, SERIES[selected][0])

    def test_all_completed_series_request_a_fresh_angle_instead_of_repeating_episode_one(self):
        rows = []
        for name, episodes in SERIES.items():
            rows.extend(
                {"series": name, "episode_number": i + 1}
                for i in range(len(episodes) + 6)
            )
        self.write_uploads(rows)

        selected, number, topic = next_episode()
        completed = sum(1 for row in rows if row["series"] == selected)

        self.assertIn(selected, SERIES)
        self.assertEqual(number, completed + 1)
        self.assertNotIn(topic, SERIES[selected])
        self.assertIn("fresh angle", topic.lower())
        self.assertIn("avoid all previously covered", topic.lower())

    def test_renewal_prompt_is_series_specific(self):
        rows = []
        for name, episodes in SERIES.items():
            rows.extend(
                {"series": name, "episode_number": i + 1}
                for i in range(len(episodes))
            )
        self.write_uploads(rows)

        selected, number, topic = next_episode()

        self.assertEqual(number, len(SERIES[selected]) + 1)
        self.assertIn(RENEWAL_ANGLES[selected].split(",")[0].lower(), topic.lower())

    def test_neutral_weights_keep_the_catalog_order(self):
        cycle = series_cycle({name: 1.0 for name in SERIES})
        self.assertEqual(len(cycle), CYCLE_SLOTS)
        self.assertEqual(set(cycle), set(SERIES))
        self.assertEqual(cycle[0], list(SERIES)[0])

    def test_better_performing_series_get_more_slots(self):
        weights = {"Steroid Reality Check": 44.5, "Head to Head": 22.3,
                   "Hormone Lab": 0.0, "Diet Basics": 0.0}
        cycle = series_cycle(weights)
        counts = {name: cycle.count(name) for name in SERIES}
        self.assertEqual(sum(counts.values()), CYCLE_SLOTS)
        self.assertEqual(counts["Hormone Lab"], 0)
        self.assertEqual(counts["Diet Basics"], 0)
        self.assertGreaterEqual(counts["Steroid Reality Check"], 3)
        self.assertGreater(counts["Steroid Reality Check"], counts["Head to Head"])
        # Two series are active while Diet Basics and Hormone Lab are paused, so
        # the cycle interleaves them and can only repeat once the smaller one runs
        # out of slots.
        for first, second in zip(cycle[:6], cycle[1:6]):
            self.assertNotEqual(first, second)

    def test_series_with_too_few_videos_is_not_judged(self):
        with open("performance_memory.json", "w", encoding="utf-8") as f:
            json.dump({"series_insights": [
                {"series": "Head to Head", "videos": 2, "avg_views_per_video": 10,
                 "avg_view_percentage": 40},
                {"series": "Steroid Reality Check", "videos": 12, "avg_views_per_video": 60,
                 "avg_view_percentage": 70},
            ]}, f)
        weights = _series_weights()
        self.assertEqual(weights["Head to Head"], weights["Steroid Reality Check"])

    def test_paused_series_takes_no_slot(self):
        with open("performance_memory.json", "w", encoding="utf-8") as f:
            json.dump({"series_insights": [
                {"series": "Hormone Lab", "videos": 12, "avg_views_per_video": 60,
                 "avg_view_percentage": 70},
                {"series": "Head to Head", "videos": 12, "avg_views_per_video": 60,
                 "avg_view_percentage": 70},
            ]}, f)
        weights = _series_weights()
        self.assertEqual(weights["Hormone Lab"], 0.0)
        self.assertNotIn("Hormone Lab", series_cycle(weights))

    def test_catalog_contains_safe_controversial_topics(self):
        topics = " ".join(topic.lower() for episodes in SERIES.values() for topic in episodes)
        self.assertIn("steroids", topics)
        self.assertIn("testosterone", topics)
        self.assertIn("trt", topics)


if __name__ == "__main__":
    unittest.main()


class TopicOverrideTests(unittest.TestCase):
    """A one-off episode can be put in front of the rotation, then removed."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = os.getcwd()
        os.chdir(self.dir)
        os.makedirs("output", exist_ok=True)
        with open("output/uploaded_videos.json", "w", encoding="utf-8") as handle:
            json.dump([{"series": "Head to Head", "status": "uploaded"}], handle)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_the_override_is_the_next_episode(self):
        with open("topic_override.json", "w", encoding="utf-8") as handle:
            json.dump({"series": "Head to Head", "topic": "Alcohol against none."}, handle)
        series, number, topic = engine.next_episode()
        self.assertEqual(series, "Head to Head")
        self.assertEqual(number, 2)
        self.assertEqual(topic, "Alcohol against none.")

    def test_without_the_file_the_rotation_decides(self):
        series, _, topic = engine.next_episode()
        self.assertNotEqual(topic, "Alcohol against none.")

    def test_a_retired_series_name_is_refused(self):
        with open("topic_override.json", "w", encoding="utf-8") as handle:
            json.dump({"series": "Gym Myth Court", "topic": "Anything."}, handle)
        series, _, _ = engine.next_episode()
        self.assertNotEqual(series, "Gym Myth Court")
