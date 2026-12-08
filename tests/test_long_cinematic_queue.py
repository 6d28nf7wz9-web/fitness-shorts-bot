"""The queue step is the seam between the script generator and the pipeline.

The generator writes b_roll_keywords; long_transcribe reads keywords. A live
build died on that mismatch (KeyError: 'keywords'), so it is pinned here.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

import long_cinematic_queue as queue


def generated_script():
    return {
        "topic": "Why you are hungry on a diet",
        "title": "Why you are hungry on a diet",
        "description": "",
        "hook": {"narration": "Hook text.", "b_roll_keywords": ["gym mirror"]},
        "sections": [
            {
                "heading": f"Chapter {index}",
                "narration": "Spoken words for this chapter.",
                "b_roll_keywords": ["barbell rack", "kitchen scale", "protein plate"],
            }
            for index in range(1, 7)
        ],
        "outro": {"narration": "Outro text.", "disclaimer": "Educational only."},
    }


class QueueNormalisationTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._env = {k: os.environ.get(k) for k in ("LONG_TOPIC", "LONG_QUEUE_ID")}
        self._dir = tempfile.TemporaryDirectory()
        os.chdir(self._dir.name)
        Path("output/long").mkdir(parents=True)
        Path("output/long/generated.json").write_text(
            json.dumps(generated_script()), encoding="utf-8"
        )
        os.environ["LONG_TOPIC"] = "Why you are hungry on a diet"
        os.environ["LONG_QUEUE_ID"] = "L020"

    def tearDown(self):
        os.chdir(self._cwd)
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._dir.cleanup()

    def test_sections_carry_the_pipeline_keyword_field(self):
        queue.main()
        item = json.loads(Path("queue/L020.json").read_text(encoding="utf-8"))

        self.assertEqual(item["id"], "L020")
        self.assertEqual(len(item["sections"]), 6)
        for section in item["sections"]:
            self.assertIn("keywords", section)
            self.assertTrue(section["keywords"])
            self.assertNotIn("b_roll_keywords", section)
            self.assertTrue(section["heading"])
            self.assertTrue(section["narration"])

    def test_a_section_without_keywords_stops_the_build(self):
        script = generated_script()
        script["sections"][2]["b_roll_keywords"] = []
        Path("output/long/generated.json").write_text(json.dumps(script), encoding="utf-8")

        with self.assertRaises(SystemExit):
            queue.main()
