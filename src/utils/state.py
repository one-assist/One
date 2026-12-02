"""Shared mutable runtime state for audio capture, speech, and session UI."""

import queue
import threading


class AppState:
    def __init__(self) -> None:
        self.q: queue.Queue[object] = queue.Queue()
        self.is_processing: bool = False
        self.is_sleeping: bool = False
        self.is_speaking: bool = False
        self._ui_lock: threading.Lock = threading.Lock()
        self.status_message: str = "Loading speech recognition..."
        self.panel_open: bool = False
        self.panel_title: str = "Session results"
        self.panel_results: list[tuple[str, str, str]] = []
        self._panel_revision: int = 0

    def set_status(self, message: str) -> None:
        with self._ui_lock:
            self.status_message = message

    def get_status(self) -> str:
        with self._ui_lock:
            return self.status_message

    def show_panel(self, title: str, content: str, category: str = "Other") -> None:
        """Append one categorized result card and reveal the session panel."""
        with self._ui_lock:
            self.panel_results.append((category, title, content))
            self._panel_revision += 1
            self.panel_open = True

    def toggle_panel(self) -> None:
        """Show or hide the session panel without discarding its content."""
        with self._ui_lock:
            self.panel_open = not self.panel_open

    def clear_panel(self) -> None:
        """Discard transient session results while keeping the panel open."""
        with self._ui_lock:
            self.panel_results.clear()
            self._panel_revision += 1

    def ui_snapshot(self) -> tuple[str, bool, str, list[tuple[str, str, str]], int]:
        """Return consistent status and session results for the UI thread."""
        with self._ui_lock:
            return (
                self.status_message,
                self.panel_open,
                self.panel_title,
                list(self.panel_results),
                self._panel_revision,
            )


state = AppState()
