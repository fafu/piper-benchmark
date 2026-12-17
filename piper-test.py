
import argparse
import os
import time
import json
import wave
import io
import re
import shutil
import subprocess
import tempfile
import uuid
import urllib.error
import urllib.request
import statistics
from pathlib import Path
from urllib.parse import urljoin, urlsplit

# -------------------------------
# KONFIGURATION
# -------------------------------

# Override HA_URL for a different Home Assistant address. HA_TOKEN must be
# supplied through the environment; do not put access tokens in this file.
HA_URL = os.environ.get("HA_URL", "http://homeassistant.local:8123").rstrip("/")
HA_TOKEN = os.environ.get("HA_TOKEN")
# This must be the TTS entity ID configured in Home Assistant. The selected
# Piper voice/model is managed there and is not currently discovered by script.
TTS_ENTITY = "tts.piper"

REPEATS = 5
WORD_COUNTS = [10, 50, 150, 300]

# -------------------------------
# TESTTEXTE
# -------------------------------

sentence = (
    "The Home Assistant system is running a performance test. "
    "Piper is generating this English speech using the Lessac voice. "
)

def make_text(count, variant=None):
    words = sentence.split()
    if variant is not None:
        words[6:9] = ["benchmark", "number", str(variant)]
    return " ".join(
        (words * ((count // len(words)) + 1))[:count]
    )


def open_url(request, timeout, operation):
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"{operation} failed with HTTP {error.code}: {error.reason}"
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(
            f"Cannot reach {request.full_url}: {error.reason}. "
            "Check HA_URL and network/VPN access to Home Assistant."
        ) from error


def get_audio_duration(audio_data, content_type):
    if content_type and "wav" in content_type.lower():
        try:
            with wave.open(io.BytesIO(audio_data), "rb") as wav:
                return wav.getnframes() / wav.getframerate()
        except (wave.Error, EOFError, ZeroDivisionError) as error:
            raise RuntimeError(f"Unable to read WAV duration: {error}") from error

    if content_type and "mpeg" in content_type.lower():
        # macOS includes afinfo, which can read the duration of downloaded MP3s.
        afinfo = shutil.which("afinfo")
        if not afinfo:
            raise RuntimeError("Cannot read MP3 duration: macOS afinfo was not found.")

        with tempfile.NamedTemporaryFile(suffix=".mp3") as audio_file:
            audio_file.write(audio_data)
            audio_file.flush()
            try:
                result = subprocess.run(
                    [afinfo, audio_file.name],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=30
                )
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                raise RuntimeError(f"Unable to inspect MP3 audio: {error}") from error

        match = re.search(r"estimated duration:\s*([\d.]+)\s*sec", result.stdout)
        if not match:
            raise RuntimeError("afinfo did not report an MP3 duration.")
        return float(match.group(1))

    return None


# -------------------------------
# TTS GENERIERUNG
# -------------------------------


def generate(text, audio_path=None):
    payload = {
        "engine_id": TTS_ENTITY,
        "message": text,
        "cache": False
    }

    request = urllib.request.Request(
        HA_URL.rstrip("/") + "/api/tts_get_url",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {HA_TOKEN}",
            "Content-Type": "application/json"
        },
        method="POST"
    )

    # Measure the API request and audio download together, excluding local disk I/O.
    start = time.perf_counter()

    with open_url(request, timeout=180, operation="TTS request") as response:
        result = json.loads(response.read())

    audio_url = urljoin(
        HA_URL.rstrip("/") + "/",
        result["path"].lstrip("/")
    )

    audio_request = urllib.request.Request(
        audio_url,
        headers={"Authorization": f"Bearer {HA_TOKEN}"}
    )

    download_start = time.perf_counter()

    with open_url(audio_request, timeout=60, operation="Audio download") as response:
        audio_data = response.read()
        content_type = response.headers.get("Content-Type")

    download_time = time.perf_counter() - download_start
    elapsed = time.perf_counter() - start

    print("\n--- AUDIO DIAGNOSE ---")
    print("TTS-API-Zeit:", round(download_start - start, 3), "s")
    print("Content-Type:", content_type)
    print("Dateigröße:", len(audio_data), "Bytes")
    print("Dateikopf:", audio_data[:16].hex())
    print("Downloadzeit:", round(download_time, 3), "s")

    duration = get_audio_duration(audio_data, content_type)
    if duration is not None:
        print("Audio-Dauer:", round(duration, 3), "s")
    else:
        print("Audio-Dauer: nicht unterstützt für diesen Content-Type")

    if audio_path is not None:
        if content_type and "wav" in content_type.lower():
            extension = ".wav"
        elif content_type and "mpeg" in content_type.lower():
            extension = ".mp3"
        else:
            extension = Path(urlsplit(audio_url).path).suffix or ".audio"
        saved_path = audio_path.with_suffix(extension)
        saved_path.write_bytes(audio_data)
        print("Audio gespeichert:", saved_path)

    return elapsed, duration

# -------------------------------
# BENCHMARK
# -------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Benchmark Piper through Home Assistant."
    )
    parser.add_argument(
        "--audio-dir",
        type=Path,
        metavar="DIR",
        help="also save generated warm-up and benchmark audio files in DIR"
    )
    args = parser.parse_args()

    if not HA_TOKEN:
        raise SystemExit("Set HA_TOKEN to a Home Assistant long-lived access token.")

    if args.audio_dir:
        args.audio_dir.mkdir(parents=True, exist_ok=True)
        run_id = uuid.uuid4().hex[:8]
    else:
        run_id = None

    def audio_path(name):
        if args.audio_dir is None:
            return None
        return args.audio_dir / f"piper-{run_id}-{name}"

    print("\nPIPER / HOME ASSISTANT BENCHMARK")
    print("Voice:", "Configured in Home Assistant; not detected by this script")
    print("Repeats:", REPEATS)

    # Warm-up: nicht in die Messreihe einrechnen
    print("\nWarm-up...")
    generate("This is a Piper benchmark warm up.", audio_path("warmup"))

    print("\nErgebnisse:\n")

    for count in WORD_COUNTS:
        times = []
        rtfs = []

        for run in range(REPEATS):
            # Unique text prevents Home Assistant from returning a cached result.
            text = make_text(count, time.time_ns() % 1_000_000)
            elapsed, duration = generate(
                text,
                audio_path(f"{count}-words-run-{run + 1}")
            )
            times.append(elapsed)

            if duration:
                rtfs.append(elapsed / duration)

            print(
                f"{count:3} Wörter | "
                f"Durchlauf {run+1}: "
                f"{elapsed:.3f}s | "
                f"Audio: {duration if duration else 'n/a'}"
            )

        print("-" * 60)
        print(f"Textlänge: {count} Wörter")
        print(f"Durchschnitt: {statistics.mean(times):.3f}s")
        print(f"Minimum:      {min(times):.3f}s")
        print(f"Maximum:      {max(times):.3f}s")

        if rtfs:
            print(f"RTF:          {statistics.mean(rtfs):.3f}")

        print()

    print("BENCHMARK BEENDET")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
