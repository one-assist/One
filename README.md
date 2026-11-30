# ONE

![Python Version](https://img.shields.io/badge/python-3.12%2B-blue)
![Status](https://img.shields.io/badge/status-active-success)

ONE is a desktop voice assistant written in Python. It records speech, detects the end of an utterance, transcribes it locally, classifies and parses the command, then performs supported desktop, task, media, or cloud-assistant actions. Its Slint interface provides a voice orb, explicit assistant status, and a session-only results sidebar.

> **Platform note:** the application is currently developed and tested on Linux. Some actions deliberately invoke Linux-specific commands or tools, such as `playerctl`, `wpctl`, `pacman`, and `ffplay`.

## Contents

- [Quick start](#quick-start)
- [Runtime requirements](#runtime-requirements)
- [Configuration](#configuration)
- [Running ONE](#running-one)
- [What happens at startup](#what-happens-at-startup)
- [Session results sidebar](#session-results-sidebar)
- [Project layout](#project-layout)
- [Documentation](#documentation)

## Quick start

```bash
git clone https://github.com/one-assist/One.git
cd One
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
python -m src.main
```

On Windows PowerShell, activate the environment with:

```powershell
.\.venv\Scripts\Activate.ps1
```

The desktop-command integrations are Linux-oriented, so Windows activation only prepares the Python environment; it does not make those commands portable.

## Runtime requirements

### Required software

| Requirement | Why it is needed |
| --- | --- |
| Python 3.12 or newer | Runs ONE and installs the pinned Python dependencies. CI also tests Python 3.13. |
| A microphone and working input device | Supplies audio to `sounddevice`. |
| PortAudio | Native audio backend used by `sounddevice`. |
| FFmpeg (`ffplay` on `PATH`) | Plays the WAV files produced by Piper text-to-speech. |
| Internet on the first run | Faster-Whisper downloads the `base.en` transcription model if it is not already cached. |

Install the native audio and playback packages before installing Python dependencies:

```bash
# Debian / Ubuntu
sudo apt update
sudo apt install portaudio19-dev ffmpeg

# Arch Linux
sudo pacman -S portaudio ffmpeg
```

The Piper English voice files are tracked under `src/audio/voices/`; cloning the repository includes them. They do not need a separate download.

### Optional command integrations

| Feature | Additional requirement |
| --- | --- |
| Gemini questions | A `GEMINI_API_KEY` in `.env` and network access. |
| Spotify playback | Spotify Premium, a registered Spotify application, and the three `SPOTIPY_*` variables. |
| Media controls | A compatible player plus `playerctl`. |
| Volume commands | WirePlumber/PipeWire `wpctl`. |
| System updates | An Arch-based system with `pacman`; the action invokes `sudo pacman -Syu`. |

See [docs/runtime-requirements.md](docs/runtime-requirements.md) for clone verification and troubleshooting.

## Configuration

Copy the example environment file and set only the integrations you plan to use:

```bash
cp .env.example .env
```

```dotenv
GEMINI_API_KEY="your_gemini_key"
SPOTIPY_CLIENT_ID="your_client_id"
SPOTIPY_CLIENT_SECRET="your_client_secret"
SPOTIPY_REDIRECT_URI="http://localhost:8888/callback"
```

`.env` is ignored by Git. Do not commit real credentials. ONE can start without these values, but Gemini or Spotify commands will fail when invoked until the corresponding credentials are configured.

## Running ONE

With the virtual environment activated, run:

```bash
python -m src.main
```

At startup, the Slint window opens immediately while Faster-Whisper loads in a background thread. The orb cannot enable listening until that model has loaded. Click the orb to start or stop microphone listening. The status text below it reports loading, listening-related command processing, and completion states.

## What happens at startup

1. `src.main` loads `frontend/app-window.slint` and creates the window.
2. It starts a background Whisper preload thread, preventing model initialization from freezing the UI.
3. It starts the background audio listener thread, which waits for the UI to enable listening.
4. Slint timers transfer safe UI snapshots from shared state to UI properties, update the speaking animation, and refresh session results only after they change.
5. When listening is enabled, audio frames flow through VAD, Whisper transcription, intent classification, parsing, and the action handlers.

For the exact UI/state integration, see [docs/interface.md](docs/interface.md).

## Session results sidebar

Open the sidebar using the menu button at the upper-right of the window. It is an in-memory session view and does **not** persist its contents to disk.

- Results are grouped into nested category containers such as **Tasks**, **Gemini**, and **Command history**.
- Each category contains its own result cards.
- Both category containers and their cards are ordered from newest to oldest.
- The vertical scrollbar and drag-to-pan support browsing long results.
- **Clear** removes only the sidebar results for the current session; it does not delete database tasks, command-history records, or configuration.
- Closing the sidebar preserves its results until **Clear** is used or ONE exits.

## Project layout

```text
One/
├── .github/workflows/       # Continuous-integration workflow
├── database/                # SQLite manager and task/history helpers
├── docs/                    # User, runtime, UI, audio, API, and database guides
├── frontend/                # Slint window and voice-orb components
├── src/
│   ├── ast/                 # Parsed-command execution
│   ├── audio/               # Capture, Whisper transcription, Piper speech
│   ├── classifier/          # Intent model, training data, serialized model
│   ├── commands/            # Action routing and external integrations
│   ├── lexer/               # Command tokenization
│   ├── parser/              # Command parsing
│   └── utils/               # Shared runtime state and configuration
├── tests/                   # Automated tests
└── requirements.txt         # Pinned Python runtime dependencies
```

## Documentation

- [Introduction and command use](docs/introduction.md)
- [UI and Slint integration](docs/interface.md)
- [Runtime requirements and clone verification](docs/runtime-requirements.md)
- [Audio listener and processing pipeline](docs/listener.md)
- [Speech, Whisper, and Piper](docs/speech.md)
- [Intent classifier](docs/model.md)
- [Gemini and Spotify APIs](docs/apis.md)
- [SQLite database layer](docs/database.md)
- [Contributing guide](CONTRIBUTING.md)
- [Code of conduct](CODE_OF_CONDUCT.md)
