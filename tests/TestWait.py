"""Checks `wait_any`: it returns on the first frame that shows the target, clears known popups on the way, and never touches
a screen it does not know.

Clicks and keys are recorded instead of sent, so each test also pins exactly what the task would have pressed.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from src.tasks.BaseBATask import BaseBATask

# A live capture of a game start.
START = "core_loop/start/"


class TestWait(BATestCase):
    task_class = BaseBATask

    def test_returns_target_on_first_frame(self):
        sent = self.record_inputs()
        self.show("tasks")
        self.assertEqual(self.task.wait_any({"tasks"}), "tasks")
        self.assertEqual(sent, [])

    def test_closes_menu_then_finds_lobby(self):
        sent = self.record_inputs()
        self.show("menu", "lobby")
        self.assertEqual(self.task.wait_any({"lobby"}), "lobby")
        self.assertEqual(sent, ["esc"])

    def test_quit_is_cancelled(self):
        sent = self.record_inputs()
        self.show("quit", "lobby")
        self.assertEqual(self.task.wait_any({"lobby"}), "lobby")
        self.assertEqual(sent, [(0.401, 0.700)])

    def test_popup_is_not_clicked_again_while_it_fades(self):
        sent = self.record_inputs()
        self.show("quit", "quit", "quit", "lobby")
        self.task.wait_any({"lobby"})
        self.assertEqual(sent, [(0.401, 0.700)])

    def test_unknown_screen_times_out_untouched(self):
        sent = self.record_inputs()
        self.show("attendance")
        with self.assertRaisesRegex(TimeoutError, "lobby"):
            self.task.wait_any({"lobby"}, timeout=0.5)
        self.assertEqual(sent, [])

    def test_loading_does_not_count_toward_the_timeout(self):
        self.show_timed((START + "03_loading", 1.5), ("lobby", 1))
        self.assertEqual(self.task.wait_any({"lobby"}, timeout=0.5), "lobby")

    def test_loading_past_the_cap_raises(self):
        self.show(START + "03_loading")
        with mock.patch("src.tasks.BaseBATask.LOADING_CAP", 1), self.assertRaisesRegex(TimeoutError, "lobby"):
            self.task.wait_any({"lobby"}, timeout=0.5)


if __name__ == "__main__":
    unittest.main()
