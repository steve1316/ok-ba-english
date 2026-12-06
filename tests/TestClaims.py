"""Checks the Mail, Tasks, Free Daily Pack and Club parts: claim only what is there, clear the reward popup, and never buy what is not free.

The lit, reward and full frames were captured live on both clients, and the shop frames on Steam only. They live in git-ignored
`captures/`, so those tests skip elsewhere.
"""

import unittest
from unittest import mock

from tests.ba_case import ANDROID_FRAMES
from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import load_frame
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.BaseBATask import BaseBATask
from src.tasks import club
from src.tasks.claims import MAIL_CLAIM_ALL
from src.tasks.claims import TASKS_CLAIM_ALL
from src.tasks.claims import TASKS_COMPLETE
from src.tasks.claims import MailPart
from src.tasks.claims import TasksPart
from src.tasks.club import ClubPart
from src.tasks.pages import BADGES
from src.tasks.pages import CASH_SHOP
from src.tasks.pages import ENTRY
from src.tasks.pages import FULL
from src.tasks.pages import OVERFLOW
from src.tasks.pages import REWARD
from src.tasks.pages import SOCIAL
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
# A Tasks page whose first Claim All and 8-daily Claim finish "Complete at least 5 Daily Task(s)", so Claim All stays lit, on the Steam client.
TASKS_DAILY8 = "core_loop/tasks_daily8/"
# A Free Daily Pack bought from the lobby, on the Steam client.
SHOP = "core_loop/shop/"
# A Free Daily Pack bought from its Daily tab with AP at 999, on the Android client, so a Notice after the reward says its AP went to the mailbox.
ANDROID_SHOP = "core_loop/shop/android/"
# A Club reward claimed on each client, in order: Home with the Social dot, the Social menu, the reward popup, the Club page, and Home
# with no dot.
CLUB_FRAMES = [[f"club/pc/{name}" for name in ["w01", "w02", "w03", "w04", "w05"]],
               [f"club/android/{name}" for name in ["a01_home", "a02_social", "a03_reward", "a04_club", "a05_home_claimed"]]]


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
        stems = ["03_mailbox_full", "05_reward_mail", "06_mailbox_claimed"]
        mail = [RESET + stem for stem in stems]
        android_mail = [ANDROID_RESET + stem for stem in stems]
        reward = POPUP_ACTIONS[REWARD]
        # The Android mailbox keeps one AP mail over the cap, so Claim All stays lit and its second press is refused.
        for part, frames, taps in [
            (MailPart(), mail, [MAIL_CLAIM_ALL, reward]),
            (TasksPart(), [RESET + frame for frame in ["08_tasks_claimable", "10_reward_tasks", "11_tasks_claimed"]], [TASKS_CLAIM_ALL, reward]),
            (MailPart(), [*android_mail, ANDROID_FULL + "01_inventory_full", ANDROID_FULL + "02_after_confirm"],
             [MAIL_CLAIM_ALL, reward, MAIL_CLAIM_ALL, POPUP_ACTIONS[FULL]]),
        ]:
            with self.subTest(part=part.name, frame=frames[0]):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames)
                self.assertEqual(part.run(self.task), Result.DONE)
                self.assertEqual(sent, taps)

    def test_claim_all_is_pressed_again_while_a_claim_unlocks_another(self):
        # The 8-daily popup's late frame is left out, since its 1-2 s gap would play as a dropped click here.
        sent = self.record_inputs()
        frames = ["00_tasks_both_lit", "02_reward_claim_all", "03_after_claim_all_still_lit", "05_reward_daily8", "06_after_daily8_claim_all_still_lit",
                  "07_reward_claim_all_second", "08_tasks_all_claimed"]
        self.show_per_input(sent, *[TASKS_DAILY8 + frame for frame in frames])
        self.assertEqual(TasksPart().run(self.task), Result.DONE)
        reward = POPUP_ACTIONS[REWARD]
        self.assertEqual(sent, [TASKS_CLAIM_ALL, reward, TASKS_COMPLETE, reward, TASKS_CLAIM_ALL, reward])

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

    def test_free_pack_past_the_ap_limit_clears_the_mailbox_notice(self):
        # A live run left this Notice up, and the part timed out waiting for the Daily tab under it.
        sent = self.record_inputs()
        frames = ["04_daily_free_pack", "05_purchase_free_confirm", "06_reward", "07_notice_overflow", "08_daily_claimed"]
        self.show(*[ANDROID_SHOP + frame for frame in frames])
        self.assertEqual(FreePackPart().run(self.task), Result.DONE)
        self.assertEqual(sent, [FREE_PACK, CONFIRM, POPUP_ACTIONS[REWARD], POPUP_ACTIONS[OVERFLOW]])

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

    def test_club_attendance_reward_is_confirmed(self):
        # The grace is pinned by the late-popup test, so the other Club tests skip its real-time hold.
        for home, social, reward, page, _ in CLUB_FRAMES:
            with self.subTest(frame=home), mock.patch.object(club, "POPUP_GRACE", 0):
                sent = self.record_inputs()
                self.show_per_input(sent, home, social, reward, page)
                self.assertEqual(ClubPart().run(self.task), Result.DONE)
                self.assert_clicks(sent, [ENTRY[SOCIAL], club.CLUB_CARD, club.CONFIRM])

    def test_club_with_nothing_to_claim_is_skipped(self):
        # No Social dot skips before opening anything. A dot that is not the Club's opens Club once and finds no popup.
        for home, social, _, page, claimed in CLUB_FRAMES:
            for frames, taps in [([claimed], []), ([home, social, page], [ENTRY[SOCIAL], club.CLUB_CARD])]:
                with self.subTest(frames=frames), mock.patch.object(club, "POPUP_GRACE", 0):
                    sent = self.record_inputs()
                    self.show_per_input(sent, *frames)
                    self.assertEqual(ClubPart().run(self.task), Result.SKIPPED)
                    self.assert_clicks(sent, taps)

    def test_a_late_club_popup_is_still_confirmed(self):
        # The popup shows 2 s after the Club page. A hold shorter than that would call the Club page claimed and leave the popup over Home.
        for _, _, reward, page, _ in CLUB_FRAMES:
            with self.subTest(frame=page):
                sent = self.record_inputs()
                with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "nothing_badged", return_value=False):
                    self.show_timed((page, 2.0), (reward, 4.0), (page, 1.0))
                    self.assertEqual(ClubPart().run(self.task), Result.DONE)
                self.assert_clicks(sent, [club.CLUB_CARD, club.CONFIRM])


if __name__ == "__main__":
    unittest.main()
