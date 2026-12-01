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
