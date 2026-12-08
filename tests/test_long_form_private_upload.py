"""The private upload path must never claim privacy the API did not report."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import long_form_private_upload as uploader


class FakeRequest:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


class FakeVideos:
    def __init__(self, insert_payload, update_payload):
        self.insert_payload = insert_payload
        self.update_payload = update_payload
        self.updated = []

    def insert(self, **kwargs):
        return FakeRequest(self.insert_payload)

    def update(self, **kwargs):
        self.updated.append(kwargs)
        return FakeRequest(self.update_payload)


class FakeService:
    def __init__(self, insert_payload, update_payload):
        self._videos = FakeVideos(insert_payload, update_payload)

    def videos(self):
        return self._videos


class PrivateUploadTest(unittest.TestCase):
    def setUp(self):
        import sys
        import types as pytypes

        self._saved = {
            name: sys.modules.get(name)
            for name in ("googleapiclient", "googleapiclient.http")
        }
        fake_pkg = pytypes.ModuleType("googleapiclient")
        fake_http = pytypes.ModuleType("googleapiclient.http")

        class MediaFileUpload:
            def __init__(self, *args, **kwargs):
                self.args = args

        fake_http.MediaFileUpload = MediaFileUpload
        fake_pkg.http = fake_http
        sys.modules["googleapiclient"] = fake_pkg
        sys.modules["googleapiclient.http"] = fake_http

    def tearDown(self):
        import sys

        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def _run(self, insert_payload, update_payload):
        service = FakeService(insert_payload, update_payload)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "video.mp4"
            path.write_bytes(b"x" * 32)
            with patch.object(uploader, "build_youtube_service", return_value=service):
                return uploader.upload_private(path, "Title"), service

    def test_reports_the_privacy_the_api_returns(self):
        result, service = self._run(
            {"id": "abc123", "status": {"privacyStatus": "public"}},
            {"id": "abc123", "status": {"privacyStatus": "private"}},
        )
        self.assertEqual(result, {"id": "abc123", "privacyStatus": "private"})
        self.assertEqual(service.videos().updated[0]["body"]["status"]["privacyStatus"], "private")

    def test_refuses_to_call_a_public_upload_private(self):
        with self.assertRaises(RuntimeError) as caught:
            self._run(
                {"id": "abc123", "status": {"privacyStatus": "public"}},
                {"id": "abc123", "status": {"privacyStatus": "public"}},
            )
        self.assertIn("NOT confirmed private", str(caught.exception))

    def test_a_missing_status_block_is_not_treated_as_private(self):
        with self.assertRaises(RuntimeError):
            self._run({"id": "abc123"}, {"id": "abc123"})
