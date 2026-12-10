"""The review gate: a script publishes only after a person clears it."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import review_gate  # noqa: E402


def _script(title="Test short"):
    return {"series": "Protein Myths", "topic": "t", "title": title,
            "scenes": [{"narration": "one line", "visual_title": "One"}]}


def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(review_gate, "PENDING", tmp_path / "pending")
    monkeypatch.setattr(review_gate, "APPROVED", tmp_path / "approved")
    monkeypatch.setattr(review_gate, "UPLOAD_LOG", tmp_path / "uploaded.json")
    monkeypatch.setattr(review_gate, "SCRIPT", tmp_path / "script.json")
    monkeypatch.setattr(review_gate, "CLEARED_HASH", tmp_path / "cleared_hash.txt")


def test_hash_ignores_key_order_and_names_the_text():
    a = {"title": "x", "scenes": [{"narration": "hi"}]}
    b = {"scenes": [{"narration": "hi"}], "title": "x"}
    assert review_gate.script_hash(a) == review_gate.script_hash(b)
    assert review_gate.script_hash(a) != review_gate.script_hash({"title": "y", "scenes": [{"narration": "hi"}]})


def test_an_unstaged_script_is_not_cleared(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    assert review_gate.is_approved(_script()) is False
    assert review_gate.next_cleared() is None


def test_staging_then_clearing_makes_it_publishable(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    script = _script()
    record = review_gate.stage(script, {"flagged": 0})
    assert (tmp_path / "pending" / ("%s.json" % record["hash"])).exists()
    assert review_gate.is_approved(script) is False

    review_gate.approve(tmp_path / "pending" / ("%s.json" % record["hash"]), by="test")
    assert review_gate.is_approved(script) is True
    assert review_gate.next_cleared()["hash"] == record["hash"]


def test_a_cleared_script_is_not_reused_after_it_uploads(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    script = _script()
    record = review_gate.stage(script)
    review_gate.approve(tmp_path / "pending" / ("%s.json" % record["hash"]), by="test")
    (tmp_path / "uploaded.json").write_text(json.dumps([{"script_hash": record["hash"]}]), encoding="utf-8")
    assert review_gate.next_cleared() is None


def test_queue_writes_the_cleared_script_verbatim(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    script = _script("Cleared short")
    record = review_gate.stage(script)
    review_gate.approve(tmp_path / "pending" / ("%s.json" % record["hash"]), by="test")
    monkeypatch.setattr(sys, "argv", ["review_gate.py", "queue"])
    assert review_gate.main() == 0
    written = json.loads((tmp_path / "script.json").read_text(encoding="utf-8"))
    assert written == script
    assert review_gate.script_hash(written) == record["hash"]
