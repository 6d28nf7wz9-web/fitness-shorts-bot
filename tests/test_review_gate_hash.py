"""The upload records the hash of the script a person cleared.

Why this exists: on 2026-12-10 two uploads recorded a hash that matched no
approval (8408c9b766ba8922 for the coffee episode, 4ede19b7e6e3bf5b for "Why
Twice a Week Beats Once", whose cleared hash was 0590e13e26badb91). A published
approval therefore still looked waiting, and the next slot would have rebuilt
and published the same episode again. The queue step now records the cleared
hash and the upload records that hash, so these tests fail if either side drifts
back.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import review_gate  # noqa: E402
import upload_guards  # noqa: E402


def _script(title="Test short"):
    return {"series": "Gym Myth Court", "topic": "t", "title": title,
            "scenes": [{"narration": "one line", "visual_title": "One"}]}


def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(review_gate, "PENDING", tmp_path / "pending")
    monkeypatch.setattr(review_gate, "APPROVED", tmp_path / "approved")
    monkeypatch.setattr(review_gate, "UPLOAD_LOG", tmp_path / "uploaded.json")
    monkeypatch.setattr(review_gate, "SCRIPT", tmp_path / "script.json")
    monkeypatch.setattr(review_gate, "CLEARED_HASH", tmp_path / "cleared_hash.txt")
    return tmp_path / "cleared_hash.txt"


def _cleared_record(tmp_path):
    script = _script()
    record = review_gate.stage(script)
    review_gate.approve(tmp_path / "pending" / ("%s.json" % record["hash"]), by="test")
    return script, record


def test_queue_records_the_cleared_hash(tmp_path, monkeypatch):
    cleared_path = _isolate(tmp_path, monkeypatch)
    script, record = _cleared_record(tmp_path)
    monkeypatch.setattr(sys, "argv", ["review_gate.py", "queue"])
    assert review_gate.main() == 0
    assert cleared_path.read_text(encoding="utf-8").strip() == record["hash"]
    assert review_gate.script_hash(json.loads((tmp_path / "script.json").read_text(encoding="utf-8"))) == record["hash"]


def test_queue_drops_a_stale_hash_when_nothing_is_cleared(tmp_path, monkeypatch):
    cleared_path = _isolate(tmp_path, monkeypatch)
    cleared_path.write_text("deadbeefdeadbeef\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["review_gate.py", "queue"])
    assert review_gate.main() == 0
    assert review_gate.read_cleared_hash() == ""


def test_a_matching_build_is_not_flagged(tmp_path, monkeypatch):
    cleared_path = _isolate(tmp_path, monkeypatch)
    script, record = _cleared_record(tmp_path)
    cleared_path.write_text(record["hash"] + "\n", encoding="utf-8")
    digest, built, drift = upload_guards.record_hash(script, cleared_path)
    assert (digest, built, drift) == (record["hash"], record["hash"], False)


def test_a_drifted_build_records_the_cleared_hash(tmp_path, monkeypatch):
    cleared_path = _isolate(tmp_path, monkeypatch)
    script, record = _cleared_record(tmp_path)
    cleared_path.write_text(record["hash"] + "\n", encoding="utf-8")
    # Something after the queue step rewrote the script the build uploaded.
    drifted = json.loads(json.dumps(script))
    drifted["scenes"][0]["narration"] = "one line, rebuilt"
    digest, built, drift = upload_guards.record_hash(drifted, cleared_path)
    assert drift is True, "a build that no longer matches the cleared script must be flagged"
    assert digest == record["hash"], "the upload must record the hash a person cleared"
    assert built != digest


def test_the_two_hashes_must_agree_or_the_test_fails(tmp_path, monkeypatch):
    """The recorded hash equals the approved hash even after a drifted build."""
    cleared_path = _isolate(tmp_path, monkeypatch)
    script, record = _cleared_record(tmp_path)
    monkeypatch.setattr(sys, "argv", ["review_gate.py", "queue"])
    assert review_gate.main() == 0
    drifted = json.loads(json.dumps(script))
    drifted["scenes"][0]["visual_title"] = "One, rebuilt"
    digest, _built, _drift = upload_guards.record_hash(drifted, cleared_path)
    assert digest == record["hash"]


def test_a_published_approval_stops_looking_waiting(tmp_path, monkeypatch):
    cleared_path = _isolate(tmp_path, monkeypatch)
    script, record = _cleared_record(tmp_path)
    cleared_path.write_text(record["hash"] + "\n", encoding="utf-8")
    drifted = json.loads(json.dumps(script))
    drifted["scenes"][0]["narration"] = "one line, rebuilt"
    digest, _built, _drift = upload_guards.record_hash(drifted, cleared_path)
    (tmp_path / "uploaded.json").write_text(
        json.dumps([{"video_id": "abc123", "script_hash": digest, "status": "uploaded"}]),
        encoding="utf-8",
    )
    assert review_gate.next_cleared() is None
    assert review_gate.uploaded_hashes() == {record["hash"]}
