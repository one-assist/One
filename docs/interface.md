# Interface and Slint Integration

This document describes the runtime contract between the Python application and the Slint interface. It is intentionally explicit about each integration point so UI changes can be made without breaking the audio threads or the session-results sidebar.

## Files and responsibilities

| File | Responsibility |
| --- | --- |
| `frontend/app-window.slint` | Declares the desktop window, exposed properties, callbacks, sidebar, cards, scrollbar, and controls. |
| `frontend/voice-orb.slint` | Renders the microphone orb and its listening/speaking animation. |
| `src/main.py` | Loads Slint, binds Python callbacks, starts worker threads, and periodically copies shared state to Slint properties. |
| `src/utils/state.py` | Owns the lock-protected, session-only status and sidebar data shared by worker threads and the UI thread. |
| `src/commands/actions.py` | Sends task, history, and Gemini results to the session sidebar. |
| `src/audio/speech.py` | Sets `state.is_speaking` while Piper synthesis/playback is active. |

## Window contract

`MainWindow` in `frontend/app-window.slint` exports the contract that Python uses. Slint converts kebab-case property and callback names to snake_case on the Python object.

| Slint declaration | Python access | Direction and purpose |
| --- | --- | --- |
| `in-out property <bool> assistant-listening` | `app.assistant_listening` | `main.py` updates it after the orb enables or disables capture; the orb renders its active state. |
| `in-out property <bool> assistant-ready` | `app.assistant_ready` | Becomes true only after Whisper has loaded successfully. |
| `in-out property <bool> assistant-speaking` | `app.assistant_speaking` | Mirrors Piper playback so the orb can use its speaking animation. |
| `in-out property <string> assistant-status` | `app.assistant_status` | Text shown below the orb, for loading, processing, and completion feedback. |
| `in-out property <bool> panel-open` | `app.panel_open` | Controls whether the right session sidebar is visible. |
| `in-out property <string> panel-title` | `app.panel_title` | Heading in the sidebar header. |
| `in-out property <[SessionCategory]> panel-results` | `app.panel_results` | Nested category model used by the sidebar. |
| `callback start-program()` | `app.start_program = ...` | Invoked when the voice orb is clicked. |
| `callback toggle-panel()` | `app.toggle_panel = ...` | Invoked by the sidebar menu/close control. |
| `callback clear-panel()` | `app.clear_panel = ...` | Invoked by the sidebar **Clear** button. |

The window is `maximized: true`. Its positions use the current parent width and height, rather than hard-coded display dimensions, so the orb, status, menu, and sidebar react to the available window size.

## Startup integration in `src/main.py`

The following sequence is the implementation-level flow:

```python
slint_path = os.path.join(path, "..", "frontend", "app-window.slint")
ui = slint.load_file(slint_path)
app = ui.MainWindow()
```

1. `slint_path` resolves the UI file relative to `src/main.py`, not to the shell's current directory.
2. `slint.load_file(...)` parses and compiles the Slint declarations for Python.
3. `ui.MainWindow()` creates the running window instance whose properties and callbacks appear in the table above.

Initial values are assigned before entering the event loop:

```python
app.assistant_listening = False
app.assistant_ready = False
app.assistant_speaking = False
app.assistant_status = status_message
app.panel_open = panel_open
app.panel_title = panel_title
app.panel_results = panel_results_model
```

This ensures the UI starts from the same shared-state snapshot as the worker threads. It avoids displaying stale defaults before the first timer tick.

### Why `slint.ListModel` is required

Slint list properties are not ordinary Python lists in this binding. `main.py` wraps the outer category list and each inner result list in `slint.ListModel`:

```python
slint.ListModel(
    {
        "title": category,
        "results": slint.ListModel(
            {"title": title, "content": content}
            for _, title, content in category_results
        ),
    }
    for category in categories
)
```

- The outer model represents `SessionCategory` values.
- Each inner model represents that category's `SessionResult` values.
- Dictionary keys match the fields declared by Slint structs.
- Using `ListModel` is required by the installed Python binding; assigning plain nested dictionaries/lists can raise conversion errors.

`build_panel_results()` starts from `reversed(results)`. It discovers categories in this newest-first sequence and builds every category's cards from the same sequence. Therefore, both category containers and cards inside them are ordered **newest to oldest**.

## Safe cross-thread UI updates

Audio processing, Piper playback, and database-backed action handlers run outside the Slint UI event loop. They must not directly mutate Slint widgets. Instead, they update `state` and `main.py` copies a consistent snapshot to the window.

```python
speaking_timer = slint.Timer()
speaking_timer.start(
    slint.TimerMode.Repeated,
    timedelta(milliseconds=50),
    update_speaking_state,
)
```

- `slint.Timer()` schedules work on Slint's UI thread.
- `Repeated` keeps synchronization active for the app lifetime.
- The 50 ms interval makes speaking animation and status updates responsive without worker threads touching the UI directly.
- `update_speaking_state()` reads `state.ui_snapshot()`, then assigns the status, panel visibility, and title to `app`.
- The result model is recreated only when `_panel_revision` changes. This prevents creating a new Slint model every 50 ms when no sidebar data changed.

Whisper readiness uses an independent 100 ms timer. When `model_load_finished()` is true, it stops that timer and either enables the ready state or displays the model-load failure message.

## Session sidebar data flow

```mermaid
flowchart TD
    A[Action handler] -->|state.show_panel category title content| B[AppState]
    B -->|locked ui_snapshot| C[main.py UI timer]
    C -->|nested ListModel| D[Slint panel-results]
    D --> E[Category container]
    E --> F[Result cards]
    G[Clear button] -->|clear-panel callback| H[state.clear_panel]
    H --> B
```

### `AppState`

`AppState.show_panel(title, content, category)` appends `(category, title, content)` to an in-memory list, increments `_panel_revision`, and opens the panel. Its lock protects the list and the status message while background work and the UI timer run concurrently.

`AppState.clear_panel()` clears that list and increments the revision. It deliberately does **not** close the panel and it does not access SQLite. The next timer tick sees the revision change and replaces `app.panel_results` with an empty `ListModel`.

`toggle_panel()` only changes visibility. Closing and reopening the sidebar does not lose session results. Exiting the process does, because the state is intentionally never written to disk.

### Slint layout

The outer `ScrollView` has:

```slint
horizontal-scrollbar-policy: always-off;
vertical-scrollbar-policy: always-on;
mouse-drag-pan-enabled: true;
```

The horizontal bar is disabled because text wraps to the panel width. The vertical bar is always visible so users discover that long output can be scrolled. Drag-to-pan provides an additional pointer/touch-friendly scroll gesture.

The outer repeat creates one `Rectangle` per `SessionCategory`. That rectangle is the category container requested by the UI design. Its header displays `category.title`; its nested `VerticalLayout` repeats `category.results`, so task/history/Gemini cards are genuine children of their category container.

A result card uses:

```slint
height: max(108px, result-text.preferred-height + 68px);
```

`result-text.preferred-height` measures the wrapped text. The `max` keeps short cards visually consistent, while the added 68 pixels reserves space for the card title and padding. This prevents long results from being clipped.

## Adding a new sidebar result source

1. Choose a human-readable category, such as `"Search"`.
2. After producing a result, call:

   ```python
   state.show_panel("Search: query", result_text, category="Search")
   ```

3. Do not call Slint directly from the action or worker thread.
4. The next UI timer update automatically creates the new category container, orders it by recency, opens the panel, and renders the card.

No UI schema change is necessary unless the new card needs fields beyond a title and text content.
