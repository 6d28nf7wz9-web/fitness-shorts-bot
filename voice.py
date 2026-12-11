
import asyncio
import json
import os
import subprocess

VOICE = os.getenv("TTS_VOICE", "en-US-AndrewNeural")
FALLBACK_VOICE = os.getenv("TTS_FALLBACK_VOICE", "en-US-GuyNeural")

# Narration engine: "kokoro" (default since Dec 5, 2026) or "edge".
# Kokoro runs locally on the CPU through onnxruntime, see kokoro_voice.py.
# Set TTS_ENGINE=edge to go back to edge-tts without touching any other code.
ENGINE = os.getenv("TTS_ENGINE", "kokoro").strip().lower()
KOKORO_VOICE = os.getenv("KOKORO_VOICE") or "am_michael"
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED") or 1.08)

# The showman narration. am_onyx at 0.88 is the voice approved with the character
# on 2026-12-09, and it is still the default until the replacement is cleared.
#
# The owner picked am_fenrir at 1.05 on 2026-12-11 after hearing six samples of
# the same two lines: the old voice read as flat (median pitch 86 Hz moving about
# 12 Hz across the read) and he called it boring, while am_fenrir sits at 138 Hz
# and moves about 55 Hz. It is not the default yet on purpose. The faster voice
# shortens the audio by about 17 percent, and the opening hook has a tenth of a
# second of headroom at the new pace, so it renders as a preview through the
# showman_voice workflow input first and becomes the default only once the owner
# has cleared that preview. A build with no input uses the old voice.
SHOWMAN_VOICE = os.getenv("SHOWMAN_VOICE") or "am_onyx"
SHOWMAN_SPEED = float(os.getenv("SHOWMAN_SPEED") or 0.88)


def narration_settings() -> tuple[str, float]:
    """The Kokoro voice and speed for this slot's look."""
    if (os.getenv("LOOK") or "").strip().lower() == "showman":
        return SHOWMAN_VOICE, SHOWMAN_SPEED
    return KOKORO_VOICE, KOKORO_SPEED

RATE = "+8%"
OUT_DIR = "output/audio"

MAX_RETRIES = 3
RETRY_DELAY = 5
REQUEST_TIMEOUT = 45


def get_duration(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    duration = float(result.stdout.strip())

    if duration <= 0:
        raise RuntimeError("Invalid audio duration")

    return duration


async def try_voice(text, path, voice):
    import edge_tts

    temp_path = path + ".tmp.mp3"

    try:
        if os.path.exists(temp_path):
            os.remove(temp_path)

        communicate = edge_tts.Communicate(
            text=text,
            voice=voice,
            rate=RATE,
        )

        await asyncio.wait_for(
            communicate.save(temp_path),
            timeout=REQUEST_TIMEOUT,
        )

        if not os.path.exists(temp_path):
            raise RuntimeError("No audio file was created")

        if os.path.getsize(temp_path) < 1000:
            raise RuntimeError("Audio file is too small")

        # Validate the MP3 file and its duration
        get_duration(temp_path)

        # Replace the final file only after validation
        os.replace(temp_path, path)

        return True

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


async def try_kokoro(text, path, voice):
    """Narrate one scene with Kokoro and validate the result like the edge path."""
    import kokoro_voice

    temp_path = path + ".tmp.mp3"

    try:
        if os.path.exists(temp_path):
            os.remove(temp_path)

        await asyncio.to_thread(
            kokoro_voice.synthesize_mp3,
            text,
            temp_path,
            voice=voice,
            speed=narration_settings()[1],
        )

        if not os.path.exists(temp_path):
            raise RuntimeError("No audio file was created")

        if os.path.getsize(temp_path) < 1000:
            raise RuntimeError("Audio file is too small")

        get_duration(temp_path)

        os.replace(temp_path, path)

        return True

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


async def make_audio_kokoro(text, path):
    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            print(
                f"Trying Kokoro voice {narration_settings()[0]} "
                f"(attempt {attempt}/{MAX_RETRIES})"
            )

            voice, _ = narration_settings()
            await try_kokoro(text, path, voice)

            print(f"Audio created successfully using Kokoro {voice}")
            return f"kokoro:{voice}"

        except Exception as e:
            last_error = e

            print(f"[kokoro - attempt {attempt}] Failed: {str(e)[:200]}")

            if attempt < MAX_RETRIES:
                delay = RETRY_DELAY * attempt
                print(f"Retrying in {delay} seconds...")
                await asyncio.sleep(delay)

    # No silent fallback to edge-tts: a Kokoro run that quietly changed voice
    # would make the preview useless and hide the failure.
    raise RuntimeError(
        f"Could not create audio for: {text[:40]}. "
        f"Last Kokoro error: {last_error}"
    )


async def make_audio(text, path):
    if ENGINE == "kokoro":
        return await make_audio_kokoro(text, path)

    voices = [VOICE]

    if FALLBACK_VOICE != VOICE:
        voices.append(FALLBACK_VOICE)

    last_error = None

    for voice in voices:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                print(
                    f"Trying voice {voice} "
                    f"(attempt {attempt}/{MAX_RETRIES})"
                )

                await try_voice(text, path, voice)

                print(f"Audio created successfully using {voice}")
                return voice

            except Exception as e:
                last_error = e

                print(
                    f"[{voice} - attempt {attempt}] "
                    f"Failed: {str(e)[:200]}"
                )

                if attempt < MAX_RETRIES:
                    delay = RETRY_DELAY * attempt
                    print(f"Retrying in {delay} seconds...")
                    await asyncio.sleep(delay)

    raise RuntimeError(
        f"Could not create audio for: {text[:40]}. "
        f"Last error: {last_error}"
    )


async def build_audio():
    """Narrate every scene of output/script.json. Returns the audio_info list."""
    with open("output/script.json", encoding="utf-8") as f:
        script = json.load(f)

    os.makedirs(OUT_DIR, exist_ok=True)

    info = []

    for i, scene in enumerate(script["scenes"], 1):
        narration = scene.get("narration", "").strip()

        if not narration:
            raise RuntimeError(f"Scene {i} has empty narration")

        path = f"{OUT_DIR}/scene_{i}.mp3"

        used_voice = await make_audio(narration, path)

        seconds = round(get_duration(path), 2)

        info.append({
            "scene": i,
            "file": path,
            "seconds": seconds,
            "voice": used_voice,
        })

        print(f"Scene {i}: {seconds}s")

    total = round(sum(item["seconds"] for item in info), 1)

    with open("output/audio_info.json", "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)

    print("\nVoice generation completed!")
    if ENGINE == "kokoro":
        print(f"Engine: kokoro ({narration_settings()[0]}, speed {narration_settings()[1]})")
    else:
        print(f"Primary voice: {VOICE}")
        print(f"Fallback voice: {FALLBACK_VOICE}")
    print(f"Total narration: {total}s")

    if total > 55:
        print("Warning: over 55 seconds. Shorts work best under 60.")

    print("Saved to output/audio_info.json")
    return info


async def main():
    await build_audio()


if __name__ == "__main__":
    asyncio.run(main())
