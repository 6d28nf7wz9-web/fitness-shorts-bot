"""The catch-up publisher must fire once per missed slot and never twice."""

import datetime
import json
import os
import tempfile
import unittest

import publish_due

U = datetime.timezone.utc


class PublishDueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.tmp.name, "uploaded_videos.json")
        self.original = publish_due.UPLOAD_LOG
        publish_due.UPLOAD_LOG = self.log

    def tearDown(self):
        publish_due.UPLOAD_LOG = self.original
        self.tmp.cleanup()

    def upload_at(self, stamp):
        with open(self.log, "w", encoding="utf-8") as f:
            json.dump([{"status": "uploaded", "uploaded_at": stamp.isoformat()}], f)

    def test_missed_slot_is_due(self):
        due, reason = publish_due.decide(datetime.datetime(2026, 12, 7, 12, 0, tzinfo=U))
        self.assertTrue(due, reason)
        self.assertIn("11:17", reason)

    def test_published_slot_is_not_due(self):
        self.upload_at(datetime.datetime(2026, 12, 7, 11, 40, tzinfo=U))
        due, reason = publish_due.decide(datetime.datetime(2026, 12, 7, 12, 0, tzinfo=U))
        self.assertFalse(due, reason)
        self.assertIn("already published", reason)

    def test_too_late_is_not_due(self):
        due, reason = publish_due.decide(datetime.datetime(2026, 12, 7, 15, 30, tzinfo=U))
        self.assertFalse(due, reason)
        self.assertIn("catch-up limit", reason)

    def test_outside_window_is_not_due(self):
        due, reason = publish_due.decide(datetime.datetime(2026, 12, 7, 22, 0, tzinfo=U))
        self.assertFalse(due, reason)
        self.assertIn("window", reason)

    def test_a_failed_run_does_not_count_as_published(self):
        with open(self.log, "w", encoding="utf-8") as f:
            json.dump([{"status": "failed", "uploaded_at": "2026-12-07T11:30:00+00:00"}], f)
        due, reason = publish_due.decide(datetime.datetime(2026, 12, 7, 12, 0, tzinfo=U))
        self.assertTrue(due, reason)


if __name__ == "__main__":
    unittest.main()
