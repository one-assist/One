# Runtime Requirements and Clone Verification

This guide lists everything needed to run ONE from a fresh clone and separates Python packages, native tools, downloaded models, credentials, and platform-specific commands.

## 1. Fresh-clone checklist

Run these commands from the repository root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests
```

`pip check` validates that installed package versions have compatible declared dependencies. The unit tests do not require microphone input, Piper playback, Spotify credentials, or a Gemini key.

To verify that Slint can parse the interface without opening the full application:

```bash
python -c "import slint; slint.load_file('frontend/app-window.slint'); print('Slint UI loaded')"
```

## 2. Python dependencies

`requirements.txt` pins the runtime packages tested by this repository:

| Package | Used by | Reason |
| --- | --- | --- |
| `dateparser` | `database/methods.py` | Converts spoken date expressions into task deadlines. |
| `faster-whisper` | `src/audio/speech.py` | Local English speech-to-text. |
| `google-genai` | `src/commands/apis.py` | Gemini client. |
| `huggingface-hub` | Faster-Whisper model retrieval | Supports the first-run model download/cache flow. |
| `joblib` | `src/classifier/model.py` | Loads the serialized intent-classification pipeline. |
| `numpy` | `src/audio/listener.py` | Converts microphone samples for VAD and Whisper. |
| `piper-tts` | `src/audio/speech.py` | Runs the local Piper synthesizer module. |
| `python-dotenv` | `src/commands/apis.py` | Loads `.env` credentials. |
| `scikit-learn` | `src/classifier/model.py` | TF-IDF and logistic-regression intent classifier. |
| `slint` | `src/main.py` | Native desktop UI and its Python binding. |
| `sounddevice` | `src/audio/listener.py` | PortAudio microphone capture. |
| `spotipy` | `src/commands/apis.py` | Spotify OAuth and playback control. |
| `webrtcvad-wheels` | `src/audio/listener.py` | Voice activity detection. |

`joblib` is declared explicitly because the project imports it directly. It can also be installed indirectly by scikit-learn, but direct declaration makes the runtime contract clear and robust.

## 3. Native system dependencies

Python installation alone is not sufficient for audio input/output.

| Native dependency | Check | Purpose |
| --- | --- | --- |
| PortAudio | `python -c "import sounddevice; print(sounddevice.query_devices())"` | Microphone capture backend. |
| FFmpeg / ffplay | `ffplay -version` | Plays Piper-generated `speech.wav`. |
| Audio input permission/device | Use the `sounddevice` command above | The listener needs a usable default input device. |

Linux install examples:

```bash
# Debian / Ubuntu
sudo apt update
sudo apt install portaudio19-dev ffmpeg

# Arch Linux
sudo pacman -S portaudio ffmpeg
```

If the device command lists no usable input, fix the operating-system audio configuration before starting ONE. This is not a Python-package issue.

## 4. Models and network use

### Included in the repository

Piper uses these tracked files:

```text
src/audio/voices/en_US-lessac-medium.onnx
src/audio/voices/en_US-lessac-medium.onnx.json
```

`src/audio/speech.py` verifies both files before synthesizing. If either is absent, it logs an error and skips spoken output instead of terminating the assistant.

### Downloaded on first use

`preload_model()` creates Faster-Whisper's `WhisperModel("base.en", device="cpu", compute_type="int8")`. The model is fetched and cached by the underlying model tooling when not already available locally. The first successful startup therefore requires internet access and can take longer than later starts. The Slint window stays responsive while this runs in a background thread.

For privacy-sensitive use after that cache is populated, normal transcription is local. Gemini and Spotify remain network services whenever their commands are used.

## 5. Environment variables

Create `.env` from `.env.example`. Keep `.env` private; it is ignored by Git.

| Variable | Required for | Behavior if absent |
| --- | --- | --- |
| `GEMINI_API_KEY` | Gemini questions | A Gemini call cannot authenticate. |
| `SPOTIPY_CLIENT_ID` | Spotify | OAuth client cannot be created. |
| `SPOTIPY_CLIENT_SECRET` | Spotify | OAuth client cannot be created. |
| `SPOTIPY_REDIRECT_URI` | Spotify | OAuth callback cannot be completed. |

No credentials are required to run the UI, local task commands, local Whisper transcription, or Piper speech after the first model download.

## 6. Platform-specific actions

ONE currently targets a Linux desktop. The following actions rely on commands or services outside this repository:

| Action | External program/service |
| --- | --- |
| Open/close application | The target executable and Linux process behavior. |
| Search | Default browser configured for Python's `webbrowser`. |
| Play, stop, resume, next music | Spotify client plus `spotify-launcher` and/or `playerctl`, depending on the action. |
| Volume up/down | `wpctl` from WirePlumber/PipeWire. |
| System update | `sudo pacman -Syu` on Arch-based Linux. |

A missing external executable causes that command to fail even if the Python environment installed correctly. Install/configure the tool or avoid the command. Do not run ONE with elevated privileges just to make unrelated commands work.

## 7. Common startup failures

| Symptom | Likely cause | Resolution |
| --- | --- | --- |
| `No module named ...` | Virtual environment inactive or packages not installed. | Activate `.venv`, then run `python -m pip install -r requirements.txt`. |
| `ffplay` not found | FFmpeg missing or not on `PATH`. | Install FFmpeg and verify `ffplay -version`. |
| Listener stops or no input appears | No default microphone / PortAudio issue. | Check `sounddevice.query_devices()` and OS microphone permissions. |
| `Speech recognition failed to load` | First model download failed or the local Whisper model cannot initialize. | Check internet on first run, disk space, and logs; then restart. |
| Piper voice files are missing | Incomplete clone or files removed. | Restore `src/audio/voices/` from Git. |
| Gemini response error | Invalid/missing API key, network/service failure. | Configure `GEMINI_API_KEY`; inspect logs for the API error. |
| Spotify OAuth/playback error | Missing credentials, invalid redirect URI, no Premium/active device. | Verify the Spotify developer configuration and account/device state. |

## 8. CI coverage and limits

GitHub Actions installs `requirements.txt`, runs `pip check`, compiles Python source, performs focused Ruff error checks, and runs the test suite on Python 3.12 and 3.13. It intentionally does not open a desktop window, use a microphone, play audio, authenticate with cloud services, or execute system-control commands. Those integrations must be verified on a real desktop environment.
