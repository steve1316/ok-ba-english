"""Checks the Bounty, Scrimmage and Commissions parts and the sweep helper on saved Android frames, from the stock read to the sweep's clicks.

The frames are git-ignored under `captures/bounty/android/` and the Scrimmage and Commissions folders, so a machine without them skips these tests.
"""

import unittest
from contextlib import contextmanager
from unittest import mock

from tests.ba_case import SKIP
from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import frames
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.bounty import BountyPart
from src.tasks.commissions import CommissionsPart
from src.tasks.parts import Result
from src.tasks.scrimmage import ScrimmagePart
from src.tasks.sweep import CLOSE_X
from src.tasks.sweep import COUNT_BOX
from src.tasks.sweep import MAX
from src.tasks.sweep import MINUS
from src.tasks.sweep import NOTICE_BODY_BOX
from src.tasks.sweep import NOTICE_CANCEL
from src.tasks.sweep import NOTICE_CONFIRM
from src.tasks.sweep import START_SWEEP
from src.tasks.sweep import SUMMARY_CONFIRM
from src.tasks.sweep import latest_enter
from src.tasks.sweep import notice_matches
from src.tasks.sweep import sweep

# Where the Bounty and Scrimmage frames are, under `captures/`.
FRAMES = "bounty/android"
SCRIMMAGE = "scrimmage/android"
COMMISSIONS = "commissions/android"
# The Bounty frames that follow a confirmed Notice, through to the Stage List.
AFTER_CONFIRM = frames(FRAMES, "07_after_confirm_6", "08_skip_shown", "11_back_to_info", "12_stage_list_after")
# Trinity's Stage List: each row's three stars, top row first. Blanked, a row reads short of 3 stars.
TRINITY_ROW_STARS = [(0.540, y - 0.018, 0.586, y + 0.018) for y in (0.284, 0.422, 0.560, 0.698)]


class TestBounty(BATestCase):
    task_class = DailyRunTask

    @contextmanager
    def patched(self, place: str, setting: str = "Bounty Location", extra: dict | None = None):
        """Run the part as if the lobby trip were done and the player had picked a place.

        Args:
            place: The setting's value for this test, such as "Overpass".
            setting: The part's place setting, "Bounty Location" unless the test runs another part.
            extra: The part's other settings, such as "Commissions Sweeps".
        """
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "part_config", return_value={setting: place, **(extra or {})}):
            yield

    def test_the_set_place_is_entered_and_its_latest_stage_swept(self):
        # Trinity has 4 stages, so its latest is not at the list's bottom edge.
        bounty = ["01_campaign", "02_location_select"]
        # Commissions passes its sweeps setting as the limit, and lets the Notice name any AP total.
        for part, place, shown, extra, ticket, y, limit, any_amount in [
            (BountyPart(), "Overpass", frames(FRAMES, *bounty, "03_stage_list", "04_mission_info"), None, "Bounty Ticket", 0.88, 0, False),
            (ScrimmagePart(), "Trinity", [f"{FRAMES}/01_campaign", *frames(SCRIMMAGE, "00_academy_select", "03_trinity_list", "04_mission_info")], None,
             "Scrimmage Ticket", 0.671, 0, False),
            (CommissionsPart(), "Base Defense", [f"{FRAMES}/01_campaign", *frames(COMMISSIONS, "03_request_select", "04_base_defense_list", "05_mission_info")],
             {"Commissions Sweeps": 2}, "AP", 0.880, 2, True),
        ]:
            with self.subTest(part=part.name, place=place):
                sent = self.record_inputs()
                self.show_per_input(sent, *shown)
                with self.patched(place, part.settings[0].key, extra), mock.patch("src.tasks.sweep.sweep", return_value=15) as swept:
                    self.assertEqual(part.run(self.task), Result.DONE)
                swept.assert_called_once_with(self.task, ticket, limit, any_amount)
                self.assert_clicks(sent, [part.tile, part.places[place], (0.873, y)])

    def test_latest_enter_skips_a_row_short_of_three_stars(self):
        # A player whose newest stage is not 3-starred must get the one above it, and a list with none 3-starred gets nothing.
        for case, blanked, want in [("newest", TRINITY_ROW_STARS[3:], 0.533), ("none", TRINITY_ROW_STARS, None)]:
            with self.subTest(case=case):
                self.show(blank(f"{SCRIMMAGE}/03_trinity_list", *blanked))
                got = latest_enter(self.task)
                if want is None:
                    self.assertIsNone(got)
                else:
                    self.assertAlmostEqual(got[1], want, places=2)

    def test_a_commissions_sweep_stops_at_its_limit(self):
        # Max sets 3 on these frames, so a limit of 1 presses minus twice.
        read = self.task.read_texts
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(COMMISSIONS, "05_mission_info", "06_max", "09_minus", "05_mission_info", "07_sweep_notice"), *AFTER_CONFIRM)
        # The real Notice says "Sweep 3", so a smaller count's Notice is swapped in while it is up, after the presses and Start Sweep.
        texts = lambda box: ["Use 40 AP to Sweep 1 time(s)?"] if box == NOTICE_BODY_BOX and len(sent) == 4 else read(box)
        with mock.patch.object(self.task, "read_texts", side_effect=texts):
            self.assertEqual(sweep(self.task, "AP", 1, any_amount=True), 1)
        self.assert_clicks(sent, [MAX, MINUS, MINUS, START_SWEEP, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, CLOSE_X])

    def test_a_minus_that_never_lands_stops_before_sweeping(self):
        # The count stays at Max's 3, so sweeping now would spend more AP than the setting allows.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(COMMISSIONS, "05_mission_info", "06_max", "06_max", "06_max", "06_max", "10_stage_list_after"))
        self.assertRaisesRegex(RuntimeError, "sweep count stuck", sweep, self.task, "AP", 2, any_amount=True)
        self.assertEqual(sent, [MAX, MINUS, MINUS, MINUS, CLOSE_X])

    def test_an_unread_count_is_not_taken_for_nothing_to_sweep(self):
        # A real 0 never reads, so an unread count only means 0 before any number has read. One read after that must not skip the AP.
        read = self.task.read_texts
        for case, shown, clicks in [
            ("one frame", ["05_mission_info", "06_max", "09_minus", "07_sweep_notice", *AFTER_CONFIRM], [MAX, MINUS, START_SWEEP, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, CLOSE_X]),
            ("lost after minus", ["05_mission_info", "06_max", "09_minus", "10_stage_list_after"], [MAX, MINUS, CLOSE_X]),
        ]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *[name if "/" in name else f"{COMMISSIONS}/{name}" for name in shown])
                counts_read = []

                def texts(box):
                    """Miss the count once after minus, or every time after Max's own read, and swap in a "Sweep 2" Notice.

                    Args:
                        box: The box the code under test reads.
                    """
                    if box == COUNT_BOX and len(sent) >= 1:
                        counts_read.append(len(sent))
                        first_after_minus = len(sent) == 2 and counts_read.count(2) == 1
                        if first_after_minus if case == "one frame" else len(counts_read) > 1:
                            return []
                    if case == "one frame" and box == NOTICE_BODY_BOX and len(sent) == 3:
                        return ["Use 80 AP to Sweep 2 time(s)?"]
                    return read(box)

                with mock.patch.object(self.task, "read_texts", side_effect=texts):
                    if case == "one frame":
                        self.assertEqual(sweep(self.task, "AP", 2, any_amount=True), 2)
                    else:
                        self.assertRaisesRegex(RuntimeError, "lost after 3", sweep, self.task, "AP", 2, any_amount=True)
                self.assert_clicks(sent, clicks)

    def test_notice_matches_an_ap_amount(self):
        # An AP Notice names the total cost, not the count, but the count after "Sweep" must still match.
        # OCR can read the count's leading digit twice, as "Sweep 1 13" on 2026-12-19, which is still 13 and never 1.
        for text, count, want in [("Use 120 AP to Sweep 3 time(s)?", 3, True), ("Use 120 Pyroxene to Sweep 3", 3, False),
                                  ("Use 260 AP to Sweep 1 13 time(s)?", 13, True), ("Use 260 AP to Sweep 1 13 time(s)?", 1, False)]:
            with self.subTest(text=text, count=count):
                self.assertEqual(notice_matches(text, count, "AP", True), want)

    def test_a_full_sweep_clicks_in_order(self):
        # The summary's first Confirm only closes an item tooltip, so a second one must follow.
        sent = self.record_inputs()
        shown = ["04_mission_info", "05_max", "06_sweep_notice", "07_after_confirm_6", "09_summary_tooltip", "10_summary_clean", "11_back_to_info", "12_stage_list_after"]
        self.show_per_input(sent, *frames(FRAMES, *shown))
        self.assertEqual(sweep(self.task, "Bounty Ticket"), 15)
        self.assert_clicks(sent, [MAX, START_SWEEP, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, SUMMARY_CONFIRM, CLOSE_X])

    def test_a_dropped_click_is_sent_again(self):
        # A dropped Notice Confirm would leave the Notice up until the sweep timed out.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(FRAMES, "04_mission_info", "05_max", "06_sweep_notice", "06_sweep_notice"), *AFTER_CONFIRM)
        self.assertEqual(sweep(self.task, "Bounty Ticket"), 15)
        self.assert_clicks(sent, [MAX, START_SWEEP, NOTICE_CONFIRM, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, CLOSE_X])

    def test_a_notice_that_does_not_match_is_cancelled(self):
        # A Notice that spends something else, or another count, must not be confirmed. The "digits" case hides the count inside a bigger number.
        read = self.task.read_texts
        for case, body in [("ticket", "Use 15 Pyroxene to Sweep 15"), ("ticket-first digits", "Use Bounty Ticket 150 to Sweep 15")]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, "04_mission_info", "05_max", "06_sweep_notice", "05_max", "12_stage_list_after"))
                # The body box is also the Notice's probe box, so the body is swapped in only while the Notice is up, after Max and Start Sweep.
                texts = lambda box: [body, "time(s)?"] if box == NOTICE_BODY_BOX and len(sent) == 2 else read(box)
                with mock.patch.object(self.task, "read_texts", side_effect=texts):
                    self.assertRaisesRegex(RuntimeError, "sweep notice read", sweep, self.task, "Bounty Ticket")
                self.assertNotIn(NOTICE_CONFIRM, sent)
                self.assertEqual(sent[-2:], [NOTICE_CANCEL, CLOSE_X])

    def test_nothing_to_sweep_closes_without_starting(self):
        # Commissions with 17 AP: Max leaves the count at 0, so it is clicked once more in case the first was dropped.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("commissions/android", "02_mission_info", "02_mission_info", "02_mission_info", "01_base_defense_list"))
        self.assertEqual(sweep(self.task, "AP"), 0)
        self.assertEqual(sent, [MAX, MAX, CLOSE_X])


if __name__ == "__main__":
    unittest.main()
