"""Stop a scheduled upload before it starts when the day's publish cap is reached.

Why this exists: the four manual re-uploads on 2026-12-07 spent 6,400 of the
10,000 daily YouTube quota units (1,600 per upload). Two scheduled publishes fit
after that. A third would run out of quota part-way through the upload, after a
full render, so it is blocked here instead - before a YouTube client is created.

A cap is a property of one UTC day. Days that are not listed have no cap, so the
normal publishing rate is untouched everywhere else.
"""

import json
import os
from datetime import datetime, timezone

PUBLISH_LOG = "output/publish_log.json"

# UTC date -> maximum scheduled uploads allowed that day.
CAPS = {
    "2026-12-07": 2,
}


def load_entries():
    try:
        with open(PUBLISH_LOG, encoding="utf-8") as f:
            entries = json.load(f)
        return entries if isinstance(entries, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def main():
    today = datetime.now(timezone.utc).date().isoformat()
    entries = load_entries()
    count = sum(1 for entry in entries if str(entry.get("date", "")) == today)
    cap = CAPS.get(today)

    if cap is None:
        allowed = True
        reason = f"No publish cap for {today}; {count} scheduled upload(s) recorded today."
    elif count < cap:
        allowed = True
        reason = f"Upload allowed: {count} of {cap} scheduled uploads already published on {today}."
    else:
        allowed = False
        reason = (
            f"DAILY UPLOAD CAP REACHED: {count} of {cap} scheduled uploads already published on {today}. "
            "Blocking the upload rather than failing part-way on YouTube quota."
        )

    print(reason)

    output_path = os.getenv("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as f:
            f.write(f"blocked={'false' if allowed else 'true'}\n")
            f.write(f"reason={reason}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
