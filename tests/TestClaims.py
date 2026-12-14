"""Checks the Mail, Tasks, Free Daily Pack and Club parts: claim only what is there, clear the reward popup, and never buy what is not free.

The lit, reward and full frames were captured live on both clients, and the shop frames on Steam only. They live in git-ignored
`captures/`, so those tests skip elsewhere.
"""

import unittest
from unittest import mock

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
from src.tasks.shop import FreePackPart

RESET = "core_loop/reset/"
# A mailbox holding AP while AP is already over its cap, so Claim All brings up "Insufficient inventory space".
FULL_FRAMES = "core_loop/full/"
# A Tasks page whose first Claim All and 8-daily Claim finish "Complete at least 5 Daily Task(s)", so Claim All stays lit, on the Steam client.
TASKS_DAILY8 = "core_loop/tasks_daily8/"
# A Free Daily Pack bought from the lobby, on the Steam client.
SHOP = "core_loop/shop/"
# A Free Daily Pack bought from its Daily tab with AP at 999, on the Android client, so a Notice after the reward says its AP went to the mailbox.
ANDROID_SHOP = "core_loop/shop/android/"
# A Club reward claimed on Steam, in order: Home with the Social dot, the Social menu, the reward popup and the Club page.
CLUB_FRAMES = [f"club/pc/{name}" for name in ["w01", "w02", "w03", "w04"]]


class TestClaims(BATestCase):
    task_class = BaseBATask

    def test_lit_claim_all_is_claimed_and_reward_cleared(self):
        mail = [RESET + stem for stem in ["03_mailbox_full", "05_reward_mail", "06_mailbox_claimed"]]
        reward = POPUP_ACTIONS[REWARD]
        for part, frames, taps in [
            (MailPart(), mail, [MAIL_CLAIM_ALL, reward]),
            (TasksPart(), [RESET + frame for frame in ["08_tasks_claimable", "10_reward_tasks", "11_tasks_claimed"]], [TASKS_CLAIM_ALL, reward]),
        ]:
            with self.subTest(part=part.name, frame=frames[0]):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames)
                self.assertEqual(part.run(self.task), Result.DONE)
                self.assertEqual(sent, taps)

    def test_a_slow_reward_is_waited_on_without_a_second_press(self):
        # A second press while the claim was in flight closed the reward popup before it was read.
        sent = self.record_inputs()
        self.show_timed((RESET + "03_mailbox_full", 3.0), (RESET + "05_reward_mail", 2.0), (RESET + "06_mailbox_claimed", 1.0))
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "nothing_badged", return_value=False):
            self.assertEqual(MailPart().run(self.task), Result.DONE)
        self.assertEqual(sent.count(MAIL_CLAIM_ALL), 1)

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
        sent = self.record_inputs()
        self.show(*[FULL_FRAMES + frame for frame in ["00_mailbox_ap_mail", "01_inventory_full", "02_after_confirm"]])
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

    def test_a_card_that_does_not_read_right_is_never_bought(self):
        # The card's purchases left, its price, then the purchase dialog's cost. A dialog that is not free is cancelled before stopping.
        daily = load_frame(SHOP + "04_general_daily_free_pack")
        for box, frames, taps in [
            (LEFT_BOX, [blank(SHOP + "04_general_daily_free_pack", LEFT_BOX)], []),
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
        home, social, reward, page = CLUB_FRAMES
        with mock.patch.object(club, "POPUP_GRACE", 0):
            sent = self.record_inputs()
            self.show_per_input(sent, home, social, reward, page)
            self.assertEqual(ClubPart().run(self.task), Result.DONE)
        self.assert_clicks(sent, [ENTRY[SOCIAL], club.CLUB_CARD, club.CONFIRM])

    def test_a_late_club_popup_is_still_confirmed(self):
        # The popup shows 2 s after the Club page. A hold shorter than that would call the Club page claimed and leave the popup over Home.
        _, _, reward, page = CLUB_FRAMES
        sent = self.record_inputs()
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "nothing_badged", return_value=False):
            self.show_timed((page, 2.0), (reward, 4.0), (page, 1.0))
            self.assertEqual(ClubPart().run(self.task), Result.DONE)
        self.assert_clicks(sent, [club.CLUB_CARD, club.CONFIRM])


if __name__ == "__main__":
    unittest.main()
