"""The publish guard must let every daily slot through and still stop a full bucket."""

import datetime
import unittest

import publish_guard

U = datetime.timezone.utc


def at(month, day, hour, minute=0):
    return datetime.datetime(2026, month, day, hour, minute, tzinfo=U)


class PublishGuardTest(unittest.TestCase):
    def test_empty_log_allows_the_upload(self):
        allowed, reason = publish_guard.decide(at(12, 8, 5, 17), [])
        self.assertTrue(allowed, reason)
        self.assertIn("0 of 100", reason)

    def test_three_daily_slots_fit_in_one_quota_day(self):
        # 11:17 and 17:17 UTC on the 8th, then 05:17 UTC on the 9th, all fall in
        # the quota day that opened 08:00 UTC on the 8th.
        times = [at(12, 8, 11, 17), at(12, 8, 17, 17)]
        allowed, reason = publish_guard.decide(at(12, 9, 5, 17), times)
        self.assertTrue(allowed, reason)
        self.assertIn("2 of 100", reason)

    def test_early_morning_slot_counts_against_the_previous_pacific_day(self):
        # 05:17 UTC on the 8th belongs to the day that opened 08:00 UTC on the 7th.
        start, end = publish_guard.quota_day(at(12, 8, 5, 17))
        self.assertEqual(start, at(12, 7, 8))
        self.assertEqual(end, at(12, 8, 8))

    def test_yesterdays_uploads_do_not_count_today(self):
        allowed, reason = publish_guard.decide(
            at(12, 8, 13, 17), [at(12, 7, 13, 4), at(12, 7, 17, 25)]
        )
        self.assertTrue(allowed, reason)
        self.assertIn("0 of 100", reason)

    def test_full_bucket_blocks(self):
        times = [at(12, 8, 9, i % 60) for i in range(100)]
        allowed, reason = publish_guard.decide(at(12, 8, 13, 17), times)
        self.assertFalse(allowed, reason)
        self.assertIn("DAILY UPLOAD BUCKET FULL", reason)

    def test_manual_uploads_are_counted(self):
        # Six uploads in one quota day, four of them manual re-uploads.
        times = [
            at(12, 7, 8, 1),
            at(12, 7, 8, 4),
            at(12, 7, 8, 8),
            at(12, 7, 10, 50),
            at(12, 7, 13, 4),
            at(12, 7, 17, 25),
        ]
        allowed, reason = publish_guard.decide(at(12, 8, 5, 17), times)
        self.assertTrue(allowed, reason)
        self.assertIn("6 of 100", reason)


class UploadLedgerTest(unittest.TestCase):
    def test_same_upload_in_both_logs_is_counted_once(self):
        import json
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            videos = os.path.join(tmp, "uploaded_videos.json")
            publishes = os.path.join(tmp, "publish_log.json")
            with open(videos, "w", encoding="utf-8") as f:
                json.dump([{"video_id": "abc", "status": "uploaded", "uploaded_at": at(12, 7, 13, 4).isoformat()}], f)
            with open(publishes, "w", encoding="utf-8") as f:
                json.dump([{"video_id": "abc", "at": at(12, 7, 13, 4).isoformat()}], f)

            original = publish_guard.UPLOAD_LOG, publish_guard.PUBLISH_LOG
            publish_guard.UPLOAD_LOG, publish_guard.PUBLISH_LOG = videos, publishes
            try:
                self.assertEqual(len(publish_guard.upload_times()), 1)
            finally:
                publish_guard.UPLOAD_LOG, publish_guard.PUBLISH_LOG = original


if __name__ == "__main__":
    unittest.main()
