import unittest
from unittest import mock

import upload


class FakeRequest:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)

    def next_chunk(self):
        item = self.outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return None, item


class UploadRetryTests(unittest.TestCase):
    def test_transient_errors_are_declared_retryable(self):
        self.assertTrue(issubclass(ConnectionResetError, upload.TRANSIENT_ERRORS))
        self.assertTrue(issubclass(TimeoutError, upload.TRANSIENT_ERRORS))
        self.assertIn(429, upload.RETRYABLE_STATUS)
        self.assertNotIn(403, upload.RETRYABLE_STATUS)


if __name__ == "__main__":
    unittest.main()
