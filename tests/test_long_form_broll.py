import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import long_form_broll as broll


def sample_script():
    return {
        "topic": "Daily push-ups",
        "hook": {
            "narration": "A short opening question about daily push ups and what changes over time.",
            "b_roll_keywords": ["push up exercise", "home workout"],
        },
        "sections": [
            {
                "heading": "Exercise technique",
                "narration": " ".join(["Push up technique and controlled repetitions matter."] * 35),
                "b_roll_keywords": ["push up exercise", "proper push up form", "home workout mat"],
            },
            {
                "heading": "Recovery and consistency",
                "narration": " ".join(["Recovery and consistent training habits support a repeatable routine."] * 35),
                "b_roll_keywords": ["rest day fitness", "training journal", "gym recovery"],
            },
        ],
        "outro": {
            "narration": "Subscribe for more fitness explainers.",
            "disclaimer": "Educational information only.",
        },
    }


def pexels_payload():
    return {
        "videos": [
            {
                "id": 101,
                "url": "https://www.pexels.com/video/push-up-training-101/",
                "duration": 18,
                "tags": ["push up", "fitness", "exercise", "home workout"],
                "user": {"name": "Creator One", "url": "https://www.pexels.com/@creator-one"},
                "video_files": [{
                    "link": "https://cdn.pexels.test/101.mp4",
                    "file_type": "video/mp4",
                    "width": 1920,
                    "height": 1080,
                    "fps": 30,
                }],
            },
            {
                "id": 102,
                "url": "https://www.pexels.com/video/random-cat-102/",
                "duration": 20,
                "tags": ["cat", "pets"],
                "user": {"name": "Creator Two"},
                "video_files": [{
                    "link": "https://cdn.pexels.test/102.mp4",
                    "file_type": "video/mp4",
                    "width": 1920,
                    "height": 1080,
                }],
            },
        ]
    }


class FakeResponse:
    def __init__(self, payload=None, content=b"fake-video"):
        self.payload = payload or {}
        self.content = content
        self.headers = {"Content-Length": str(len(content))}

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload

    def iter_content(self, chunk_size=1024):
        yield self.content


class FakeSession:
    def __init__(self):
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if url == broll.PEXELS_API:
            return FakeResponse(pexels_payload())
        if url == broll.PIXABAY_API:
            return FakeResponse({"hits": [{
                "id": 201,
                "tags": "push up, exercise, fitness, home workout",
                "duration": 22,
                "pageURL": "https://pixabay.com/videos/push-up-201/",
                "user": "Creator Three",
                "videos": {"large": {
                    "url": "https://cdn.pixabay.test/201.mp4",
                    "width": 1920,
                    "height": 1080,
                }},
            }]})
        if url.endswith(".mp4"):
            return FakeResponse(content=b"mock-mp4-bytes")
        raise AssertionError(f"Unexpected URL: {url}")


class LongFormBrollTests(unittest.TestCase):
    def test_relevance_gate_accepts_relevant_and_rejects_unrelated(self):
        score = broll.relevance_score(
            "Athlete doing push ups at home",
            ["exercise", "fitness", "push up"],
            ["push up exercise", "home workout"],
        )
        unrelated = broll.relevance_score("Cute cat sleeping", ["pets", "animal"], ["push up exercise"])
        self.assertGreaterEqual(score, 0.24)
        self.assertLess(unrelated, 0.24)

    def test_search_uses_both_mocked_providers_and_keeps_license_metadata(self):
        session = FakeSession()
        with tempfile.TemporaryDirectory() as directory:
            bank = broll.BrollBank(
                cache_dir=directory,
                pexels_api_key="pexels-test",
                pixabay_api_key="pixabay-test",
                session=session,
                inspect_clip=lambda path: None,
            )
            clips = bank.search(["push up exercise", "home workout"])
        self.assertEqual({clip["provider"] for clip in clips}, {"pexels", "pixabay"})
        self.assertTrue(all(clip["license"]["url"].startswith("https://") for clip in clips))
        self.assertNotIn("102", {clip["id"] for clip in clips})

    def test_download_cache_and_manifest_retain_attribution(self):
        session = FakeSession()
        logs = []
        with tempfile.TemporaryDirectory() as directory:
            bank = broll.BrollBank(
                cache_dir=Path(directory) / "cache",
                pexels_api_key="pexels-test",
                pixabay_api_key="pixabay-test",
                session=session,
                inspect_clip=lambda path: None,
                clip_seconds=8,
                logger=logs.append,
            )
            manifest = bank.build(sample_script(), words_per_minute=145)
            downloaded = list((Path(directory) / "cache").glob("*.mp4"))
        self.assertTrue(downloaded)
        self.assertGreater(manifest["duration_seconds"], 0)
        clips = [
            segment["clip"]
            for section in manifest["sections"]
            for segment in section["clips"]
            if segment["status"] == "covered"
        ]
        self.assertTrue(clips)
        self.assertTrue(all("creator" in clip and "source_url" in clip and "license" in clip for clip in clips))

    def test_same_clip_is_not_reused_inside_cooldown(self):
        script = sample_script()
        session = FakeSession()
        with tempfile.TemporaryDirectory() as directory:
            bank = broll.BrollBank(
                cache_dir=directory,
                pexels_api_key="pexels-test",
                pixabay_api_key=None,
                session=session,
                inspect_clip=lambda path: None,
                clip_seconds=8,
                cooldown_seconds=60,
            )
            manifest = bank.build(script, words_per_minute=145)
        timeline = []
        for section in manifest["sections"]:
            for item in section["clips"]:
                if item["status"] == "covered":
                    clip = item["clip"]
                    timeline.append((item["start_seconds"], clip["provider"], clip["id"]))
        timeline.sort()
        for index, (start, provider, clip_id) in enumerate(timeline):
            for later_start, later_provider, later_id in timeline[index + 1:]:
                if later_start - start >= 60:
                    break
                self.assertNotEqual((provider, clip_id), (later_provider, later_id))

    def test_specific_visual_evidence_required(self):
        targets = ["barbell deadlift", "man lifting dumbbells on bench"]
        for title, tags in (
            ("Flower close-up", "gym, fitness, flowers, healthy lifestyle"),
            ("Mountain aerial at sunrise", "fitness, exercise, gym"),
            ("Flowers by a barbell", "barbell, deadlift, flower"),
            ("Person on bench at gym", "fitness, bench, workout"),
        ):
            with self.subTest(title=title):
                self.assertFalse(broll.visually_relevant({"title": title, "tags": tags}, targets))
        self.assertTrue(broll.visually_relevant(
            {"title": "Athlete performs barbell deadlifts", "tags": "strength"}, targets))
        self.assertTrue(broll.visually_relevant(
            {"title": "Push-ups at home", "tags": "fitness"}, ["push up exercise"]))

    def test_visual_gate_checks_real_frames(self):
        import cv2
        import numpy as np

        with tempfile.TemporaryDirectory() as directory:
            for name, frame, expected in (
                ("dark", np.full((144, 256, 3), 12, np.uint8), "too_dark"),
                ("flat", np.full((144, 256, 3), 160, np.uint8), "low_detail"),
                ("clear", np.repeat(np.tile(np.array([55] * 8 + [200] * 8, np.uint8), (144, 16))[:, :, None], 3, axis=2), None),
            ):
                with self.subTest(name=name):
                    path = Path(directory) / (name + ".avi")
                    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (256, 144))
                    self.assertTrue(writer.isOpened())
                    for _ in range(10):
                        writer.write(frame)
                    writer.release()
                    self.assertEqual(broll.clip_quality(path), expected)

    def test_dark_candidates_become_uncovered_and_are_counted(self):
        with tempfile.TemporaryDirectory() as directory:
            bank = broll.BrollBank(cache_dir=directory, pexels_api_key="test",
                                 session=FakeSession(), inspect_clip=lambda path: "too_dark")
            manifest = bank.build(sample_script())
        self.assertGreater(manifest["gate_rejections"].get("too_dark", 0), 0)
        self.assertFalse(any(slot["status"] == "covered"
                             for scene in manifest["sections"] for slot in scene["clips"]))

    def test_missing_api_keys_produce_explicit_uncovered_section(self):
        logs = []
        with tempfile.TemporaryDirectory() as directory:
            bank = broll.BrollBank(cache_dir=directory, session=FakeSession(), logger=logs.append)
            manifest = bank.build(sample_script())
        self.assertGreater(manifest["uncovered_seconds"], 0)
        self.assertTrue(any("NO GOOD CLIP" in message for message in logs))

    def test_narration_duration_counts_hook_sections_and_disclaimer(self):
        duration = broll.narration_duration_seconds(sample_script(), words_per_minute=60)
        self.assertGreater(duration, 60)


if __name__ == "__main__":
    unittest.main()
