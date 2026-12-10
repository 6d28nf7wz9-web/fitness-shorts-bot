"""The upload records the hash of the script a person cleared.

Why this exists: on 2026-12-10 two uploads recorded a hash that matched no
approval (8408c9b766ba8922 for the coffee episode, 4ede19b7e6e3bf5b for "Why
Twice a Week Beats Once", whose cleared hash was 0590e13e26badb91). A published
approval therefore still looked waiting, and the next slot would have rebuilt
and published the same episode again. The queue step now records the cleared
hash and the upload records that hash, so these tests fail if either side drifts
back.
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

import review_gate  # noqa: E402
import upload_guards  # noqa: E402


def _script(title="Test short"):
    return {"series": "Gym Myth Court", "topic": "t", "title": title,
            "scenes": [{"narration": "one line", "visual_title": "One"}]}


class ReviewGateHashTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.cleared = self.tmp / "cleared_hash.txt"
        self._patches = [
            mock.patch.object(review_gate, "PENDING", self.tmp / "pending"),
            mock.patch.object(review_gate, "APPROVED", self.tmp / "approved"),
            mock.patch.object(review_gate, "UPLOAD_LOG", self.tmp / "uploaded.json"),
            mock.patch.object(review_gate, "SCRIPT", self.tmp / "script.json"),
            mock.patch.object(review_gate, "CLEARED_HASH", self.cleared),
        ]
        for patch in self._patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self._patches):
            patch.stop()
        self._tmp.cleanup()

    def _cleared_record(self):
        script = _script()
        record = review_gate.stage(script)
        review_gate.approve(self.tmp / "pending" / ("%s.json" % record["hash"]), by="test")
        return script, record

    def _queue(self):
        with mock.patch.object(sys, "argv", ["review_gate.py", "queue"]):
            return review_gate.main()

    def test_queue_records_the_cleared_hash(self):
        _record_script, record = self._cleared_record()
        self.assertEqual(self._queue(), 0)
        self.assertEqual(self.cleared.read_text(encoding="utf-8").strip(), record["hash"])
        written = json.loads((self.tmp / "script.json").read_text(encoding="utf-8"))
        self.assertEqual(review_gate.script_hash(written), record["hash"])

    def test_queue_drops_a_stale_hash_when_nothing_is_cleared(self):
        self.cleared.write_text("deadbeefdeadbeef\n", encoding="utf-8")
        self.assertEqual(self._queue(), 0)
        self.assertEqual(review_gate.read_cleared_hash(), "")

    def test_a_matching_build_is_not_flagged(self):
        script, record = self._cleared_record()
        self.cleared.write_text(record["hash"] + "\n", encoding="utf-8")
        digest, built, drift = upload_guards.record_hash(script, self.cleared)
        self.assertEqual((digest, built, drift), (record["hash"], record["hash"], False))

    def test_a_drifted_build_records_the_cleared_hash(self):
        script, record = self._cleared_record()
        self.cleared.write_text(record["hash"] + "\n", encoding="utf-8")
        drifted = json.loads(json.dumps(script))
        drifted["scenes"][0]["narration"] = "one line, rebuilt"
        digest, built, drift = upload_guards.record_hash(drifted, self.cleared)
        self.assertTrue(drift, "a build that no longer matches the cleared script must be flagged")
        self.assertEqual(digest, record["hash"], "the upload must record the hash a person cleared")
        self.assertNotEqual(built, digest)

    def test_the_two_hashes_must_agree_or_the_test_fails(self):
        """The recorded hash equals the approved hash even after a drifted build."""
        script, record = self._cleared_record()
        self.assertEqual(self._queue(), 0)
        drifted = json.loads(json.dumps(script))
        drifted["scenes"][0]["visual_title"] = "One, rebuilt"
        digest, _built, _drift = upload_guards.record_hash(drifted, self.cleared)
        self.assertEqual(digest, record["hash"])

    def test_a_published_approval_stops_looking_waiting(self):
        script, record = self._cleared_record()
        self.cleared.write_text(record["hash"] + "\n", encoding="utf-8")
        drifted = json.loads(json.dumps(script))
        drifted["scenes"][0]["narration"] = "one line, rebuilt"
        digest, _built, _drift = upload_guards.record_hash(drifted, self.cleared)
        (self.tmp / "uploaded.json").write_text(
            json.dumps([{"video_id": "abc123", "script_hash": digest, "status": "uploaded"}]),
            encoding="utf-8",
        )
        self.assertIsNone(review_gate.next_cleared())
        self.assertEqual(review_gate.uploaded_hashes(), {record["hash"]})


if __name__ == "__main__":
    unittest.main()
