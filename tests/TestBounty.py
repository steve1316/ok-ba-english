"""Checks the Bounty and Scrimmage parts and the sweep helper on saved Android frames, from the tickets read to the sweep's clicks.

The frames are git-ignored under `captures/bounty/android/` and the Scrimmage and Commissions folders, so a machine without them skips these tests.
"""

import unittest
from contextlib import contextmanager
from unittest import mock

from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import frames
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.bounty import BOUNTY_TILE
from src.tasks.bounty import LOCATIONS
from src.tasks.bounty import BountyPart
from src.tasks.parts import Result
from src.tasks.scrimmage import ACADEMIES
from src.tasks.scrimmage import SCRIMMAGE_TILE
from src.tasks.scrimmage import ScrimmagePart
from src.tasks.sweep import CLOSE_X
from src.tasks.sweep import MAX
from src.tasks.sweep import NOTICE_BODY_BOX
from src.tasks.sweep import NOTICE_CANCEL
from src.tasks.sweep import NOTICE_CONFIRM
from src.tasks.sweep import START_SWEEP
from src.tasks.sweep import SUMMARY_CONFIRM
from src.tasks.sweep import latest_enter
from src.tasks.sweep import skip_to_summary
from src.tasks.sweep import sweep
from src.tasks.sweep import tickets_owned

# Where the Bounty frames are, under `captures/`.
FRAMES = "bounty/android"
# The three objective stars on Mission Info. Blanked, none of them reads yellow.
STAR_BOX = (0.115, 0.49, 0.145, 0.62)
# Where OCR reads "Skip" on the captured Sweep Complete frames.
SKIP = (0.498, 0.708)
# Trinity's Stage List: each row's three stars, top row first. Blanked, a row reads short of 3 stars.
TRINITY_ROW_STARS = [(0.540, y - 0.018, 0.586, y + 0.018) for y in (0.284, 0.422, 0.560, 0.698)]


class TestBounty(BATestCase):
    task_class = DailyRunTask

    @contextmanager
    def patched(self, place: str, setting: str = "Bounty location"):
        """Run the part as if the lobby trip were done and the player had picked a place.

        Args:
            place: The setting's value for this test, such as "Overpass".
            setting: The part's place setting, "Bounty location" unless the test runs Scrimmage.
        """
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "part_config", return_value={setting: place}):
            yield

    def test_no_tickets_skips_without_entering(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(FRAMES, "01_campaign", "13_location_zero"))
        with self.patched("Overpass"):
            self.assertEqual(BountyPart().run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [BOUNTY_TILE])

    def test_the_set_location_is_entered_and_its_latest_stage_swept(self):
        for location, stage_list in [("Overpass", "03_stage_list"), ("Desert Railroad", "15_desert_list")]:
            with self.subTest(location=location):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, "01_campaign", "02_location_select", stage_list, "04_mission_info"))
                with self.patched(location), mock.patch("src.tasks.sweep.sweep", return_value=15) as swept:
                    self.assertEqual(BountyPart().run(self.task), Result.DONE)
                swept.assert_called_once_with(self.task, "Bounty Ticket")
                self.assert_clicks(sent, [BOUNTY_TILE, LOCATIONS[location], (0.873, 0.88)])

    def test_the_set_academy_is_entered_and_its_latest_stage_swept(self):
        for academy, stage_list in [("Trinity", "03_trinity_list"), ("Gehenna", "01_gehenna_list")]:
            with self.subTest(academy=academy):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, "01_campaign"), *frames("scrimmage/android", "00_academy_select", stage_list, "04_mission_info"))
                with self.patched(academy, "Scrimmage academy"), mock.patch("src.tasks.sweep.sweep", return_value=15) as swept:
                    self.assertEqual(ScrimmagePart().run(self.task), Result.DONE)
                swept.assert_called_once_with(self.task, "Scrimmage Ticket")
                self.assert_clicks(sent, [SCRIMMAGE_TILE, ACADEMIES[academy], (0.873, 0.671)])

    def test_an_unknown_location_fails_without_clicking(self):
        # A setting saved before an option was renamed must not click a missing point.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(FRAMES, "01_campaign"))
        with self.patched("Old Location"):
            self.assertRaisesRegex(RuntimeError, "Old Location", BountyPart().run, self.task)
        self.assertEqual(sent, [])

    def test_tickets_owned(self):
        for frame, owned in [(f"{FRAMES}/02_location_select", 15), (f"{FRAMES}/13_location_zero", 0), ("scrimmage/android/00_academy_select", 15)]:
            for size in (None, SMALL):
                with self.subTest(frame=frame, size=size):
                    self.show(load_frame(frame, size))
                    self.assertEqual(tickets_owned(self.task), owned)

    def test_latest_enter_is_the_bottom_one(self):
        # Trinity has 4 stages, so its latest is not at the list's bottom edge.
        for frame, y in [(f"{FRAMES}/03_stage_list", 0.88), (f"{FRAMES}/15_desert_list", 0.88), (f"{FRAMES}/16_classroom_list", 0.88),
                         ("scrimmage/android/03_trinity_list", 0.671)]:
            for size in (None, SMALL):
                with self.subTest(frame=frame, size=size):
                    self.show(load_frame(frame, size))
                    x, got = latest_enter(self.task)
                    self.assertAlmostEqual(x, 0.873, places=2)
                    self.assertAlmostEqual(got, y, places=2)

    def test_latest_enter_skips_a_row_short_of_three_stars(self):
        # A player whose newest stage is not 3-starred must get the one above it, and a list with none 3-starred gets nothing.
        for case, blanked, want in [("newest", TRINITY_ROW_STARS[3:], 0.533), ("none", TRINITY_ROW_STARS, None)]:
            for size in (None, SMALL):
                with self.subTest(case=case, size=size):
                    self.show(blank("scrimmage/android/03_trinity_list", *blanked, size=size))
                    got = latest_enter(self.task)
                    if want is None:
                        self.assertIsNone(got)
                    else:
                        self.assertAlmostEqual(got[1], want, places=2)

    def test_a_scrimmage_sweep_confirms_its_notice(self):
        # Scrimmage's Notice names the count after the ticket: "Use Scrimmage Ticket 15, AP 0 to Sweep 15 time(s)?".
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("scrimmage/android", "04_mission_info", "05_max", "06_sweep_notice"),
                            *frames(FRAMES, "07_after_confirm_6", "08_skip_shown", "11_back_to_info", "12_stage_list_after"))
        self.assertEqual(sweep(self.task, "Scrimmage Ticket"), 15)
        self.assert_clicks(sent, [MAX, START_SWEEP, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, CLOSE_X])

    def test_a_full_sweep_clicks_in_order(self):
        # The tooltip case: the summary's first Confirm only closes an item tooltip, so a second one must follow.
        for case, after_skip, confirms in [("clean", ["08_skip_shown"], 1), ("tooltip", ["09_summary_tooltip", "10_summary_clean"], 2)]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, "04_mission_info", "05_max", "06_sweep_notice", "07_after_confirm_6", *after_skip, "11_back_to_info", "12_stage_list_after"))
                self.assertEqual(sweep(self.task, "Bounty Ticket"), 15)
                self.assert_clicks(sent, [MAX, START_SWEEP, NOTICE_CONFIRM, SKIP, *[SUMMARY_CONFIRM] * confirms, CLOSE_X])

    def test_a_dropped_click_is_sent_again(self):
        # A dropped Max would sweep the default count of 1. A dropped Notice Confirm would leave the Notice up until the sweep timed out.
        rest = ["07_after_confirm_6", "08_skip_shown", "11_back_to_info", "12_stage_list_after"]
        for case, shown, clicks in [("max", ["04_mission_info", "04_mission_info", "05_max", "06_sweep_notice"], [MAX, MAX, START_SWEEP, NOTICE_CONFIRM]),
                                    ("notice", ["04_mission_info", "05_max", "06_sweep_notice", "06_sweep_notice"], [MAX, START_SWEEP, NOTICE_CONFIRM, NOTICE_CONFIRM])]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, *shown, *rest))
                self.assertEqual(sweep(self.task, "Bounty Ticket"), 15)
                self.assert_clicks(sent, [*clicks, SKIP, SUMMARY_CONFIRM, CLOSE_X])

    def test_skip_waits_through_loading_and_clicks_skip_once(self):
        # Played on a clock: Loading, then Skip for less than `RETRY_AFTER`, then the summary.
        sent = self.record_inputs()
        self.show_timed((f"{FRAMES}/07_after_confirm_1", 0.3), (f"{FRAMES}/07_after_confirm_6", 0.6), (f"{FRAMES}/08_skip_shown", 60))
        skip_to_summary(self.task)
        self.assert_clicks(sent, [SKIP])

    def test_a_stage_without_three_stars_is_not_swept(self):
        sent = self.record_inputs()
        self.show_per_input(sent, blank(f"{FRAMES}/04_mission_info", STAR_BOX), *frames(FRAMES, "12_stage_list_after"))
        self.assertRaisesRegex(RuntimeError, "needs 3 stars to sweep", sweep, self.task, "Bounty Ticket")
        self.assertEqual(sent, [CLOSE_X])

    def test_a_notice_that_does_not_match_is_cancelled(self):
        # A Notice that spends something else, or another count, must not be confirmed. "digits" holds the count inside bigger numbers.
        read = self.task.read_texts
        for case, body in [("ticket", "Use 15 Pyroxene to Sweep 15"), ("count", "Use 5 Bounty Ticket to Sweep 5"),
                           ("digits", "Use 115 Bounty Ticket to Sweep 150")]:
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
