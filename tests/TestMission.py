"""Checks the Mission part on saved Android frames: the tall Mission Info, finding a named stage, and sweeping a Multi-Sweep list.

The frames are git-ignored under `captures/mission/android/`, so a machine without them skips these tests. Bounty's Sweep Complete frames
stand in for Mission's, which were never captured because every capture was Cancelled.
"""

import unittest
from unittest import mock

from tests.ba_case import SKIP
from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import frames
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.mission import AREA_LEFT
from src.tasks.mission import AREA_RIGHT
from src.tasks.mission import CONTENT_CANCEL
from src.tasks.mission import CONTENT_CONFIRM
from src.tasks.mission import CONTENT_ROWS_BOX
from src.tasks.mission import ENTER_X
from src.tasks.mission import HARD_TAB
from src.tasks.mission import INFO_LEFT
from src.tasks.mission import LIST_CLOSE
from src.tasks.mission import LIST_MAX
from src.tasks.mission import LIST_MIN
from src.tasks.mission import LIST_SWEEP
from src.tasks.mission import MISSION_TILE
from src.tasks.mission import MULTI_SWEEP_BUTTON
from src.tasks.mission import NORMAL_TAB
from src.tasks.mission import MissionPart
from src.tasks.mission import PREVIEW_BOX
from src.tasks.mission import REMAINING_BOX
from src.tasks.mission import STAGE_OPTIONS
from src.tasks.mission import StageEntry
from src.tasks.mission import content_rounds
from src.tasks.mission import go_area
from src.tasks.mission import info_title
from src.tasks.mission import open_stage
from src.tasks.mission import open_tab
from src.tasks.mission import parse_stage
from src.tasks.mission import picked_stages
from src.tasks.mission import preview
from src.tasks.mission import sweep_list
from src.tasks.mission import sweep_stage
from src.tasks.mission import tab_active
from src.tasks.mission import tab_point
from src.tasks.pages import MISSION_INFO
from src.tasks.parts import Result
from src.tasks.sweep import NOTICE_CONFIRM
from src.tasks.sweep import SUMMARY_CONFIRM
from src.tasks.sweep import TALL

# Where the Mission frames are, under `captures/`.
M = "mission/android"
# Bounty's Sweep Complete frames, from the Notice's Confirm to the summary.
SWEEP_DONE = frames("bounty/android", "07_after_confirm_6", "08_skip_shown")


class TestMission(BATestCase):
    task_class = DailyRunTask

    def run_part(self, stages: list[str], multi_sweep: str = "Off") -> Result:
        """Run the part as if the lobby trip were done, with the player's settings.

        Args:
            stages: The "Mission Stages" entries for this test.
            multi_sweep: The "Mission Multi-Sweep List" value, "Off" unless the test sweeps a list.

        Returns:
            What the part returned.
        """
        config = {"Mission Multi-Sweep List": multi_sweep, "Mission Multi-Sweep Runs": 0, "Mission Stages": stages}
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "part_config", return_value=config):
            return MissionPart().run(self.task)

    def test_nothing_set_skips_without_clicking(self):
        sent = self.record_inputs()
        self.assertEqual(self.run_part([]), Result.SKIPPED)
        self.assertEqual(sent, [])

    def test_a_bad_entry_fails_before_clicking(self):
        # The good entry before it must not be swept either, so a typo never leaves the day half done.
        sent = self.record_inputs()
        self.assertRaisesRegex(RuntimeError, "Hard 24-A", self.run_part, ["30-3", "Hard 24-A"])
        self.assertEqual(sent, [])

    def test_a_stage_under_three_stars_names_it(self):
        # The stage is closed and named, and the entry after it never runs.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "02_campaign", "03_area_latest", "07_hard", "08_info_hard_30-3", "12_closed"))
        with mock.patch("src.tasks.sweep.stars_earned", return_value=2):
            self.assertRaisesRegex(RuntimeError, "Hard 30-3: needs 3 stars to sweep", self.run_part, ["Hard 30-3", "30-3"])
        self.assert_clicks(sent, [MISSION_TILE, HARD_TAB, (ENTER_X, 0.661), TALL.close_x])

    def test_only_real_stages_can_be_picked(self):
        # Normal has 1-5 and an A on every third area, Hard only 1-3, so a stage the game lacks can never reach it.
        self.assertEqual(len(STAGE_OPTIONS), 250)
        self.assertEqual(len(set(STAGE_OPTIONS)), 250)
        for label, offered in [("24-3", True), ("24-A", True), ("23-A", False), ("Hard 24-3", True), ("Hard 24-4", False), ("Hard 24-A", False), ("31-1", False)]:
            with self.subTest(label=label):
                self.assertEqual(label in STAGE_OPTIONS, offered)
        for label in STAGE_OPTIONS:
            parse_stage(label)

    def test_each_picked_stage_keeps_its_own_runs(self):
        # Runs are saved apart from the list. A stage past the saved runs starts at 1, and 0 means all the AP.
        self.assertEqual(picked_stages(["24-3", "Hard 24-3", "30-A"], [5, 0]),
                         [StageEntry(False, 24, "3", 5), StageEntry(True, 24, "3", 0), StageEntry(False, 30, "A", 1)])

    def test_stage_entries_parse(self):
        # Case and spaces must not matter, since a saved config can be edited by hand.
        for text, want in [("24-3 x5", (False, 24, "3", 5)), ("Hard 24-3 x3", (True, 24, "3", 3)), ("H24-3", (True, 24, "3", 0)),
                           ("h24-3x5", (True, 24, "3", 5)), ("30-a", (False, 30, "A", 0))]:
            with self.subTest(text=text):
                self.assertEqual(parse_stage(text), StageEntry(*want))

    def test_bad_stage_entries_raise(self):
        # Hard has no A stage, and a stage past 5 does not exist, so neither may reach the game. "x0" would read as Max and spend all the AP.
        for text in ["Hard 24-A", "24-6", "24", "x5", "Normal 24-3", "24-3 x0"]:
            with self.subTest(text=text):
                self.assertRaisesRegex(ValueError, text, parse_stage, text)

    def test_a_hard_stage_sweeps_its_tries_left(self):
        # "x5" on a Hard stage with 3 tries left: Max caps at 3, so minus is never pressed and nothing fails.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "03_area_latest", "07_hard", "08_info_hard_30-3", "09_hard_max", "10_hard_notice"), *SWEEP_DONE,
                            *frames(M, "11_after_cancel", "12_closed"))
        self.assertEqual(sweep_stage(self.task, parse_stage("Hard 30-3 x5")), 3)
        self.assert_clicks(sent, [HARD_TAB, (ENTER_X, 0.661), TALL.count.max, TALL.start_sweep, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, TALL.close_x])

    def test_a_hidden_stage_is_reached_with_the_info_arrow(self):
        # Area 29's Normal list opens scrolled down to 29-2, so 29-1 is reached by entering 29-2 and stepping left once.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "03_area_latest", "21_area29", "21_area29", "22_info_29-2", "23_info_29-1"))
        go_area(self.task, 29)
        open_tab(self.task, False)
        open_stage(self.task, 29, "1")
        self.assert_clicks(sent, [AREA_LEFT, NORMAL_TAB, (ENTER_X, 0.388), INFO_LEFT])
        self.assertEqual(self.task.current_page(), MISSION_INFO)
        self.assertEqual(info_title(self.task), "29-1")

    def test_a_missed_remaining_read_does_not_pass_for_the_normal_tab(self):
        # A dropped Normal click leaves the Hard rows up. With "Remaining" missed by OCR they look like Normal rows, and Hard 30-3's title also
        # reads "30-3", so the Hard stage would be swept for a Normal entry.
        read = self.task.read_texts
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "07_hard"))
        with mock.patch.object(self.task, "read_texts", side_effect=lambda box: [] if box == REMAINING_BOX else read(box)):
            self.assertRaisesRegex(RuntimeError, "the Normal tab did not open", open_tab, self.task, False)
        self.assert_clicks(sent, [NORMAL_TAB, NORMAL_TAB])

    def test_an_area_past_the_latest_fails(self):
        # The latest area has no right arrow, so the number never moves and the part must stop rather than loop.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "03_area_latest"))
        self.assertRaisesRegex(RuntimeError, "no area 31", go_area, self.task, 31)
        self.assert_clicks(sent, [AREA_RIGHT, AREA_RIGHT])

    def test_tab_active(self):
        # OCR reads the active tab's digit only sometimes, so the fill colour has to say which list is open.
        for frame, active in [("13_multi_sweep", 1), ("14_tab2", 2), ("17_tab3", 3)]:
            self.show(load_frame(f"{M}/{frame}"))
            for n in range(1, 8):
                with self.subTest(frame=frame, n=n):
                    self.assertEqual(tab_active(self.task, n), n == active)

    def test_preview(self):
        # The AP before and after the rounds set. At 1280x720 the arrow drops out and "150 -> 140" reads "150140", which must still split.
        for frame, want in [("13_multi_sweep", (150, 50)), ("14_tab2", (150, 140))]:
            for size in (None, SMALL):
                with self.subTest(frame=frame, size=size):
                    self.show(load_frame(f"{M}/{frame}", size))
                    self.assertEqual(preview(self.task, 150), want)

    def test_a_list_sweeps_its_rounds(self):
        # With 150 AP list 2 could take more rounds, but MAX leaves the preview at 150 -> 140 here, so it is pressed twice and 1 round is swept.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "12_closed", "13_multi_sweep", "14_tab2", "14_tab2", "14_tab2", "15_sweep_content"), *SWEEP_DONE,
                            *frames(M, "16_after_cancel", "19_closed_ms"))
        self.assertEqual(sweep_list(self.task, 2, 0), 1)
        self.assert_clicks(sent, [MULTI_SWEEP_BUTTON, tab_point(2), LIST_MAX, LIST_MAX, LIST_SWEEP, CONTENT_CONFIRM, SKIP, SUMMARY_CONFIRM, LIST_CLOSE])

    def test_a_list_with_nothing_to_sweep_closes(self):
        # An unchanged preview means no AP for a round, no Hard tries left, or nothing ticked, so Multi-Sweep is never pressed.
        read = self.task.read_texts
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "12_closed", "13_multi_sweep", "14_tab2", "14_tab2", "14_tab2", "19_closed_ms"))
        with mock.patch.object(self.task, "read_texts", side_effect=lambda box: ["150 -> 150"] if box == PREVIEW_BOX else read(box)):
            self.assertEqual(sweep_list(self.task, 2, 0), 0)
        self.assert_clicks(sent, [MULTI_SWEEP_BUTTON, tab_point(2), LIST_MAX, LIST_MAX, LIST_CLOSE])

    def test_sweep_content_is_checked_against_the_preview_and_runs(self):
        # Confirming any refused one would spend AP the setting or the preview did not allow. The frame reads "Use 10 AP" and "Sweep Count 1".
        self.show(load_frame(f"{M}/15_sweep_content"))
        read = self.task.read_texts
        for case, cost, runs, rows, want in [("matches", 10, 0, None, 1), ("another cost", 20, 0, None, None),
                                             ("over the runs", 10, 1, ["Sweep Count 2"], None), ("rows disagree", 10, 0, ["Sweep Count 1", "Sweep Count 2"], None)]:
            with self.subTest(case=case):
                with mock.patch.object(self.task, "read_texts", side_effect=lambda box: rows if rows and box == CONTENT_ROWS_BOX else read(box)):
                    self.assertEqual(content_rounds(self.task, cost, runs), want)

    def test_sweep_content_that_does_not_match_is_cancelled(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(M, "12_closed", "13_multi_sweep", "14_tab2", "14_tab2", "14_tab2", "15_sweep_content", "16_after_cancel", "19_closed_ms"))
        read = self.task.read_texts
        with mock.patch.object(self.task, "read_texts", side_effect=lambda box: ["Sweep Count 1", "Sweep Count 2"] if box == CONTENT_ROWS_BOX else read(box)):
            self.assertRaisesRegex(RuntimeError, "Sweep Content read", sweep_list, self.task, 2, 0)
        self.assert_clicks(sent, [MULTI_SWEEP_BUTTON, tab_point(2), LIST_MAX, LIST_MAX, LIST_SWEEP, CONTENT_CANCEL, LIST_CLOSE])


if __name__ == "__main__":
    unittest.main()
