"""Checks `wait_any`: it returns on the first frame that shows the target, clears known popups on the way, and never touches
a screen it does not know. Start Game is one such wait, from the title screen to a lobby that stays clear.

Clicks and keys are recorded instead of sent, so each test also pins exactly what the task would have pressed.
"""

import time
import unittest
from unittest import mock

from tests.ba_case import ANDROID_FRAMES
from tests.ba_case import ANDROID_NOTICE_X
from tests.ba_case import BATestCase
from tests.ba_case import NOTICE_X
from src.tasks.BaseBATask import BaseBATask
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.pages import REWARD
from src.tasks.pages import TITLE
from src.tasks.parts import Result
from src.tasks.start_game import IDLE_TAP
from src.tasks.start_game import StartGamePart

# Live captures of a game start on each client, and of the popups the lobby throws after a daily reset.
START = "core_loop/start/"
ANDROID_START = "core_loop/start/android/"
RESET = "core_loop/reset/"
# The lobby after the game sat idle, with nothing on it to read, and as one tap brought it back.
IDLE = "start_game/android/"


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

    def test_a_reward_that_misreads_for_a_moment_is_not_clicked_away(self):
        # The mailbox title reads through the popup, so a misread frame looked like a dropped click and the retry closed the reward.
        sent = self.record_inputs()
        self.show_timed(("run1208/mail_empty", 0.1), (RESET + "01_reward_monthly", 0.3), ("run1208/mail_empty", 0.6), (RESET + "01_reward_monthly", 30))
        with mock.patch("src.tasks.BaseBATask.RETRY_AFTER", 0.6):
            self.assertEqual(self.task.click_through((0.887, 0.926), "mailbox", {REWARD}, hold=0.6), REWARD)
        self.assertEqual(sent, [(0.887, 0.926)])

    def test_loading_does_not_count_toward_the_timeout(self):
        self.show_timed((START + "03_loading", 1.5), ("lobby", 1))
        self.assertEqual(self.task.wait_any({"lobby"}, timeout=0.5), "lobby")

    def test_loading_past_the_cap_raises(self):
        self.show(START + "03_loading")
        with mock.patch("src.tasks.BaseBATask.LOADING_CAP", 1), self.assertRaisesRegex(TimeoutError, "lobby"):
            self.task.wait_any({"lobby"}, timeout=0.5)

    def test_start_game_reaches_a_settled_lobby(self):
        sent = self.record_inputs()
        # The monthly-pass reward and the Android Notice land a moment after the lobby first shows, so the lobby has to hold before it counts.
        # A run that starts on the lobby only gives it the usual settle.
        for frames, clicks in [
            ([START + "05_title_blink", START + "04_title", START + "06_loading_after_tap", START + "07_loading_faded", START + "08_black_loading",
              RESET + "00_notice", START + "09_lobby", RESET + "01_reward_monthly", RESET + "02_lobby_badges"],
             [POPUP_ACTIONS[TITLE], NOTICE_X, POPUP_ACTIONS[REWARD]]),
            ([ANDROID_START + "04_title", ANDROID_START + "06_loading", ANDROID_START + "07_loading_2", ANDROID_START + "08_loading_fade",
              ANDROID_START + "09_lobby_before_notice", ANDROID_START + "10_login_notice", f"{ANDROID_FRAMES}/lobby"],
             [POPUP_ACTIONS[TITLE], ANDROID_NOTICE_X]),
            ([ANDROID_START + "09_lobby_before_notice", ANDROID_START + "10_login_notice", f"{ANDROID_FRAMES}/lobby"], [ANDROID_NOTICE_X]),
        ]:
            with self.subTest(frames=frames[0]):
                sent.clear()
                self.task.lobby_seen = False
                self.show(*frames)
                with mock.patch("src.tasks.start_game.LOBBY_HOLD", 0.5), mock.patch("src.tasks.BaseBATask.SETTLE", 0.5):
                    self.assertEqual(StartGamePart().run(self.task), Result.DONE)
                self.assert_clicks(sent, clicks)

    def test_start_game_does_not_sit_out_the_login_hold_on_a_lobby_already_there(self):
        # Up already, or hidden by sitting idle: one tap brings it back, and neither waits `LOBBY_HOLD`.
        for case, frames, clicks in [("up", [IDLE + "lobby"], []), ("idle", [IDLE + "lobby_bare", IDLE + "lobby"], [IDLE_TAP])]:
            with self.subTest(case):
                sent = self.record_inputs()
                self.task.lobby_seen = False
                self.show_per_input(sent, *frames)
                started = time.time()
                with mock.patch("src.tasks.start_game.LOBBY_HOLD", 10):
                    self.assertEqual(StartGamePart().run(self.task), Result.DONE)
                self.assertLess(time.time() - started, 8)
                self.assert_clicks(sent, clicks)

    def test_start_game_skips_a_game_already_up(self):
        sent = self.record_inputs()
        self.show("mailbox_empty")
        self.assertEqual(StartGamePart().run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
