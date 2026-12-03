"""Build a section-aware, royalty-free B-roll bank for long-form scripts.

Uses the official Pexels and Pixabay video APIs. Downloaded media stays in a
local cache; the manifest retains creator, source, and license information.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
from collections import Counter
import sys
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

import requests


PEXELS_API = "https://api.pexels.com/videos/search"
PIXABAY_API = "https://pixabay.com/api/videos/"
LICENSES = {
    "pexels": {
        "name": "Pexels License",
        "url": "https://www.pexels.com/license/",
    },
    "pixabay": {
        "name": "Pixabay Content License",
        "url": "https://pixabay.com/service/license-summary/",
    },
}
DEFAULT_CACHE = ".cache/long_form_broll"
DEFAULT_WPM = 145
DEFAULT_THRESHOLD = 0.24
DEFAULT_CLIP_SECONDS = 12
DEFAULT_COOLDOWN_SECONDS = 60
MAX_QUERY_KEYWORDS = 6
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "into", "is", "it", "of", "on", "or", "the", "this", "to", "up",
    "use", "using", "what", "when", "with", "your", "you", "their", "they",
    "that", "than", "can", "may", "will", "does", "do", "daily", "every",
}


class BrollError(RuntimeError):
    """Raised for invalid input or unusable provider responses."""


def _tokens(value: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", value.lower())
    normalized = set()
    for word in words:
        if word in STOP_WORDS or len(word) < 3:
            continue
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
        elif word.endswith("s") and not word.endswith("ss") and len(word) > 4:
            word = word[:-1]
        normalized.add(word)
    return normalized


def relevance_score(title: str, tags: Iterable[str] | str, keywords: list[str]) -> float:
    """Return 0..1 keyword coverage using title and provider tags."""
    if isinstance(tags, str):
        tag_text = tags.replace(",", " ")
    else:
        tag_text = " ".join(str(tag) for tag in tags)
    title_tokens = _tokens(title)
    tag_tokens = _tokens(tag_text)
    target = set().union(*(_tokens(item) for item in keywords)) if keywords else set()
    if not target:
        return 0.0
    title_hits = len(target & title_tokens)
    tag_hits = len(target & tag_tokens)
    weighted = min(1.0, (title_hits * 2.0 + tag_hits) / (len(target) * 2.0))
    phrase_hits = sum(
        1 for keyword in keywords
        if len(_tokens(keyword)) >= 2
        and _tokens(keyword).issubset(title_tokens | tag_tokens)
    )
    phrase_bonus = min(0.15, phrase_hits * 0.05)
    return round(min(1.0, weighted + phrase_bonus), 4)


# A scene can match one specific visual query; generic activity/person words
# never constitute evidence on their own. Grouping by query prevents words from
# unrelated alternatives being combined into a false match.
GENERIC_VISUAL_TOKENS = {
    "athlete", "exercise", "fitness", "gym", "healthy", "home", "looking",
    "man", "person", "people", "sport", "training", "video", "woman", "workout",
}
NATURE_TERMS = {"aerial", "beach", "drone", "flower", "landscape", "mountain", "ocean"}
EXERCISE_VISUAL_TERMS = {"barbell", "deadlift", "dumbbell", "lifting", "plank", "pushup", "squat"}


def visually_relevant(clip: dict[str, Any], keywords: list[str]) -> bool:
    # Pixabay historically used the tag string as both title and tags; counting
    # it twice lets a generic tag pass the weighted score. Prefer real URL slugs
    # for title evidence and otherwise fall back to the provider's tags alone.
    title = str(clip.get("title") or "")
    tags = clip.get("tags") or []
    tag_text = tags if isinstance(tags, str) else " ".join(map(str, tags))
    def visual_tokens(text: str) -> set[str]:
        return _tokens(re.sub(r"\bpush[- ]?ups?\b", "pushup", text, flags=re.I))
    evidence = visual_tokens(title) | visual_tokens(tag_text)
    for keyword in keywords:
        wanted = visual_tokens(keyword)
        specific = wanted - GENERIC_VISUAL_TOKENS
        if not specific:
            continue
        matching = evidence & specific
        if not matching:
            continue
        if wanted & EXERCISE_VISUAL_TERMS and not matching & EXERCISE_VISUAL_TERMS:
            continue
        if (evidence & NATURE_TERMS) - wanted:
            continue
        if len(specific) > 1 and not specific.issubset(evidence):
            continue
        return True
    return False


def clip_quality(path: Path) -> str | None:
    """Reject corrupt files and consistently dark or near-featureless samples."""
    import cv2
    import numpy as np

    capture = cv2.VideoCapture(str(path))
    checks: list[str] = []
    try:
        count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not math.isfinite(count) or count < 1:
            return "unreadable_video"
        for fraction in (0.15, 0.45, 0.75):
            capture.set(cv2.CAP_PROP_POS_FRAMES, int((count - 1) * fraction))
            ok, frame = capture.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(cv2.resize(frame, (256, 144), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            if np.percentile(gray, 90) < 44 and gray.mean() < 28:
                checks.append("too_dark")
            elif cv2.Laplacian(gray, cv2.CV_64F).var() < 12 and gray.std() < 22:
                checks.append("low_detail")
            else:
                checks.append("pass")
    finally:
        capture.release()
    if len(checks) < 2:
        return "unreadable_video"
    if checks.count("pass") < 2:
        return max((x for x in checks if x != "pass"), key=checks.count)
    return None


def narration_duration_seconds(script: dict[str, Any], words_per_minute: int = DEFAULT_WPM) -> int:
    if words_per_minute <= 0:
        raise ValueError("words_per_minute must be positive")
    hook = script.get("hook", {})
    outro = script.get("outro", {})
    parts = [hook.get("narration", ""), outro.get("narration", ""), outro.get("disclaimer", "")]
    parts.extend(section.get("narration", "") for section in script.get("sections", []))
    words = sum(len(re.findall(r"\b[\w’'-]+\b", str(part))) for part in parts)
    return max(1, math.ceil(words * 60 / words_per_minute))


def _video_record(provider: str, item: dict[str, Any]) -> dict[str, Any] | None:
    if provider == "pexels":
        video_id = str(item.get("id", ""))
        files = item.get("video_files") or []
        usable = [
            file for file in files
            if file.get("link") and file.get("file_type", "").startswith("video/")
        ]
        if not video_id or not usable:
            return None
        selected = max(
            usable,
            key=lambda file: (
                int(file.get("width") or 0) * int(file.get("height") or 0),
                int(file.get("fps") or 0),
            ),
        )
        user = item.get("user") or {}
        title = item.get("url") or f"Pexels video {video_id}"
        tags = item.get("tags") or []
        return {
            "provider": provider,
            "id": video_id,
            "title": str(title),
            "tags": tags,
            "duration_seconds": max(1, int(item.get("duration") or 1)),
            "download_url": selected["link"],
            "source_url": item.get("url") or f"https://www.pexels.com/video/{video_id}/",
            "creator": user.get("name", "Unknown"),
            "creator_url": user.get("url", ""),
            "width": selected.get("width"),
            "height": selected.get("height"),
            "license": LICENSES[provider],
        }

    video_id = str(item.get("id", ""))
    videos = item.get("videos") or {}
    selected = videos.get("large") or videos.get("medium") or videos.get("small") or {}
    if not video_id or not selected.get("url"):
        return None
    return {
        "provider": provider,
        "id": video_id,
        "title": str(item.get("pageURL") or ""),
        "tags": item.get("tags", ""),
        "duration_seconds": max(1, int(item.get("duration") or 1)),
        "download_url": selected["url"],
        "source_url": item.get("pageURL") or f"https://pixabay.com/videos/id-{video_id}/",
        "creator": item.get("user", "Unknown"),
        "creator_url": item.get("userImageURL", ""),
        "width": selected.get("width"),
        "height": selected.get("height"),
        "license": LICENSES[provider],
    }


class BrollBank:
    def __init__(
        self,
        cache_dir: str | Path = DEFAULT_CACHE,
        pexels_api_key: str | None = None,
        pixabay_api_key: str | None = None,
        session: Any = None,
        threshold: float = DEFAULT_THRESHOLD,
        clip_seconds: int = DEFAULT_CLIP_SECONDS,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
        max_download_mb: int = 250,
        logger=print,
        inspect_clip=clip_quality,
    ):
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1")
        if clip_seconds <= 0 or cooldown_seconds < 0:
            raise ValueError("clip_seconds must be positive and cooldown_seconds non-negative")
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.pexels_key = pexels_api_key or os.getenv("PEXELS_API_KEY")
        self.pixabay_key = pixabay_api_key or os.getenv("PIXABAY_API_KEY")
        self.session = session or requests.Session()
        self.threshold = threshold
        self.clip_seconds = clip_seconds
        self.cooldown_seconds = cooldown_seconds
        self.max_download_bytes = max_download_mb * 1024 * 1024
        self.logger = logger
        self.inspect_clip = inspect_clip
        self.rejections: Counter[str] = Counter()
        self.quality_cache: dict[Path, str | None] = {}

    def _search_pexels(self, query: str) -> list[dict[str, Any]]:
        if not self.pexels_key:
            return []
        response = self.session.get(
            PEXELS_API,
            headers={"Authorization": self.pexels_key},
            params={"query": query, "per_page": 80, "orientation": "landscape"},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        return [
            record for item in payload.get("videos", [])
            if (record := _video_record("pexels", item)) is not None
        ]

    def _search_pixabay(self, query: str) -> list[dict[str, Any]]:
        if not self.pixabay_key:
            return []
        response = self.session.get(
            PIXABAY_API,
            params={
                "key": self.pixabay_key,
                "q": query,
                "per_page": 80,
                "safesearch": "true",
                "video_type": "film",
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        return [
            record for item in payload.get("hits", [])
            if (record := _video_record("pixabay", item)) is not None
        ]

    def search(self, keywords: list[str]) -> list[dict[str, Any]]:
        queries = []
        for keyword in keywords:
            keyword = str(keyword).strip()
            if keyword and keyword.lower() not in {q.lower() for q in queries}:
                queries.append(keyword)
            if len(queries) >= MAX_QUERY_KEYWORDS:
                break
        records: dict[tuple[str, str], dict[str, Any]] = {}
        for query in queries:
            for provider, searcher in (
                ("pexels", self._search_pexels),
                ("pixabay", self._search_pixabay),
            ):
                try:
                    for clip in searcher(query):
                        key = (clip["provider"], clip["id"])
                        if not visually_relevant(clip, keywords):
                            self.rejections["metadata_mismatch"] += 1
                            continue
                        clip["relevance_score"] = relevance_score(
                            clip["title"], clip["tags"], keywords
                        )
                        if clip["relevance_score"] >= self.threshold:
                            previous = records.get(key)
                            if previous is None or clip["relevance_score"] > previous["relevance_score"]:
                                records[key] = clip
                except (requests.RequestException, ValueError, KeyError) as exc:
                    self.logger(f"[b-roll] {provider} search failed for '{query}': {exc}")
        return sorted(
            records.values(),
            key=lambda clip: (-clip["relevance_score"], clip["provider"], clip["id"]),
        )

    def _download(self, clip: dict[str, Any]) -> dict[str, Any]:
        extension = Path(urlparse(clip["download_url"]).path).suffix.lower()
        if extension not in {".mp4", ".mov", ".webm", ".m4v"}:
            extension = ".mp4"
        filename = f"{clip['provider']}_{clip['id']}{extension}"
        destination = self.cache_dir / filename
        if not destination.exists() or destination.stat().st_size == 0:
            response = self.session.get(clip["download_url"], stream=True, timeout=60)
            response.raise_for_status()
            content_length = int(response.headers.get("Content-Length", "0") or 0)
            if content_length > self.max_download_bytes:
                raise BrollError(f"Clip {filename} exceeds the download size limit.")
            temporary = destination.with_suffix(destination.suffix + ".part")
            total = 0
            try:
                with temporary.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=1024 * 256):
                        if not chunk:
                            continue
                        total += len(chunk)
                        if total > self.max_download_bytes:
                            raise BrollError(f"Clip {filename} exceeds the download size limit.")
                        output.write(chunk)
                if total == 0:
                    raise BrollError(f"Provider returned an empty video for {filename}.")
                temporary.replace(destination)
            finally:
                if temporary.exists():
                    temporary.unlink()
        if destination not in self.quality_cache:
            self.quality_cache[destination] = self.inspect_clip(destination)
        reason = self.quality_cache[destination]
        if reason:
            self.rejections[reason] += 1
            raise BrollError(f"Visual quality: {reason}")
        result = dict(clip)
        result.pop("download_url", None)
        result["local_path"] = str(destination)
        result["cached"] = True
        return result

    def build(self, script: dict[str, Any], words_per_minute: int = DEFAULT_WPM) -> dict[str, Any]:
        self.rejections.clear()
        self.quality_cache.clear()
        sections = script.get("sections")
        if not isinstance(sections, list) or not sections:
            raise BrollError("Script JSON must contain a non-empty sections array.")
        duration = narration_duration_seconds(script, words_per_minute)
        scene_specs = []
        hook = script.get("hook") or {}
        if hook.get("narration"):
            scene_specs.append({
                "section": "hook",
                "narration": hook["narration"],
                "keywords": hook.get("b_roll_keywords") or [],
            })
        for index, section in enumerate(sections, start=1):
            scene_specs.append({
                "section": section.get("heading") or f"section_{index}",
                "narration": section.get("narration", ""),
                "keywords": section.get("b_roll_keywords") or section.get("keywords") or [],
            })
        outro = script.get("outro") or {}
        outro_narration = str(outro.get("narration", ""))
        disclaimer = str(outro.get("disclaimer", ""))
        if outro_narration or disclaimer:
            scene_specs.append({
                "section": "outro",
                "narration": (outro_narration + " " + disclaimer).strip(),
                "keywords": [],
            })

        total_words = sum(len(item["narration"].split()) for item in scene_specs)
        timeline_cursor = 0
        used_at: dict[tuple[str, str], int] = {}
        manifest_sections = []
        uncovered_total = 0

        for scene in scene_specs:
            words = len(scene["narration"].split())
            scene_duration = math.ceil(duration * words / max(1, total_words))
            scene_end = min(duration, timeline_cursor + scene_duration)
            candidates = self.search(scene["keywords"])
            assignments = []
            cursor = timeline_cursor
            failed_downloads: set[tuple[str, str]] = set()
            downloaded: dict[tuple[str, str], dict[str, Any]] = {}
            while cursor < scene_end:
                available = [
                    clip for clip in candidates
                    if (clip["provider"], clip["id"]) not in failed_downloads
                    and cursor - used_at.get((clip["provider"], clip["id"]), -10**9) >= self.cooldown_seconds
                ]
                if not available:
                    eligible_pool = [
                        clip for clip in candidates
                        if (clip["provider"], clip["id"]) not in failed_downloads
                    ]
                    if eligible_pool:
                        next_available_at = min(
                            used_at.get((clip["provider"], clip["id"]), -self.cooldown_seconds)
                            + self.cooldown_seconds
                            for clip in eligible_pool
                        )
                        gap_end = min(scene_end, max(cursor + 1, next_available_at))
                    else:
                        gap_end = scene_end
                    assignments.append({
                        "start_seconds": cursor,
                        "duration_seconds": gap_end - cursor,
                        "status": "uncovered_no_eligible_clip",
                    })
                    uncovered_total += gap_end - cursor
                    cursor = gap_end
                    continue
                candidate = available[0]
                key = (candidate["provider"], candidate["id"])
                try:
                    clip = downloaded.get(key) or self._download(candidate)
                    downloaded[key] = clip
                except (requests.RequestException, OSError, BrollError) as exc:
                    failed_downloads.add(key)
                    self.logger(f"[b-roll] download rejected ({key[0]}:{key[1]}): {exc}")
                    continue
                segment_length = min(
                    self.clip_seconds,
                    clip["duration_seconds"],
                    scene_end - cursor,
                )
                assignments.append({
                    "start_seconds": cursor,
                    "duration_seconds": segment_length,
                    "status": "covered",
                    "clip": clip,
                })
                used_at[key] = cursor
                cursor += segment_length

            covered = sum(item["duration_seconds"] for item in assignments if item["status"] == "covered")
            if not candidates or covered == 0:
                self.logger(
                    f"[b-roll] NO GOOD CLIP for section '{scene['section']}' "
                    f"(keywords: {', '.join(scene['keywords']) or 'none'})"
                )
            elif covered < scene_duration:
                self.logger(
                    f"[b-roll] PARTIAL coverage for section '{scene['section']}': "
                    f"{covered}/{scene_duration}s; gaps retained, no unrelated footage substituted."
                )
            manifest_sections.append({
                "section": scene["section"],
                "start_seconds": timeline_cursor,
                "duration_seconds": scene_duration,
                "keywords": scene["keywords"],
                "clips": assignments,
                "coverage_seconds": covered,
                "uncovered_seconds": scene_duration - covered,
            })
            timeline_cursor = scene_end

        return {
            "topic": script.get("topic", ""),
            "provider_order": ["pexels", "pixabay"],
            "duration_seconds": duration,
            "words_per_minute": words_per_minute,
            "relevance_threshold": self.threshold,
            "reuse_cooldown_seconds": self.cooldown_seconds,
            "license_note": (
                "Review each provider's current license and any clip-specific restrictions "
                "before publishing. Attribution and source metadata are retained below."
            ),
            "sections": manifest_sections,
            "gate_rejections": dict(self.rejections),
            "uncovered_seconds": uncovered_total,
        }


def main(argv: list[str] | None = None, bank: BrollBank | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a licensed long-form B-roll bank from script JSON.")
    parser.add_argument("--script", required=True, help="Long-form script JSON file.")
    parser.add_argument("--output", default="output/long_form_broll_manifest.json")
    parser.add_argument("--cache-dir", default=DEFAULT_CACHE)
    parser.add_argument("--wpm", type=int, default=DEFAULT_WPM)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    args = parser.parse_args(argv)
    try:
        script = json.loads(Path(args.script).read_text(encoding="utf-8"))
        if not isinstance(script, dict):
            raise BrollError("Script file must contain a JSON object.")
        if bank is None:
            if not os.getenv("PEXELS_API_KEY") and not os.getenv("PIXABAY_API_KEY"):
                raise BrollError("Set PEXELS_API_KEY and/or PIXABAY_API_KEY.")
            bank = BrollBank(cache_dir=args.cache_dir, threshold=args.threshold)
        manifest = bank.build(script, words_per_minute=args.wpm)
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"B-roll manifest saved to {destination}; "
            f"{manifest['duration_seconds']}s narration, "
            f"{manifest['uncovered_seconds']}s without matched footage."
        )
        return 0
    except (OSError, ValueError, BrollError, requests.RequestException) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
