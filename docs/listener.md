# Audio Listener and Command Pipeline

`src/audio/listener.py` owns real-time microphone capture and command processing. `src/main.py` starts it in a daemon thread so capture and transcription do not block the Slint desktop interface.

## Components

| Component | Responsibility |
| --- | --- |
| `sounddevice.InputStream` | Reads mono microphone frames. |
| `webrtcvad.Vad` | Identifies speech frames and detects the end of an utterance. |
| `state.q` | Thread-safe queue transferring complete utterances from capture to processing. |
| `threading.Event` | Enables or disables listening from the voice-orb UI. |
| `state.is_processing` | Prevents capture of overlapping commands while a command is executing. |
| `transcribe_audio()` | Converts a queued audio array to normalized English text. |
| Classifier, scanner, parser, AST checker | Determines intent, validates the command, and invokes its action. |

## UI-to-listener control

`main.py` creates an unset `threading.Event` named `event_status` and starts:

```python
threading.Thread(
    target=start_listerning,
    args=(event_status,),
    name="audio-listener",
    daemon=True,
).start()
```

The important arguments are:

- `target=start_listerning`: starts the listener's blocking stream loop in a worker thread.
- `args=(event_status,)`: shares the same event that the UI callback toggles.
- `daemon=True`: lets Python exit when the Slint window closes rather than waiting on the listener.

Clicking the orb invokes the Slint `start-program` callback. Python binds that callback to `switch()` in `main.py`:

1. It refuses to start listening while Whisper is still loading.
2. If the event is set, it clears the event and discards queued stale audio.
3. If the event is clear, it sets the event.
4. It copies the final event state to `app.assistant_listening`, updating the orb.

The listener blocks on `event_status.wait()` while disabled, so it does not busy-loop when the user has not enabled listening.

## Capture configuration

The stream uses values from `src/utils/config.py`:

```python
sd.InputStream(
    samplerate=SAMPLERATE,
    channels=1,
    dtype="float32",
    callback=callback,
    blocksize=FRAME_SIZE,
)
```

- `samplerate` must be accepted by WebRTC VAD and the selected microphone.
- `channels=1` makes capture mono; the callback selects `indata[:, 0]`.
- `dtype="float32"` is convenient for NumPy and is converted before VAD.
- `blocksize` defines the VAD frame duration.

Inside `callback`, audio samples are clipped to `[-1.0, 1.0]`, scaled to 16-bit signed integers, and serialized to bytes. WebRTC VAD requires this PCM representation.

## Utterance segmentation

The callback keeps three pieces of local state: `buffer`, `is_recording`, and `offtime`.

1. If listening is disabled or `state.is_processing` is true, any partial buffer is cleared.
2. A speech frame starts recording, resets `offtime`, and is appended to `buffer`.
3. While recording, non-speech frames are still appended to preserve natural pauses and increment `offtime`.
4. Once silence exceeds `END_SILENCE_FRAMES`, the utterance ends.
5. If at least `MIN_AUDIO_FRAMES` were collected, NumPy concatenates the frames and puts the result on `state.q`.
6. Buffer and counters are reset for the next utterance.

This producer/consumer boundary is important: the real-time audio callback only collects frames; expensive Whisper, classifier, database, and system operations happen outside it.

## Command processing and visible status

After `event_status.wait()` returns, the processing loop reads one queued utterance. It sets `state.is_processing = True` before transcription, which prevents the callback from accepting another overlapping command.

The visible status sequence is:

| Moment | Status |
| --- | --- |
| UI is loading Whisper | `Loading speech recognition...` |
| Whisper becomes available | `ONE is ready` |
| A queued utterance begins processing | `Thinking…` |
| No valid audio text | `No speech detected.` |
| Parser cannot create a command | `I could not understand that command.` |
| Action has no specialized status | `Command completed.` |
| Task/history/Gemini actions | Their specialized completion status, such as `Task created!` or `Gemini response ready` |

For a normal command, the processing stages are:

```mermaid
flowchart LR
    A[Microphone frame] --> B[WebRTC VAD]
    B --> C[Queue complete utterance]
    C --> D[Faster-Whisper]
    D --> E[Intent classifier]
    E --> F[Scanner]
    F --> G[Parser]
    G --> H[AST checker]
    H --> I[Action]
    I --> J[Status and optional sidebar result]
```

`state.is_sleeping` changes command behavior without turning off microphone capture. The exact transcriptions `sleep` and `wake` set this state and produce their corresponding status and spoken feedback.

## Cleanup and recovery

The processing loop uses `try`/`except`/`finally` around transcription through action execution:

- Unexpected errors are logged with a traceback and produce a short spoken failure response.
- In `finally`, pending queued audio is discarded to avoid executing stale commands after a long operation.
- `state.is_processing` is reset to `False` even after a failure, allowing capture to resume.

The sidebar is not updated directly by this thread. Action handlers call the lock-protected `state.show_panel(...)`; the Slint timer renders that state safely. See [UI and Slint integration](interface.md) for the full sidebar flow.
