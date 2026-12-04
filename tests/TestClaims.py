"""Checks the Mail, Tasks and Free Daily Pack parts: claim only what is there, clear the reward popup, and never buy what is not free.

The lit, reward and full frames were captured live on both clients, and the shop frames on Steam only. They live in git-ignored
`captures/`, so those tests skip elsewhere.
"""

import unittest

import numpy as np

from tests.ba_case import ANDROID_FRAMES
from tests.ba_case import BATestCase
from tests.ba_case import load_frame
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.BaseBATask import BaseBATask
from src.tasks.claims import MAIL_CLAIM_ALL
from src.tasks.claims import TASKS_CLAIM_ALL
from src.tasks.claims import MailPart
from src.tasks.claims import TasksPart
from src.tasks.pages import BADGES
from src.tasks.pages import CASH_SHOP
from src.tasks.pages import ENTRY
from src.tasks.pages import FULL
from src.tasks.pages import REWARD
from src.tasks.parts import Result
from src.tasks.shop import CANCEL
from src.tasks.shop import CONFIRM
from src.tasks.shop import COST_BOX
from src.tasks.shop import DAILY_TAB
from src.tasks.shop import FREE_PACK
from src.tasks.shop import GENERAL
from src.tasks.shop import LEFT_BOX
from src.tasks.shop import PRICE_BOX
from src.tasks.shop import FreePackPart

RESET = "core_loop/reset/"
# A mailbox holding AP while AP is already over its cap, so Claim All brings up "Insufficient inventory space".
FULL_FRAMES = "core_loop/full/"
# The same Mail frames from the Android client, under the same names. No Tasks claim was up when they were captured.
ANDROID_RESET = "mail_tasks/android/reset/"
ANDROID_FULL = "mail_tasks/android/full/"
# A Free Daily Pack bought from the lobby, on the Steam client.
SHOP = "core_loop/shop/"


def blank(name: str, box: tuple[float, float, float, float]) -> np.ndarray:
    """Load a frame and paint one box a flat colour, so OCR reads nothing there.

    Args:
        name: A frame path under `captures/`, from `SHOP`.
        box: `(x, y, to_x, to_y)` in frame fractions, such as `PRICE_BOX`.

    Returns:
        The frame with the box painted over in its median colour.
    """
    frame = load_frame(name)
    height, width = frame.shape[:2]
    x, y, to_x, to_y = int(box[0] * width), int(box[1] * height), int(box[2] * width), int(box[3] * height)
    frame[y:to_y, x:to_x] = np.median(frame[y:to_y, x:to_x].reshape(-1, 3), axis=0)
    return frame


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

    def test_free_pack_is_bought_and_reward_cleared(self):
        sent = self.record_inputs()
        frames = ["02_lobby_pyroxene_badge", "03_cash_shop_recommendations", "04_general_daily_free_pack", "05_purchase_free_confirm",
                  "06_reward_free_pack_anim", "07_general_daily_claimed"]
        self.show(*[SHOP + frame for frame in frames])
        self.assertEqual(FreePackPart().run(self.task), Result.DONE)
        self.assertEqual(sent, [ENTRY[CASH_SHOP], GENERAL, DAILY_TAB, FREE_PACK, CONFIRM, POPUP_ACTIONS[REWARD]])

    def test_free_pack_already_bought_is_skipped_without_clicks(self):
        # The Daily tab with no purchase left, and the lobby with no Cash Shop badge, which skips before opening the shop.
        for frame in ["07_general_daily_claimed", "08_lobby_after_pack"]:
            with self.subTest(frame=frame):
                sent = self.record_inputs()
                self.show(SHOP + frame)
                self.assertEqual(FreePackPart().run(self.task), Result.SKIPPED)
                self.assertEqual(sent, [])

    def test_a_card_that_does_not_read_right_is_never_bought(self):
        # The card's purchases left, its price, then the purchase dialog's cost. A dialog that is not free is cancelled before stopping.
        daily = load_frame(SHOP + "04_general_daily_free_pack")
        for box, frames, taps in [
            (LEFT_BOX, [blank(SHOP + "04_general_daily_free_pack", LEFT_BOX)], []),
            (PRICE_BOX, [blank(SHOP + "04_general_daily_free_pack", PRICE_BOX)], []),
            (COST_BOX, [daily, blank(SHOP + "05_purchase_free_confirm", COST_BOX), daily], [FREE_PACK, CANCEL]),
        ]:
            with self.subTest(box=box):
                sent = self.record_inputs()
                self.show(*frames)
                with self.assertRaises(RuntimeError):
                    FreePackPart().run(self.task)
                self.assertEqual(sent, taps)


if __name__ == "__main__":
    unittest.main()
