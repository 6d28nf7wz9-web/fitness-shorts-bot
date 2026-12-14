"""The review gate: nothing publishes until the episode's script has been read.

Owner's rule, 2026-12-09: every Short's script is reviewed before it publishes,
and any scene that needs a drawing we do not have gets that drawing made.

How the gate works
------------------
* A script is named by a hash of its own text, so the script that was read and
  the script that publishes are provably the same one.
* A staging run writes the script and the drawings it will use into
  `review/pending/<hash>.json` and `output/review/`.
* A script is cleared by adding `review/approved/<hash>.json`. Nothing in the
  build writes there; only a person clearing the episode does.
* The publish path takes the oldest cleared script that has not been uploaded and
  builds exactly that text. With nothing cleared, the run stages instead of
  publishing, and publish_guard blocks the upload.

    python review_gate.py hash                # hash of output/script.json
    python review_gate.py check               # is this script cleared?
    python review_gate.py queue               # build the next cleared script
    python review_gate.py approve <pending> --by "who cleared it"
    python review_gate.py list                # what is waiting, what is cleared
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "output" / "script.json"
PENDING = ROOT / "review" / "pending"
APPROVED = ROOT / "review" / "approved"
UPLOAD_LOG = ROOT / "output" / "uploaded_videos.json"
# The hash of the script the queue step wrote, so the upload records the hash of
# the episode a person cleared rather than the hash of the file as it was built.
CLEARED_HASH = ROOT / "output" / "cleared_hash.txt"


def canonical(script: dict) -> str:
    return json.dumps(script, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def script_hash(script: dict) -> str:
    return hashlib.sha256(canonical(script).encode("utf-8")).hexdigest()[:16]


def hash_of_file(path: str | Path = SCRIPT) -> str:
    return script_hash(json.loads(Path(path).read_text(encoding="utf-8")))


def write_cleared_hash(digest: str, path: str | Path | None = None) -> None:
    """Record the cleared hash the build is working from."""
    target = Path(path) if path else CLEARED_HASH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(digest + "\n", encoding="utf-8")


def read_cleared_hash(path: str | Path | None = None) -> str:
    """The cleared hash the queue step recorded, or "" when it recorded none."""
    target = Path(path) if path else CLEARED_HASH
    try:
        return target.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def clear_cleared_hash(path: str | Path | None = None) -> None:
    """Drop a stale hash so a freshly generated script is not called cleared."""
    target = Path(path) if path else CLEARED_HASH
    try:
        target.unlink()
    except OSError:
        pass


def _records(folder: Path) -> list[dict]:
    out = []
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("hash"):
            data["_path"] = str(path)
            out.append(data)
    return out


def approved_records() -> list[dict]:
    return _records(APPROVED)


def pending_records() -> list[dict]:
    return _records(PENDING)


def uploaded_hashes() -> set[str]:
    try:
        records = json.loads(UPLOAD_LOG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(records, list):
        return set()
    return {str(r.get("script_hash")) for r in records if r.get("script_hash")}


def is_approved(script: dict) -> bool:
    return script_hash(script) in {r["hash"] for r in approved_records()}


def next_cleared() -> dict | None:
    """The oldest cleared script that has not been uploaded yet."""
    done = uploaded_hashes()
    for record in sorted(approved_records(), key=lambda r: str(r.get("approved_at", ""))):
        if record["hash"] in done:
            continue
        if not isinstance(record.get("script"), dict):
            continue
        return record
    return None


def stage(script: dict, card: dict | None = None) -> dict:
    """Record a script as waiting for review."""
    digest = script_hash(script)
    record = {
        "hash": digest,
        "staged_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "title": script.get("title", ""),
        "series": script.get("series", ""),
        "topic": script.get("topic", ""),
        "scenes": len(script.get("scenes") or []),
        "script": script,
    }
    if card:
        record["card"] = card
    PENDING.mkdir(parents=True, exist_ok=True)
    (PENDING / ("%s.json" % digest)).write_text(
        json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


def approve(pending_path: str | Path, by: str = "") -> dict:
    """Clear a staged script for publishing. This is the only way in."""
    data = json.loads(Path(pending_path).read_text(encoding="utf-8"))
    script = data.get("script")
    if not isinstance(script, dict):
        raise SystemExit("%s carries no script" % pending_path)
    digest = script_hash(script)
    record = dict(data)
    record["hash"] = digest
    record["approved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record["approved_by"] = by or "unrecorded"
    APPROVED.mkdir(parents=True, exist_ok=True)
    (APPROVED / ("%s.json" % digest)).write_text(
        json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("REVIEW GATE: cleared %s \"%s\"" % (digest, script.get("title", "")))
    return record


def _set_output(key: str, value: str) -> None:
    path = os.getenv("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s=%s\n" % (key, value))


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hash")
    sub.add_parser("check")
    sub.add_parser("has-cleared")
    sub.add_parser("queue")
    sub.add_parser("list")
    ap = sub.add_parser("approve")
    ap.add_argument("pending")
    ap.add_argument("--by", default="")
    args = parser.parse_args()

    if args.command == "hash":
        print(hash_of_file())
        return 0

    if args.command == "check":
        script = json.loads(SCRIPT.read_text(encoding="utf-8"))
        if is_approved(script):
            print("REVIEW GATE: cleared")
            return 0
        print("REVIEW GATE: not cleared - %s" % script_hash(script))
        return 1

    if args.command == "has-cleared":
        # Used by the workflow preflight: "yes" when a cleared script is waiting,
        # so a fire with nothing to publish stops before it renders anything.
        print("yes" if next_cleared() is not None else "no")
        return 0

    if args.command == "queue":
        record = next_cleared()
        if record is None:
            clear_cleared_hash()
            print("REVIEW GATE: nothing cleared for publishing")
            _set_output("cleared", "false")
            return 0
        SCRIPT.parent.mkdir(parents=True, exist_ok=True)
        SCRIPT.write_text(json.dumps(record["script"], ensure_ascii=False, indent=1) + "\n",
                          encoding="utf-8")
        write_cleared_hash(record["hash"])
        print("REVIEW GATE: building cleared script %s \"%s\"" % (record["hash"], record.get("title", "")))
        _set_output("cleared", "true")
        return 0

    if args.command == "list":
        done = uploaded_hashes()
        for record in pending_records():
            print("PENDING %s  %-40s %s" % (record["hash"], record.get("title", ""), record.get("staged_at", "")))
        for record in approved_records():
            state = "uploaded" if record["hash"] in done else "waiting"
            print("APPROVED %s %-39s %s" % (record["hash"], record.get("title", ""), state))
        return 0

    approve(args.pending, args.by)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
