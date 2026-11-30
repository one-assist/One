# This is where the connection between `start_listening()` and the interface is made.

import logging
import os
import queue
import threading
from datetime import timedelta

import slint

from src.audio.listener import start_listerning
from src.audio.speech import model_is_ready, model_load_finished, preload_model
from src.exceptions.base_err import setup_logging
from src.utils.state import state
from src.utils.timing import measure

logger = logging.getLogger(__name__)


PANEL_CATEGORY_ORDER = ("Tasks", "Gemini", "Command history", "Other")


def build_panel_results(
    results: list[tuple[str, str, str]],
) -> list[dict[str, object]]:
    """Create an ordered UI model with one heading for each result category."""
    categories = list(PANEL_CATEGORY_ORDER)
    categories.extend(category for category, _, _ in results if category not in categories)

    model: list[dict[str, object]] = []
    for category in categories:
        category_results = [result for result in results if result[0] == category]
        if not category_results:
            continue

        model.append(
            {
                "category": category,
                "title": "",
                "content": "",
                "is_category_heading": True,
            }
        )
        model.extend(
            {
                "category": category,
                "title": title,
                "content": content,
                "is_category_heading": False,
            }
            for _, title, content in category_results
        )

    return model


def main():
    setup_logging()

    with measure("Slint setup"):
        path = os.path.dirname(os.path.abspath(__file__))
        slint_path = os.path.join(path, "..", "frontend", "app-window.slint")
        ui = slint.load_file(slint_path)
        app = ui.MainWindow()

    event_status = threading.Event()
    app.assistant_listening = False
    app.assistant_ready = False
    app.assistant_speaking = False
    status_message, panel_open, panel_title, panel_results, panel_revision = state.ui_snapshot()
    app.assistant_status = status_message
    app.panel_open = panel_open
    app.panel_title = panel_title
    panel_results_model = slint.ListModel(build_panel_results(panel_results))
    app.panel_results = panel_results_model
    rendered_panel_revision = panel_revision

    def switch():
        """Keep the listener Event and the Slint indicator in the same state."""
        if not model_is_ready():
            logger.info("Listener remains disabled while the speech model is loading")
            return

        if event_status.is_set():
            event_status.clear()
            while True:
                try:
                    state.q.get_nowait()
                except queue.Empty:
                    break
            logger.debug("Discarded pending audio after disabling listener")
        else:
            event_status.set()

        is_listening = event_status.is_set()
        app.assistant_listening = is_listening
        logger.info("Listener enabled: %s", is_listening)

    def update_model_status():
        if not model_load_finished():
            return

        readiness_timer.stop()
        if model_is_ready():
            app.assistant_ready = True
            state.set_status("ONE is ready")
            logger.info("ONE is ready to receive commands")
        else:
            state.set_status("Speech recognition failed to load")
            logger.error("ONE cannot receive commands because Whisper did not load")

    def update_speaking_state():
        nonlocal panel_results_model, rendered_panel_revision

        app.assistant_speaking = state.is_speaking
        status_message, panel_open, panel_title, panel_results, panel_revision = state.ui_snapshot()
        app.assistant_status = status_message
        app.panel_open = panel_open
        app.panel_title = panel_title

        if panel_revision != rendered_panel_revision:
            panel_results_model = slint.ListModel(build_panel_results(panel_results))
            app.panel_results = panel_results_model
            rendered_panel_revision = panel_revision

    def toggle_panel():
        state.toggle_panel()

    app.start_program = switch
    app.toggle_panel = toggle_panel

    model_loader = threading.Thread(
        target=preload_model,
        name="whisper-preload",
        daemon=True,
    )
    model_loader.start()

    listener = threading.Thread(
        target=start_listerning,
        args=(event_status,),
        name="audio-listener",
        daemon=True,
    )
    listener.start()

    readiness_timer = slint.Timer()
    readiness_timer.start(
        slint.TimerMode.Repeated,
        timedelta(milliseconds=100),
        update_model_status,
    )

    speaking_timer = slint.Timer()
    speaking_timer.start(
        slint.TimerMode.Repeated,
        timedelta(milliseconds=50),
        update_speaking_state,
    )
    app.run()


if __name__ == "__main__":
    main()
