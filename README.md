# Piper / Home Assistant Benchmark

This script measures text-to-speech generation through a Piper TTS engine
configured in Home Assistant. It submits several English test messages,
downloads the generated audio, and reports elapsed time and a real-time factor
(RTF). It can optionally save the audio files locally.

## What you need

- Home Assistant reachable from the computer running the script.
- The Piper integration set up in Home Assistant and a TTS entity, normally
  named `tts.piper`.
- A Home Assistant long-lived access token for a user allowed to use that TTS
  entity. Create one from your Home Assistant user profile's security settings.
- Python 3.8 or newer.
- On macOS, `afinfo` (included with macOS) is used to measure MP3 duration.
  WAV duration is read using Python's standard library.

The script uses only Python standard-library modules; no `pip install` step is
needed.

## Configure and run

Open Terminal and go to the directory containing `piper-test.py`:

```sh
cd /path/to/piper-benchmark
```

In the default macOS shell, zsh, enter the following. The token prompt is
hidden, and the token is not saved in shell history:

```zsh
read -s "HA_TOKEN?Paste your Home Assistant token: "
echo
export HA_TOKEN
export HA_URL="http://homeassistant.local:8123"
python3 piper-test.py
unset HA_TOKEN
```

Replace the example URL with the base URL for your Home Assistant instance,
including its port when needed. `HA_URL` can be omitted when the instance is
reachable at the script's default address (`http://homeassistant.local:8123`).
Keep the script running in the same Terminal session where you set `HA_TOKEN`.

The entity ID defaults to `tts.piper`. If your Home Assistant TTS entity has a
different ID, update `TTS_ENTITY` near the top of the script.

## Save generated audio

Pass `--audio-dir` with a destination directory to save the warm-up audio and
every benchmark sample:

```sh
python3 piper-test.py --audio-dir ./piper-audio
```

The directory is created if it does not exist. Each invocation gets a unique
filename prefix, so it does not overwrite files from a previous run. A normal
run saves one warm-up file and 20 benchmark files (five repeats at each of four
text lengths). The extension follows the audio format returned by Home
Assistant.

To see command-line options:

```sh
python3 piper-test.py --help
```

## Understanding the results

The default test uses 10, 50, 150, and 300 words, with five runs per length,
plus one warm-up request. The warm-up is not included in the reported
statistics.

- **Elapsed time** covers the Home Assistant TTS API request and downloading
  its audio response. It excludes local audio-file writing.
- **Audio duration** is read from the returned WAV or MP3. MP3 duration
  inspection on this script uses macOS `afinfo`.
- **RTF** is elapsed time divided by audio duration. An RTF below 1 means the
  measured request-and-download time was shorter than the generated audio's
  playback duration; it is not a measurement of Piper synthesis time alone.
- Each repeat changes the text slightly to avoid reusing cached audio.

The script prints the configured Home Assistant engine entity. It does **not**
currently discover the Piper voice/model selected in Home Assistant; configure
that voice in the Piper integration settings.

## Troubleshooting

- **`Set HA_TOKEN ...`**: Set the token in the same Terminal session before
  running the script.
- **HTTP 401/403**: Check that the token is current and belongs to a Home
  Assistant user authorized to use the TTS entity.
- **Cannot reach Home Assistant / connection refused**: Check `HA_URL`, that
  Home Assistant is running, and that this computer can reach it over the
  network or VPN.
- **TTS request returns another HTTP error**: Confirm that the entity ID in
  `TTS_ENTITY` exists and that the Piper integration is working in Home
  Assistant.
- **MP3 duration cannot be read**: Run on macOS with the system `afinfo`
  command available, or configure Home Assistant to return WAV if supported by
  your TTS setup.

Do not share your access token or commit it to source control. If a token is
exposed, revoke it in Home Assistant and create a replacement.

## License

This project is distributed under the MIT License. See [LICENSE](./LICENSE).
