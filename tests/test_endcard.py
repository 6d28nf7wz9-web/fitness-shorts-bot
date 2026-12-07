"""The closing call to action must reach the video and the description."""

import os
import unittest

import endcard


class EndCardTest(unittest.TestCase):
    def test_description_gets_the_link_once(self):
        body = endcard.with_description("Original body.")
        self.assertIn(endcard.LINK, body)
        self.assertIn("Original body.", body)
        self.assertEqual(body.count(endcard.LINK), 2)  # Arabic line and English line
        again = endcard.with_description(body)
        self.assertEqual(again, body, "a second pass must not duplicate the call to action")

    def test_empty_description_still_carries_it(self):
        self.assertIn(endcard.LINK, endcard.with_description(""))

    def test_card_can_be_switched_off(self):
        previous = os.environ.get("CTA_ENDCARD")
        os.environ["CTA_ENDCARD"] = "0"
        try:
            self.assertFalse(endcard.enabled())
            self.assertIsNone(endcard.build("/tmp/should_not_exist.mp4"))
        finally:
            if previous is None:
                del os.environ["CTA_ENDCARD"]
            else:
                os.environ["CTA_ENDCARD"] = previous

    def test_card_asset_exists(self):
        self.assertTrue(os.path.isfile(endcard.ASSET), "assets/endcard.png is missing")


if __name__ == "__main__":
    unittest.main()
