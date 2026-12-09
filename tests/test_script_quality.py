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


def test_a_dose_with_a_unit_is_rejected():
    assert script_quality.narration_problems(_scenes(
        "The trials found a seven point drop in hunger scores.",
        "Try 600 mg of standardized extract each day for a month.",
    ))


def test_a_routine_instruction_is_rejected():
    assert script_quality.dose_problems("Take it daily and track your lifts.")


def test_a_plain_finding_with_a_number_is_not_a_dose():
    assert not script_quality.dose_problems(
        "A review of 24 studies linked caffeine for tiredness with harder sleep onset."
    )
    assert not script_quality.dose_problems(
        "Studies show 5% strength increase after eight weeks of daily ashwagandha supplementation."
    )


def test_a_script_with_no_cited_source_is_rejected():
    assert script_quality.source_problems([])


def test_a_cited_source_passes():
    assert script_quality.source_problems(["36870101"]) == []


def test_the_publish_gate_limits_are_the_staging_limits():
    # A script the publish gate rejects must never be offered for clearance.
    import quality_check
    good = {"title": "Why Twice a Week Beats Once", "scenes": [
        {"narration": "Ten trials in healthy adults compared once a week with twice."},
        {"narration": "With weekly volume matched, twice a week grew more than once."},
        {"narration": "The pooled effect size was 0.49 for the higher frequency and 0.30 for the lower."},
        {"narration": "Three sessions a week: better than two? Still unknown."},
        {"narration": "Twice a week is the frequency the pooled trials actually support."},
    ]}
    assert quality_check.script_problems(good) == []
    long_hook = {"title": good["title"], "scenes": [dict(good["scenes"][0])] + good["scenes"][1:]}
    long_hook["scenes"][0]["narration"] = (
        "Protein at breakfast is supposed to be the only thing that keeps you full until lunch.")
    assert any("Hook has" in p for p in quality_check.script_problems(long_hook))
