"""Checks the Mail and Tasks parts: claim only what is lit, clear the reward popup, and skip a page the lobby shows has nothing.

The lit, reward and full frames were captured live on both clients and live in git-ignored `captures/`, so those tests skip elsewhere.
"""

import unittest

from tests.ba_case import ANDROID_FRAMES
from tests.ba_case import BATestCase
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.BaseBATask import BaseBATask
from src.tasks.claims import MAIL_CLAIM_ALL
from src.tasks.claims import TASKS_CLAIM_ALL
from src.tasks.claims import MailPart
from src.tasks.claims import TasksPart
from src.tasks.pages import BADGES
from src.tasks.pages import FULL
from src.tasks.pages import REWARD
from src.tasks.parts import Result

RESET = "core_loop/reset/"
# A mailbox holding AP while AP is already over its cap, so Claim All brings up "Insufficient inventory space".
FULL_FRAMES = "core_loop/full/"
# The same Mail frames from the Android client, under the same names. No Tasks claim was up when they were captured.
ANDROID_RESET = "mail_tasks/android/reset/"
ANDROID_FULL = "mail_tasks/android/full/"


class TestClaims(BATestCase):
    task_class = BaseBATask

    def test_button_lit(self):
        for frame, point, lit in [
            ("mailbox_empty", MAIL_CLAIM_ALL, False),
            ("tasks", TASKS_CLAIM_ALL, False),
            (RESET + "03_mailbox_full", MAIL_CLAIM_ALL, True),
            (RESET + "08_tasks_claimable", TASKS_CLAIM_ALL, True),
        ]:
            with self.subTest(frame=frame):
                self.show(frame)
                self.assertEqual(self.task.button_lit(*point), lit)

    def test_badge_shown(self):
        for frame, page, shown in [
            ("lobby", "mailbox", False),
            ("lobby", "tasks", False),
            (RESET + "02_lobby_badges", "mailbox", True),
            (RESET + "02_lobby_badges", "tasks", True),
            (RESET + "07_lobby_now_loading", "mailbox", False),
            (f"{ANDROID_FRAMES}/lobby", "mailbox", True),
            (f"{ANDROID_FRAMES}/lobby", "tasks", False),
        ]:
            with self.subTest(frame=frame, page=page):
                self.show(frame)
                self.assertEqual(self.task.badge_shown(*BADGES[page]), shown)

    def test_nothing_lit_is_skipped_without_clicks(self):
        # The lobby with no badge skips before opening the page.
        for part, frame in [
            (MailPart(), "mailbox_empty"),
            (TasksPart(), "tasks"),
            (MailPart(), "lobby"),
            (TasksPart(), f"{ANDROID_FRAMES}/tasks"),
            (TasksPart(), f"{ANDROID_FRAMES}/lobby"),
        ]:
            with self.subTest(part=part.name, frame=frame):
                sent = self.record_inputs()
                self.show(frame)
                self.assertEqual(part.run(self.task), Result.SKIPPED)
                self.assertEqual(sent, [])

    def test_lit_claim_all_is_claimed_and_reward_cleared(self):
        mail = ["03_mailbox_full", "05_reward_mail", "06_mailbox_claimed"]
        for part, folder, frames, claim in [
            (MailPart(), RESET, mail, MAIL_CLAIM_ALL),
            (TasksPart(), RESET, ["08_tasks_claimable", "10_reward_tasks", "11_tasks_claimed"], TASKS_CLAIM_ALL),
            (MailPart(), ANDROID_RESET, mail, MAIL_CLAIM_ALL),
        ]:
            with self.subTest(part=part.name, folder=folder):
                sent = self.record_inputs()
                self.show(*[folder + frame for frame in frames])
                self.assertEqual(part.run(self.task), Result.DONE)
                self.assertEqual(sent, [claim, POPUP_ACTIONS[REWARD]])

    def test_full_inventory_is_confirmed_once_and_skipped(self):
        for folder in [FULL_FRAMES, ANDROID_FULL]:
            with self.subTest(folder=folder):
                sent = self.record_inputs()
                self.show(*[folder + frame for frame in ["00_mailbox_ap_mail", "01_inventory_full", "02_after_confirm"]])
                self.assertEqual(MailPart().run(self.task), Result.SKIPPED)
                self.assertEqual(sent, [MAIL_CLAIM_ALL, POPUP_ACTIONS[FULL]])


if __name__ == "__main__":
    unittest.main()
