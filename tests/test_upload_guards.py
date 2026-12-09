import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import upload_guards as upload


class FakeRequest:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


class FakeSearch:
    def __init__(self, payload):
        self.payload = payload

    def list(self, **kwargs):
        return FakeRequest(self.payload)


class FakeYouTube:
    def __init__(self, payload):
        self.payload = payload

    def search(self):
        return FakeSearch(self.payload)


def item(video_id, title, hours_ago):
    when = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z")
    return {"id": {"videoId": video_id}, "snippet": {"title": title, "publishedAt": when}}


class DuplicateGuard(unittest.TestCase):
    def test_punctuation_and_case_do_not_hide_a_repeat(self):
        self.assertEqual(
            upload.normalise_title("Do Steroids Replace Your Need for Sleep?"),
            upload.normalise_title("do steroids replace your need for sleep"),
        )

    def test_a_recent_same_title_is_a_duplicate(self):
        youtube = FakeYouTube({"items": [item("abc12345678", "Protein Changes Appetite Signals", 3)]})
        self.assertEqual(
            upload.duplicate_upload(youtube, "protein changes appetite signals"), "abc12345678"
        )

    def test_an_old_upload_is_not_a_duplicate(self):
        youtube = FakeYouTube({"items": [item("abc12345678", "Protein Changes Appetite Signals", 60)]})
        self.assertIsNone(upload.duplicate_upload(youtube, "Protein Changes Appetite Signals"))

    def test_a_different_title_is_not_a_duplicate(self):
        youtube = FakeYouTube({"items": [item("abc12345678", "Alcohol Disrupts Sleep Quality", 2)]})
        self.assertIsNone(upload.duplicate_upload(youtube, "Blue Light After Workouts"))


class LookGuard(unittest.TestCase):
    def _write(self, directory, payload):
        path = os.path.join(directory, "look_status.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        return path

    def test_a_cinematic_fallback_blocks_the_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, {"requested": "cinematic", "applied": "paper", "fallback": True})
            reason = upload.look_fallback_reason(path)
        self.assertIn("cinematic", reason)

    def test_a_paper_build_publishes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, {"requested": "paper", "applied": "paper", "fallback": False})
            self.assertEqual(upload.look_fallback_reason(path), "")

    def test_a_missing_status_file_does_not_block(self):
        self.assertEqual(upload.look_fallback_reason("/nonexistent/look_status.json"), "")



class PublishRefusal(unittest.TestCase):
    """Only main publishes, and only once per episode."""

    def test_main_may_publish(self):
        self.assertEqual(upload.publish_ref_refusal("refs/heads/main"), "")

    def test_a_feature_branch_may_not_publish(self):
        reason = upload.publish_ref_refusal("refs/heads/feat/stickman-static")
        self.assertIn("REFUSING TO UPLOAD", reason)
        self.assertIn("feat/stickman-static", reason)

    def test_a_local_run_without_a_ref_is_allowed(self):
        self.assertEqual(upload.publish_ref_refusal(""), "")

    def test_the_same_script_is_already_published(self):
        import review_gate

        script = {"title": "Protein Changes Appetite Signals", "scenes": [{"narration": "x"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "uploaded_videos.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(
                    [{"video_id": "iv4bfhqUIHc", "status": "uploaded",
                      "script_hash": review_gate.script_hash(script)}],
                    f,
                )
            self.assertEqual(upload.already_published(script, path), "iv4bfhqUIHc")

    def test_a_script_that_never_published_is_clear(self):
        import review_gate

        published = {"title": "Protein Changes Appetite Signals", "scenes": [{"narration": "x"}]}
        new = {"title": "Why Twice a Week Beats Once", "scenes": [{"narration": "y"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "uploaded_videos.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump([{"video_id": "iv4bfhqUIHc", "status": "uploaded",
                            "script_hash": review_gate.script_hash(published)}], f)
            self.assertIsNone(upload.already_published(new, path))

    def test_an_old_record_without_a_hash_is_not_a_match(self):
        script = {"title": "Protein Changes Appetite Signals", "scenes": [{"narration": "x"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "uploaded_videos.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump([{"video_id": "QAR-uEmroqM", "status": "uploaded"}], f)
            self.assertIsNone(upload.already_published(script, path))


if __name__ == "__main__":
    unittest.main()
