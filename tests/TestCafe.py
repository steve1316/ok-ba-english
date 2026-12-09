"""Checks the Cafe parts: Earnings claims once or leaves a refused claim, Invite picks the lowest-ranked free student and confirms
only a plain invite, and Headpat pans to each corner, taps each student's mark once, and gives up on one that will not clear.

The Cafe frames were captured live and live in git-ignored `captures/`, so those tests skip elsewhere.
"""

import unittest
from unittest import mock

from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import load_frame
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.BaseBATask import BaseBATask
from src.tasks.cafe import ARROW_BOX
from src.tasks.cafe import CAFE_ENTRY
from src.tasks.cafe import CLAIM
from src.tasks.cafe import DRAGS
from src.tasks.cafe import DOWN
from src.tasks.cafe import EARNINGS
from src.tasks.cafe import MOVE
from src.tasks.cafe import PANEL_X
from src.tasks.cafe import PANS
from src.tasks.cafe import UP
from src.tasks.cafe import CafeEarningsPart
from src.tasks.cafe import CafeHeadpatPart
from src.tasks.cafe import CafeInvitePart
from src.tasks.cafe import arrow
from src.tasks.cafe import clear_of_ui
from src.tasks.cafe import find_marks
from src.tasks.cafe import free_rows
from src.tasks.cafe import invite_allowed
from src.tasks.cafe import sorted_by_rank
from src.tasks.pages import CAFE_2
from src.tasks.pages import FULL
from src.tasks.pages import GUIDE
from src.tasks.pages import MOMOTALK
from src.tasks.pages import OVERFLOW
from src.tasks.pages import RANK_UP
from src.tasks.pages import REWARD
from src.tasks.parts import Result

CAFE = "cafe/"
INVITE = "cafe/invite/"


class TestCafe(BATestCase):
    task_class = BaseBATask

    def test_a_lobby_with_no_dot_on_cafe_skips_every_cafe_part(self):
        sent = self.record_inputs()
        self.show("core_loop/start/09_lobby")
        for part in (CafeEarningsPart(), CafeInvitePart(), CafeHeadpatPart()):
            with self.subTest(part=part.name):
                self.assertEqual(part.run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [])
        # A red or a yellow dot is something to do.
        for frame in ("crafting/android/c00_lobby_badge", "core_loop/reset/02_lobby_badges"):
            with self.subTest(frame=frame):
                self.show(frame)
                self.assertFalse(CafeInvitePart().nothing_waiting(self.task))

    def test_both_cafes_on_cooldown_are_left_without_opening_the_list(self):
        # Each Cafe shows its visitor Guide on the way in, and its Invitation label reads a cooldown timer.
        sent = self.record_inputs()
        self.show("lobby", CAFE + "00_loading_tip", CAFE + "01_cafe1_visitor_guide", CAFE + "02_cafe1_main",
                  CAFE + "12_cafe2_visitor_guide", CAFE + "13_cafe2_zoomed_out")
        self.assertEqual(CafeInvitePart().run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [CAFE_ENTRY, POPUP_ACTIONS[GUIDE], MOVE, POPUP_ACTIONS[GUIDE]])

    def test_earnings_are_claimed_once_and_the_mailbox_notice_cleared(self):
        # AP was at its cap, so the claim's overflow notice says it went to the mailbox. Claim is grey afterwards.
        sent = self.record_inputs()
        self.show_per_input(sent, CAFE + "02_cafe1_main", CAFE + "03_earnings_panel", CAFE + "04_reward_earnings",
                            CAFE + "05_notice_overflow_to_mailbox", CAFE + "06_earnings_claimed", CAFE + "02_cafe1_main")
        self.assertEqual(CafeEarningsPart().run(self.task), Result.DONE)
        self.assertEqual(sent, [EARNINGS, CLAIM, POPUP_ACTIONS[REWARD], POPUP_ACTIONS[OVERFLOW], PANEL_X])

    def test_a_claim_that_did_not_take_still_closes_the_panel(self):
        # The Cafe title reads through the panel, so a panel left open would put the next Cafe part to work under it.
        sent = self.record_inputs()
        self.show_per_input(sent, CAFE + "02_cafe1_main", CAFE + "03_earnings_panel", CAFE + "04_reward_earnings",
                            CAFE + "03_earnings_panel", CAFE + "02_cafe1_main")
        with self.assertRaisesRegex(RuntimeError, "still lit"):
            CafeEarningsPart().run(self.task)
        self.assertEqual(sent, [EARNINGS, CLAIM, POPUP_ACTIONS[REWARD], PANEL_X])

    def test_earnings_refused_at_the_ap_limit_are_left_and_skipped(self):
        # With AP at 999 the game refuses the claim outright, and confirming the notice closes the panel too.
        sent = self.record_inputs()
        self.show_timed((CAFE + "02_cafe1_main", 1), (CAFE + "03_earnings_panel", 1), ("core_loop/full/01_inventory_full", 1),
                        (CAFE + "02_cafe1_main", 1))
        self.assertEqual(CafeEarningsPart().run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [EARNINGS, CLAIM, POPUP_ACTIONS[FULL]])

    def test_empty_earnings_are_left_without_opening_the_panel(self):
        sent = self.record_inputs()
        self.show(CAFE + "07_cafe1_headpat_marks")
        self.assertEqual(CafeEarningsPart().run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [])

    def test_headpat_marks_are_found_on_each_student_and_nowhere_else(self):
        for frame, expected in [
            (CAFE + "07_cafe1_headpat_marks", 5),
            (CAFE + "11_cafe2_main_marks", 4),
            # Two students close together, one mark missing a stroke behind the other.
            (CAFE + "c2/pat_00", 4),
            # One real mark, and the yellow star on the arcade machine.
            (CAFE + "invite_live/02_142427", 1),
            # Zoomed out, a student at the left edge below the side icons.
            (CAFE + "17_cafe2_zoomed_mark", 1),
            ("lobby", 0),
        ]:
            with self.subTest(frame=frame):
                self.assertEqual(len(find_marks(load_frame(frame))), expected)

    def test_each_student_is_patted_with_one_tap(self):
        # Each tap clears that student's mark on the next frame, so four marks take four taps and no more.
        sent = self.record_inputs()
        pats = [CAFE + f"c2/pat_0{index}" for index in range(5)]
        first = [find_marks(load_frame(frame))[0] for frame in pats[:4]]
        self.show_per_input(sent, *pats)
        self.assertEqual(CafeHeadpatPart().pat_view(self.task), 4)
        self.assertEqual(sent, first)

    def test_a_student_out_of_the_first_view_is_patted_after_the_pans(self):
        # Nobody shows until the last pan, the bottom left corner. Each key and tap moves the game on one frame.
        sent = self.record_inputs()
        self.show_per_input(sent, *[CAFE + "13_cafe2_zoomed_out"] * 4, CAFE + "17_cafe2_zoomed_mark", CAFE + "c2/pat_04")
        self.assertEqual(CafeHeadpatPart().pat_in(self.task, CAFE_2), 1)
        self.assertEqual(sent, [*(key for holds in PANS for key, _ in holds), *find_marks(load_frame(CAFE + "17_cafe2_zoomed_mark"))])

    def test_a_tap_past_the_edge_of_the_screen_is_never_made(self):
        # A mark half off the edge puts its tap outside the frame, where it can never clear and each try costs seconds.
        self.assertFalse(clear_of_ui((1.019, 0.187)))
        self.assertTrue(clear_of_ui((0.5, 0.5)))

    def test_a_rank_up_card_raised_by_a_pat_is_tapped_away_before_the_next_mark(self):
        sent = self.record_inputs()
        self.show_per_input(sent, CAFE + "c2/pat_00", "lesson/06_relationship_rank_up", CAFE + "c2/pat_04")
        self.assertEqual(CafeHeadpatPart().pat_view(self.task), 1)
        self.assertEqual(sent, [find_marks(load_frame(CAFE + "c2/pat_00"))[0], POPUP_ACTIONS[RANK_UP]])

    def test_the_emulator_pans_two_drags_each_way_instead_of_holding_keys(self):
        # Left and down, then right, then left, with no key held.
        drags = []
        self.show(CAFE + "c2/pat_04")
        with mock.patch.object(self.task, "is_adb", return_value=True), mock.patch.object(self.task, "send_key") as keys, \
                mock.patch.object(self.task, "swipe_relative", side_effect=lambda *args, **_: drags.append(args)):
            CafeHeadpatPart().pat_in(self.task, CAFE_2)
        keys.assert_not_called()
        self.assertEqual(drags, [DRAGS[key] for key in "aassddaa"])

    def test_a_mark_that_stays_is_tapped_twice_and_left(self):
        # The first tap may only bring the hidden UI back, so a mark gets a second tap, and never a third.
        sent = self.record_inputs()
        self.show_per_input(sent, CAFE + "17_cafe2_zoomed_mark")
        with mock.patch("src.tasks.cafe.PAT_WAIT", 0.3):
            self.assertEqual(CafeHeadpatPart().pat_view(self.task), 0)
        self.assertEqual(sent, find_marks(load_frame(CAFE + "17_cafe2_zoomed_mark")) * 2)

    def test_list_counts_as_sorted_only_on_relationship_rank_lowest_first(self):
        for frame, expected in [
            (INVITE + "03_list_rank_lowest_first", True),
            (INVITE + "01_list_pinned", False),
            (blank(INVITE + "03_list_rank_lowest_first", ARROW_BOX), False),
        ]:
            with self.subTest(frame=frame if isinstance(frame, str) else "arrow blanked"), mock.patch("src.tasks.cafe.ARROW_WAIT", 0.3):
                self.show(frame)
                self.assertEqual(sorted_by_rank(self.task) and arrow(self.task) == UP, expected)

    def test_the_sort_arrow_reads_either_way_where_ocr_reads_nothing(self):
        # Live on MuMu, OCR read nothing off an up arrow for seven frames running, so a list sorted the right way failed.
        for size in (None, SMALL):
            for frame, expected in [
                (INVITE + "03_list_rank_lowest_first", UP),
                (INVITE + "01_list_pinned", DOWN),
                (INVITE + "android/04_rank_highest_first", DOWN),
                (INVITE + "android/05_rank_lowest_first", UP),
                (INVITE + "android/06_lowest_first_after_tap", UP),
            ]:
                with self.subTest(frame=frame, size=size), mock.patch.object(self.task, "read_texts", return_value=[]), \
                        mock.patch("src.tasks.cafe.ARROW_WAIT", 0.3):
                    self.show(load_frame(frame, size))
                    self.assertEqual(arrow(self.task), expected)

    def test_a_blank_arrow_read_does_not_flip_a_sorted_list(self):
        # Live on MuMu, one read of the arrow came back empty on a list already lowest first, and a tap then flipped it.
        sent = self.record_inputs()
        self.show(blank(INVITE + "03_list_rank_lowest_first", ARROW_BOX), INVITE + "03_list_rank_lowest_first")
        CafeInvitePart().sort_list(self.task)
        self.assertEqual(sent, [])

    def test_list_under_the_sort_panel_is_not_reached_until_the_panel_closes(self):
        # MomoTalk's title reads through the panel's dim overlay, so a wait for the list must look past it.
        self.show(INVITE + "02_sort_panel", INVITE + "02_sort_panel", INVITE + "03_list_rank_lowest_first")
        self.task.wait_any({MOMOTALK})
        self.assertTrue(sorted_by_rank(self.task))

    def test_rows_tagged_with_a_cafe_are_passed_over(self):
        # Ako (Dress), third on the pinned list, carries a "No. 2" tag: she is in Cafe No. 2 already.
        for frame, expected, first in [
            (INVITE + "01_list_pinned", [0, 1, 3, 4], None),
            (INVITE + "03_list_rank_lowest_first", [0, 1, 2, 3, 4], "Noa"),
        ]:
            with self.subTest(frame=frame):
                self.show(frame)
                rows = free_rows(self.task)
                self.assertEqual([index for index, _ in rows], expected)
                if first:
                    self.assertEqual(rows[0], (0, first))

    def test_only_a_plain_invite_of_that_student_is_confirmed(self):
        for body, name, allowed in [
            # The first two are what the live dialog read, Tips line included.
            ("Notice Noa will be invited to the cafe. Cancel Confirm Tips Only two students can be invited per Cafe at a time.", "Noa", True),
            ("Notice Makoto (Swimsuit) will be invited to the cafe. Cancel Confirm", "Makoto", True),
            ("Would you like to invite Akane to the Cafe? Cancel Confirm", "Noa", False),
            ("Noa is already in Cafe No. 2. Invite anyway? Cancel Confirm", "Noa", False),
            ("Use 30 Pyroxene to invite Noa? Cancel Confirm", "Noa", False),
            ("Purchase an Invitation Ticket to invite Noa? Cancel Confirm", "Noa", False),
            ("Notice Sort Confirm", "Noa", False),
        ]:
            with self.subTest(body=body, name=name):
                self.assertEqual(invite_allowed(body, name), allowed)


if __name__ == "__main__":
    unittest.main()
