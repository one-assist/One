"""Tests for transient session-panel state."""

import unittest

from src.utils.state import AppState


class TestAppState(unittest.TestCase):
    def test_panel_content_survives_closing(self) -> None:
        app_state = AppState()

        app_state.show_panel("Tasks", "#1  Write documentation", category="Tasks")
        app_state.show_panel(
            "History",
            "#2  VIEW_TASKS",
            category="Command history",
        )

        status, is_open, title, results, revision = app_state.ui_snapshot()
        self.assertEqual(status, "Loading speech recognition...")
        self.assertTrue(is_open)
        self.assertEqual(title, "Session results")
        self.assertEqual(revision, 2)
        self.assertEqual(
            results,
            [
                ("Tasks", "Tasks", "#1  Write documentation"),
                ("Command history", "History", "#2  VIEW_TASKS"),
            ],
        )

        app_state.toggle_panel()
        _, is_open, _, results_after_close, revision_after_close = app_state.ui_snapshot()
        self.assertFalse(is_open)
        self.assertEqual(results_after_close, results)
        self.assertEqual(revision_after_close, revision)

    def test_clear_panel_discards_only_session_results(self) -> None:
        app_state = AppState()
        app_state.show_panel("Task #1", "Write documentation", category="Tasks")
        _, _, _, _, revision_before_clear = app_state.ui_snapshot()

        app_state.clear_panel()
        _, is_open, _, results, revision_after_clear = app_state.ui_snapshot()

        self.assertTrue(is_open)
        self.assertEqual(results, [])
        self.assertEqual(revision_after_clear, revision_before_clear + 1)


if __name__ == "__main__":
    unittest.main()
