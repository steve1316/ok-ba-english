"""Checks the Cafe Invite part: it picks the lowest-ranked free student and confirms only a plain invite.

The Cafe frames were captured live and live in git-ignored `captures/`, so those tests skip elsewhere.
"""

import unittest

from tests.ba_case import BATestCase
from tests.ba_case import blank
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.BaseBATask import BaseBATask
from src.tasks.cafe import ARROW_BOX
from src.tasks.cafe import CAFE_ENTRY
from src.tasks.cafe import MOVE
from src.tasks.cafe import CafeInvitePart
from src.tasks.cafe import arrow_up
from src.tasks.cafe import free_rows
from src.tasks.cafe import invite_allowed
from src.tasks.cafe import sorted_by_rank
from src.tasks.pages import GUIDE
from src.tasks.pages import MOMOTALK
from src.tasks.parts import Result

CAFE = "cafe/"
INVITE = "cafe/invite/"


class TestCafe(BATestCase):
    task_class = BaseBATask

    def test_both_cafes_on_cooldown_are_left_without_opening_the_list(self):
        # Each Cafe shows its visitor Guide on the way in, and its Invitation label reads a cooldown timer.
        sent = self.record_inputs()
        self.show("lobby", CAFE + "00_loading_tip", CAFE + "01_cafe1_visitor_guide", CAFE + "02_cafe1_main",
                  CAFE + "12_cafe2_visitor_guide", CAFE + "13_cafe2_zoomed_out")
        self.assertEqual(CafeInvitePart().run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [CAFE_ENTRY, POPUP_ACTIONS[GUIDE], MOVE, POPUP_ACTIONS[GUIDE]])

    def test_list_counts_as_sorted_only_on_relationship_rank_lowest_first(self):
        for frame, expected in [
            (INVITE + "03_list_rank_lowest_first", True),
            (INVITE + "01_list_pinned", False),
            (blank(INVITE + "03_list_rank_lowest_first", ARROW_BOX), False),
        ]:
            with self.subTest(frame=frame if isinstance(frame, str) else "arrow blanked"):
                self.show(frame)
                self.assertEqual(sorted_by_rank(self.task) and arrow_up(self.task), expected)

    def test_list_under_the_sort_panel_is_not_reached_until_the_panel_closes(self):
        # MomoTalk's title reads through the panel's dim overlay, so a wait for the list must look past it.
        self.show(INVITE + "02_sort_panel", INVITE + "02_sort_panel", INVITE + "03_list_rank_lowest_first")
        self.task.wait_any({MOMOTALK})
        self.assertTrue(sorted_by_rank(self.task))

    def test_rows_tagged_with_a_cafe_are_passed_over(self):
        # Ako (Dress), third on the pinned list, carries a "No. 2" tag: she is in Cafe No. 2 already.
        for frame, expected in [
            (INVITE + "01_list_pinned", [0, 1, 3, 4]),
            (INVITE + "03_list_rank_lowest_first", [0, 1, 2, 3, 4]),
        ]:
            with self.subTest(frame=frame):
                self.show(frame)
                self.assertEqual([index for index, _ in free_rows(self.task)], expected)
        self.assertEqual(free_rows(self.task)[0], (0, "Noa"))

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
