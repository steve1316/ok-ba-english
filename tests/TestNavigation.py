"""Checks `go` and `go_lobby`: one click per hop, nothing when already there, and a re-click only when the click was dropped.

The fade test plays frames on a clock, since telling a dropped click from a slow fade is a question of how long the old page holds.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from src.tasks.BaseBATask import SETTLE
from src.tasks.BaseBATask import BaseBATask
from src.tasks.pages import ENTRY
from src.tasks.pages import HOME

# Stands in for `RETRY_AFTER` so the retry tests take a fraction of a second.
SHORT_RETRY = 0.2
# Seconds before a re-click in the fade test, between how long its lobby and its fade hold.
FADE_RETRY = 1.0
# Seconds the settle test's game ignores input on a new page. Under `SETTLE`, as the real lobby's ~0.7s is.
GAME_SETTLE = 0.5


class TestNavigation(BATestCase):
    task_class = BaseBATask

    def test_go_from_lobby_clicks_once(self):
        sent = self.record_inputs()
        self.show("lobby", "tasks")
        self.task.go("tasks")
        self.assertEqual(sent, [ENTRY["tasks"]])

    def test_go_when_already_there_does_nothing(self):
        sent = self.record_inputs()
        self.show("tasks")
        self.task.go("tasks")
        self.assertEqual(sent, [])

    def test_go_lobby_from_subpage_uses_home(self):
        sent = self.record_inputs()
        self.show("mailbox_empty", "lobby")
        self.task.go_lobby()
        self.assertEqual(sent, [HOME])

    def test_go_lobby_closes_a_leftover_notice(self):
        sent = self.record_inputs()
        self.show("notice", "lobby")
        self.task.go_lobby()
        self.assertEqual(sent, [(0.876, 0.157)])

    def test_go_lobby_restores_an_idle_lobby(self):
        sent = self.record_inputs()
        # Esc here would open Quit?, so the restore button has to be clicked.
        self.show("lobby_idle", "lobby")
        self.task.go_lobby()
        self.assertEqual(sent, [(0.959, 0.047)])

    def test_dropped_click_is_retried_after_hold(self):
        sent = self.record_inputs()
        # The first click is dropped, so the lobby holds until the second. Played per input, since each probed frame takes ~0.1s.
        self.show_per_input(sent, "lobby", "lobby", "tasks")
        with mock.patch("src.tasks.BaseBATask.RETRY_AFTER", SHORT_RETRY):
            self.task.go("tasks")
        self.assertEqual(sent, [ENTRY["tasks"], ENTRY["tasks"]])

    def test_no_retry_during_fade(self):
        sent = self.record_inputs()
        # The lobby holds well under the retry and the fade well over it, so slow probes cannot blur the two. Each probed frame takes ~0.1s.
        self.show_timed(("lobby", 0.15), ("attendance", 1.5), ("tasks", 1))
        with mock.patch("src.tasks.BaseBATask.RETRY_AFTER", FADE_RETRY):
            self.task.go("tasks")
        self.assertEqual(sent, [ENTRY["tasks"]])

    def test_new_page_settles_before_its_click(self):
        sent = self.record_inputs()
        self.show_settling(sent, GAME_SETTLE, "mailbox_empty", "lobby", "tasks")
        # The harness turns the hold off, so this test puts the real one back.
        with mock.patch("src.tasks.BaseBATask.SETTLE", SETTLE):
            self.task.go("tasks")
        self.assertEqual(sent, [HOME, ENTRY["tasks"]])


if __name__ == "__main__":
    unittest.main()
