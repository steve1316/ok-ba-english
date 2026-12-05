"""Checks the Mission part on saved Android frames: the tall Mission Info, finding a named stage, and sweeping a Multi-Sweep list.

The frames are git-ignored under `captures/mission/android/`, so a machine without them skips these tests. Bounty's Sweep Complete frames
stand in for Mission's, which were never captured because every capture was Cancelled.
"""

import unittest

from tests.ba_case import BATestCase
from tests.ba_case import frames
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.mission import StageEntry
from src.tasks.mission import parse_stage
from src.tasks.pages import MISSION_AREA
from src.tasks.sweep import NOTICE_CONFIRM
from src.tasks.sweep import SUMMARY_CONFIRM
from src.tasks.sweep import TALL
from src.tasks.sweep import sweep

# Where the Mission frames are, under `captures/`.
M = "mission/android"
# Bounty's Sweep Complete frames, from the Notice's Confirm to the summary.
SWEEP_DONE = frames("bounty/android", "07_after_confirm_6", "08_skip_shown")
# Where OCR reads "Skip" on those frames.
SKIP = (0.498, 0.708)


class TestMission(BATestCase):
    task_class = DailyRunTask

    def test_a_tall_mission_info_sweeps_with_its_own_points(self):
        # Hard 30-3 with 3 tries left: Max sets 3, and every button sits lower than on the short dialog.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "08_info_hard_30-3", "09_hard_max", "10_hard_notice"), *SWEEP_DONE, *frames(M, "11_after_cancel", "12_closed"))
        self.assertEqual(sweep(self.task, "AP", any_amount=True, closes_to=MISSION_AREA), 3)
        self.assert_clicks(sent, [TALL.count.max, TALL.start_sweep, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, TALL.close_x])

    def test_stage_entries_parse(self):
        # Players type these by hand, so case and spaces must not matter.
        for text, want in [("24-3 x5", (False, 24, "3", 5)), ("Hard 24-3 x3", (True, 24, "3", 3)), ("H24-3", (True, 24, "3", 0)),
                           ("h24-3x5", (True, 24, "3", 5)), ("30-a", (False, 30, "A", 0))]:
            with self.subTest(text=text):
                self.assertEqual(parse_stage(text), StageEntry(*want))

    def test_bad_stage_entries_raise(self):
        # Hard has no A stage, and a stage past 5 does not exist, so neither may reach the game.
        for text in ["Hard 24-A", "24-6", "24", "x5", "Normal 24-3"]:
            with self.subTest(text=text):
                self.assertRaisesRegex(ValueError, text, parse_stage, text)


if __name__ == "__main__":
    unittest.main()
