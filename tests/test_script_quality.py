"""The narration checks that run at generation time."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import script_quality  # noqa: E402


def _scenes(*lines):
    return [{"narration": line} for line in lines]


def test_a_good_script_passes():
    scenes = _scenes(
        "Protein at breakfast is supposed to keep you full until lunch.",
        "In the pooled trials protein cut hunger scores by seven points out of a hundred.",
        "So keep the protein and drop the rule about the clock.",
    )
    assert script_quality.narration_problems(scenes) == []


def test_a_visual_description_is_rejected():
    assert script_quality.narration_problems(_scenes(
        "A clogged drain beside a clean sink.",
        "The trials found a seven point drop in hunger scores.",
    ))


def test_a_promise_is_rejected():
    assert script_quality.narration_problems(_scenes(
        "I'll show you how protein truly impacts hunger today.",
        "The trials found a seven point drop in hunger scores.",
    ))


def test_a_call_to_action_is_rejected():
    assert script_quality.narration_problems(_scenes(
        "The trials found a seven point drop in hunger scores.",
        "Follow for more myth busts every week.",
    ))


def test_a_typographic_dash_is_rejected():
    assert script_quality.narration_problems(_scenes(
        "Protein aids satiety\u2014got it?",
        "The trials found a seven point drop in hunger scores.",
    ))


def test_a_script_with_no_number_is_rejected():
    assert script_quality.narration_problems(_scenes(
        "Protein at breakfast is supposed to keep you full until lunch.",
        "So keep the protein and drop the rule about the clock.",
    ))
