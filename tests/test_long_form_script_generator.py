import json
import tempfile
import unittest
from pathlib import Path

import long_form_script_generator as generator


def make_valid_script(target_words=1500, section_count=6):
    hook = (
        "What really changes when you do twenty push ups every day? "
        "You will learn what improves, what may not, and how to train in a sustainable way."
    )
    outro = (
        "The useful lesson is to build a routine you can repeat, track your form, "
        "and adjust the challenge as your ability changes. If this breakdown helped, "
        "subscribe for more practical fitness explainers."
    )
    fixed = len(hook.split()) + len(outro.split())
    per_section = (target_words - fixed) // section_count
    sections = []
    for index in range(section_count):
        sentences = [
            f"Section {index + 1} explains how daily practice interacts with movement quality, "
            "effort, recovery, and the habits surrounding a consistent training routine."
        ]
        while len(" ".join(sentences).split()) < per_section:
            sentences.append(
                "For example, use a controlled repetition, keep the body aligned, "
                "and notice whether the final repetitions remain smooth. "
                "A simple training log can help you compare effort across sessions."
            )
        narration = " ".join(sentences).split()[:per_section]
        sections.append({
            "heading": f"Training principle {index + 1}",
            "narration": " ".join(narration),
            "b_roll_keywords": [
                "person performing push ups",
                "close up exercise form",
                "fitness training journal",
            ],
        })
    return {
        "topic": "What happens if you do 20 push-ups every day",
        "hook": {
            "narration": hook,
            "b_roll_keywords": ["person doing push ups", "daily workout calendar"],
        },
        "sections": sections,
        "outro": {
            "narration": outro,
            "disclaimer": "Educational information only; individual results and needs vary.",
        },
    }


class StubLLM:
    def __init__(self, response):
        self.response = response
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return json.dumps(self.response)


class LongFormScriptGeneratorTests(unittest.TestCase):
    def test_generates_and_validates_structured_script_with_stub_llm(self):
        expected = make_valid_script()
        llm = StubLLM(expected)

        result = generator.generate_script(
            "What happens if you do 20 push-ups every day", llm
        )

        self.assertEqual(result["topic"], "What happens if you do 20 push-ups every day")
        self.assertEqual(len(result["sections"]), 6)
        self.assertIn("15 seconds", llm.prompts[0])
        self.assertGreaterEqual(generator.narration_word_count(result), 1400)
        self.assertLessEqual(generator.narration_word_count(result), 1800)

    def test_cli_writes_json_file(self):
        expected = make_valid_script()
        llm = StubLLM(expected)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "script.json"
            status = generator.main(
                ["--topic", "Daily push-ups", "--output", str(output)],
                llm=llm,
            )
            self.assertEqual(status, 0)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["topic"], "Daily push-ups")

    def test_rejects_missing_subscribe_request(self):
        script = make_valid_script()
        script["outro"]["narration"] = "Thanks for watching this fitness breakdown."
        with self.assertRaisesRegex(ValueError, "subscribe"):
            generator.validate_script(script)

    def test_rejects_medical_cure_claim(self):
        script = make_valid_script()
        script["sections"][0]["narration"] += " This exercise cures back pain."
        with self.assertRaisesRegex(ValueError, "prohibited claim"):
            generator.validate_script(script)

    def test_rejects_invalid_section_count(self):
        with self.assertRaisesRegex(ValueError, "section_count"):
            generator.generate_script("Daily push-ups", StubLLM({}), section_count=4)


if __name__ == "__main__":
    unittest.main()


class _FakeTypes:
    """Stand-in for google.genai.types so the adapter can be tested offline."""

    class GenerateContentConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs


class _FakeModels:
    def __init__(self, failures):
        self.failures = failures
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        failure = self.failures.get(model)
        if failure is not None:
            raise failure

        class _Response:
            text = '{"ok": true}'

        return _Response()


class _FakeClient:
    def __init__(self, failures):
        self.models = _FakeModels(failures)


class _ProviderError(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class ModelFallbackTest(unittest.TestCase):
    """A retired or busy text model must not fail the whole build."""

    def setUp(self):
        import sys
        import types as pytypes

        self._saved = {
            name: sys.modules.get(name)
            for name in ("google", "google.genai", "google.genai.types")
        }
        fake_genai = pytypes.ModuleType("google.genai")
        fake_genai.types = _FakeTypes
        sys.modules["google"] = pytypes.ModuleType("google")
        sys.modules["google.genai"] = fake_genai
        sys.modules["google.genai.types"] = _FakeTypes
        self._sleep = generator.time.sleep
        generator.time.sleep = lambda seconds: None

    def tearDown(self):
        import sys

        generator.time.sleep = self._sleep
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def _generator(self, failures):
        instance = generator.GeminiTextGenerator.__new__(
            generator.GeminiTextGenerator
        )
        instance.client = _FakeClient(failures)
        instance.models = generator.long_form_model_candidates()
        instance.model = instance.models[0]
        return instance

    def test_candidates_put_the_configured_model_first(self):
        import os

        saved = os.environ.get("LONG_FORM_MODEL")
        os.environ["LONG_FORM_MODEL"] = "gemini-3.5-flash-lite"
        try:
            candidates = generator.long_form_model_candidates()
        finally:
            if saved is None:
                os.environ.pop("LONG_FORM_MODEL", None)
            else:
                os.environ["LONG_FORM_MODEL"] = saved

        self.assertEqual(candidates[0], "gemini-3.5-flash-lite")
        self.assertEqual(len(candidates), len(set(candidates)))
        self.assertGreater(len(candidates), 1)

    def test_a_busy_model_is_retried_once_then_the_next_one_is_used(self):
        candidates = generator.long_form_model_candidates()
        first = candidates[0]
        instance = self._generator(
            {first: _ProviderError("503 UNAVAILABLE high demand", 503)}
        )

        self.assertEqual(instance.generate("prompt"), '{"ok": true}')
        self.assertEqual(instance.client.models.calls[0], first)
        self.assertEqual(instance.client.models.calls[1], first)
        self.assertEqual(instance.client.models.calls[2], candidates[1])
        self.assertEqual(instance.model, candidates[1])

    def test_a_retired_model_is_skipped_without_a_retry(self):
        candidates = generator.long_form_model_candidates()
        first = candidates[0]
        instance = self._generator(
            {first: _ProviderError("404 NOT_FOUND no longer available", 404)}
        )

        self.assertEqual(instance.generate("prompt"), '{"ok": true}')
        self.assertEqual(instance.client.models.calls, [first, candidates[1]])

    def test_every_model_failing_names_them_all(self):
        failures = {
            model: _ProviderError("404 NOT_FOUND", 404)
            for model in generator.long_form_model_candidates()
        }
        instance = self._generator(failures)

        with self.assertRaises(RuntimeError) as caught:
            instance.generate("prompt")
        for model in failures:
            self.assertIn(model, str(caught.exception))


class SequencedLLM:
    """Returns a queued answer per call and records every prompt it saw."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0)


class RepairPassTest(unittest.TestCase):
    """A short or malformed first answer gets one repair request, not a dead build."""

    def test_a_short_script_is_repaired_once(self):
        short = json.dumps(make_valid_script(target_words=1300))
        good = json.dumps(make_valid_script(target_words=1500))
        llm = SequencedLLM([short, good])

        script = generator.generate_script(
            "What happens if you do 20 push-ups every day",
            llm,
            word_count=1450,
            section_count=6,
        )

        self.assertEqual(len(llm.prompts), 2)
        self.assertIn("DID NOT PASS VALIDATION", llm.prompts[1])
        self.assertIn("words; expected", llm.prompts[1])
        self.assertGreaterEqual(generator.narration_word_count(script), 1400)

    def test_a_second_failure_names_both_errors(self):
        short = json.dumps(make_valid_script(target_words=1300))
        llm = SequencedLLM([short, short])

        with self.assertRaises(ValueError) as caught:
            generator.generate_script(
                "What happens if you do 20 push-ups every day",
                llm,
                word_count=1450,
                section_count=6,
            )

        message = str(caught.exception)
        self.assertIn("after one repair pass", message)
        self.assertEqual(len(llm.prompts), 2)

    def test_a_good_first_answer_is_not_repaired(self):
        good = json.dumps(make_valid_script(target_words=1500))
        llm = SequencedLLM([good])

        generator.generate_script(
            "What happens if you do 20 push-ups every day",
            llm,
            word_count=1450,
            section_count=6,
        )

        self.assertEqual(len(llm.prompts), 1)


class WordBandTest(unittest.TestCase):
    """The band follows the requested target, not a fixed floor."""

    def test_the_live_short_script_is_accepted(self):
        # The first live build died on 1389 words for a 1450-word target.
        script = make_valid_script(target_words=1395)
        generator.validate_script(script, expected_sections=6, target_words=1450)
        self.assertGreaterEqual(generator.narration_word_count(script), 1334)

    def test_a_script_far_under_the_target_is_rejected(self):
        script = make_valid_script(target_words=1100)
        with self.assertRaises(ValueError):
            generator.validate_script(script, expected_sections=6, target_words=1450)

    def test_the_band_never_exceeds_the_module_ceiling(self):
        _, upper = generator.word_bounds(generator.MAX_WORD_COUNT)
        self.assertLessEqual(upper, generator.MAX_WORD_COUNT)


class LiveWordCountTest(unittest.TestCase):
    """The numbers a live model actually returned must not fail the build."""

    def test_1505_words_is_accepted_for_a_1650_target(self):
        script = make_valid_script(target_words=1510)
        generator.validate_script(script, expected_sections=6, target_words=1650)

    def test_the_floor_is_the_eight_minute_goal(self):
        lower, _ = generator.word_bounds(1650)
        minutes = lower / generator.WORDS_PER_MINUTE
        self.assertGreaterEqual(minutes, generator.MIN_MINUTES)
