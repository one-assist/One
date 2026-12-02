# Speech, Transcription, and Spoken Feedback

The audio implementation is split between `src/audio/listener.py`, which captures microphone frames, and `src/audio/speech.py`, which loads Whisper, transcribes captured audio, asks follow-up questions, and produces spoken feedback.

## Dependencies and assets

| Component | Source | Requirement |
| --- | --- | --- |
| Speech-to-text | `faster-whisper` | The `base.en` model is downloaded/cached at first successful load. |
| Text-to-speech | `piper-tts` | Uses the bundled Lessac English voice under `src/audio/voices/`. |
| Playback | `ffplay` | Installed by FFmpeg and available on `PATH`. |
| Speaking animation | `state.is_speaking` | Read by the Slint UI timer. |

This project does **not** use `gTTS`. It uses local Piper synthesis, so text is not sent to a hosted TTS service.

## Whisper model lifecycle

`preload_model()` is started by `src/main.py` in a daemon thread:

```python
model = WhisperModel("base.en", device="cpu", compute_type="int8")
```

- `"base.en"` selects the English base model.
- `device="cpu"` uses CPU inference, avoiding a GPU requirement.
- `compute_type="int8"` lowers memory/CPU cost relative to higher precision.
- `_model_lock`, `_model_loading`, and `_model_loaded` prevent concurrent loading attempts.
- The Slint readiness timer calls `model_load_finished()` and `model_is_ready()` to update the interface without blocking it.

`get_model()` waits for the shared preload attempt when transcription starts before it completes. It raises a clear runtime error if loading failed rather than returning an invalid model reference.

## Transcription

`transcribe_audio(audio)` sends a captured NumPy audio array to Whisper with English-language and VAD-related parameters:

```python
segments, _ = get_model().transcribe(
    audio,
    language="en",
    condition_on_previous_text=False,
    no_speech_threshold=0.6,
    vad_filter=True,
    beam_size=3,
    temperature=[0.0, 0.2, 0.4, 0.6],
    compression_ratio_threshold=2.4,
    log_prob_threshold=-1.0,
    initial_prompt=prompts,
)
```

| Parameter | Effect |
| --- | --- |
| `language="en"` | Optimizes recognition for the command language currently supported by ONE. |
| `condition_on_previous_text=False` | Avoids one command influencing the next utterance. |
| `no_speech_threshold` and `vad_filter` | Help discard silence/noise. |
| `beam_size=3` | Balances decoding quality and CPU response time. |
| `temperature` | Lets Whisper fall back across increasingly flexible decoding temperatures. |
| `compression_ratio_threshold`, `log_prob_threshold` | Reject likely low-quality/hallucinated output. |
| `initial_prompt` | Biases transcription toward known command vocabulary. |

Every returned segment is normalized through `clean_text()`: surrounding whitespace and selected punctuation are removed and the output is lowercased. The action pipeline receives this normalized value.

## Piper text-to-speech

`speech(text)` synthesizes a temporary WAV file through the Python module entry point:

```python
subprocess.run(
    [
        sys.executable,
        "-m", "piper",
        "--model", str(PIPER_MODEL_PATH),
        "--config", str(PIPER_CONFIG_PATH),
        "--output-file", str(output_path),
    ],
    input=text,
    text=True,
)
```

Each element is intentional:

| Element | Why it is used |
| --- | --- |
| `sys.executable` | Uses Piper from the same virtual environment that launched ONE. |
| `-m piper` | Runs Piper's installed Python module without requiring a separately installed shell command. |
| `--model` | Points Piper to the tracked `.onnx` voice model. |
| `--config` | Supplies the matching voice configuration JSON. |
| `--output-file` | Writes the synthesized audio to `speech.wav`. |
| `input=text`, `text=True` | Sends the supplied Python string to Piper's standard input. |

Before running Piper, the code checks that both voice files exist. After a successful synthesis it calls:

```python
ffplay -nodisp -autoexit speech.wav
```

`-nodisp` prevents FFplay from opening a video window and `-autoexit` makes the player exit when the WAV ends.

`state.is_speaking` is set to `True` immediately before synthesis/playback and reset in `finally`. The `finally` block also removes `speech.wav`, including on failures. This guarantees that the Slint speaking animation stops and the temporary audio file is not retained after an exception or nonzero player exit.

## Follow-up answers

Actions such as task creation require additional voice answers. `ask_user(question)` first calls `speech(question)`, then uses `limited_hear()` to isolate the reply:

1. Pending audio in `state.q` is discarded.
2. `state.is_processing` is temporarily set to `False`, allowing the input callback to capture the answer.
3. The function polls the queue every 0.5 seconds.
4. The first non-empty transcription is returned.
5. The context manager restores `state.is_processing = True` when it exits.

There is currently no total timeout or voice cancellation phrase for a follow-up. The assistant continues waiting until it hears valid speech.

## Failure behavior

- If the Piper voice assets are absent, ONE logs the missing path and returns without speech.
- If Piper or FFplay returns a nonzero exit status, ONE logs stderr and continues its command flow.
- An `OSError` while starting Piper or FFplay is logged; the `finally` cleanup still runs.
- If Whisper cannot load, the UI displays `Speech recognition failed to load` and the orb refuses to enable listening.
