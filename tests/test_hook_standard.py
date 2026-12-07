import unittest

from hook_standard import check_hook, check_script

APPROVED = {
    "narration": "A parked car engine cools faster than one left idling.",
    "hook_contrast": ["engine cooling", "engine left idling"],
}
REJECTED_POND = {
    "narration": "A still pond goes stagnant, a slow stream stays clear.",
    "hook_contrast": ["still pond"],
}


class HookStandardTests(unittest.TestCase):
    def test_approved_opening_passes(self):
        self.assertEqual(check_hook(APPROVED), [])

    def test_contrast_must_name_two_things(self):
        problems = check_hook(REJECTED_POND)
        self.assertTrue(any("two things" in p for p in problems), problems)

    def test_missing_contrast_is_rejected(self):
        problems = check_hook({"narration": "A shut room goes stale."})
        self.assertTrue(any("two things" in p for p in problems), problems)

    def test_long_opening_is_rejected(self):
        scene = {"narration": "A parked car engine cools much faster than one that is left idling all day long.",
                 "hook_contrast": ["a", "b"]}
        self.assertTrue(check_hook(scene))

    def test_second_metaphor_is_rejected(self):
        scene = {"narration": "Your muscles are like a parked engine cooling down.",
                 "hook_contrast": ["a", "b"]}
        self.assertTrue(any("second metaphor" in p for p in check_hook(scene)))

    def test_script_checks_the_first_scene(self):
        self.assertEqual(check_script({"scenes": [APPROVED]}), [])
        self.assertTrue(check_script({}))


if __name__ == "__main__":
    unittest.main()

class TintOnlyTest(unittest.TestCase):
    def test_colour_only_pair_is_flagged(self):
        scene = {
            "narration": "A blue phone glows all night beside an amber one.",
            "hook_contrast": ["a blue phone", "an amber phone"],
        }
        problems = check_hook(scene)
        self.assertTrue(any("colour" in p for p in problems), problems)

    def test_state_pair_passes(self):
        scene = {
            "narration": "A charged phone lasts the day beside a dead one.",
            "hook_contrast": ["a charged phone", "a dead phone"],
        }
        self.assertEqual([p for p in check_hook(scene) if "colour" in p], [])
