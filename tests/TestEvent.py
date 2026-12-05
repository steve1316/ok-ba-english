"""Checks the Event part on saved Android frames: finding the event with a Quest tab, the Quest tab itself, and the Story list.

The frames are git-ignored under `captures/event/android/`, from one running event and one archived event's Story, so a machine without them
skips these tests.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import frames
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.event import BACK
from src.tasks.event import BANNER
from src.tasks.event import EPISODE_TAG_BOX
from src.tasks.event import INFO_LEFT
from src.tasks.event import INFO_RIGHT
from src.tasks.event import QUEST_TAB
from src.tasks.event import REMAINING_BOX
from src.tasks.event import STORY_TAB
from src.tasks.event import EventPart
from src.tasks.event import affordable
from src.tasks.event import ap_tag
from src.tasks.event import has_quest
from src.tasks.event import next_row
from src.tasks.event import open_quest_event
from src.tasks.event import open_toward
from src.tasks.event import quest_shown
from src.tasks.event import quest_tab_open
from src.tasks.event import schedule
from src.tasks.event import story_tab
from src.tasks.pages import EVENT
from src.tasks.parts import Result
from src.tasks.sweep import AP_BOX
from src.tasks.sweep import NOTICE_CONFIRM
from src.tasks.sweep import owned

# Where the Event frames are, under `captures/`, and the Story frames from an archived event.
E = "event/android"
S = "event/android/story"
# Mission Info on each Quest stage, 01 to 12.
INFO = [f"info_q{n:02}" for n in range(1, 11)] + ["07_info_q11", "06_info_q12"]
# Each row's Enter on the Quest tab as captured, scrolled to the bottom: rows 08 to 12.
ENTER = {8: (0.882, 0.238), 11: (0.882, 0.713), 12: (0.882, 0.873)}
# Bounty's Sweep Complete screens, the same on every AP and ticket sweep: after Notice Confirm, then its Skip.
SWEEP_DONE = frames("bounty/android", "07_after_confirm_6", "08_skip_shown")


class TestEvent(BATestCase):
    task_class = DailyRunTask

    def run_part(self, stage: str, runs: int = 0) -> Result:
        """Run the part as if the lobby trip were done, with the player's settings.

        Args:
            stage: The "Event Quest stage" value for this test, "Off" or a stage number.
            runs: The "Event Quest runs" value, 0 unless the test caps the runs.

        Returns:
            What the part returned.
        """
        config = {"Event Quest stage": stage, "Event Quest runs": runs}
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "part_config", return_value=config):
            return EventPart().run(self.task)

    def run_on_info(self, stage: str, runs: int, shown: list[int], stars: list[int], can_afford: bool = True) -> dict:
        """Run the part with Mission Info's reads and the battle and sweep helpers mocked, from the event's Quest tab.

        Args:
            stage: The "Event Quest stage" value for this test.
            runs: The "Event Quest runs" value.
            shown: The stage each pass's `open_toward` lands on, in order.
            stars: The stars each pass reads, in order.
            can_afford: What `affordable` says.

        Returns:
            The mocks by name, with "result" holding what the part returned or the error it raised.
        """
        mocks = {name: mock.MagicMock(name=name) for name in ("fight", "sweep", "close_info", "log_info")}
        mocks["sweep"].return_value = 1
        reads = {"open_quest_event": mock.Mock(return_value=True), "open_toward": mock.Mock(side_effect=shown), "stars_earned": mock.Mock(side_effect=stars),
                 "affordable": mock.Mock(return_value=can_afford)}
        helpers = {name: mocks[name] for name in ("fight", "sweep", "close_info")}
        with mock.patch.multiple("src.tasks.event", **reads, **helpers), mock.patch.object(self.task, "log_info", mocks["log_info"]):
            try:
                mocks["result"] = self.run_part(stage, runs)
            except RuntimeError as err:
                mocks["result"] = err
        return mocks

    def test_event_page_and_quest_tab(self):
        # 02 is the page as it opens, which remembers the Quest tab from last time.
        for name, on_quest in [("02_event", True), ("03_story_tab", False), ("04_challenge_tab", False), ("05_quest_tab", True)]:
            with self.subTest(name):
                self.show(f"{E}/{name}")
                self.assertEqual(self.task.current_page(), EVENT)
                self.assertTrue(has_quest(self.task))
                self.assertEqual(quest_tab_open(self.task), on_quest)
        self.show(f"{E}/02_event")
        self.assertIn("11/23/2026", schedule(self.task))

    def test_the_quest_event_opens_on_its_quest_tab(self):
        # The page remembers the tab open last time, so a Story tab left open is switched to Quest.
        for shown, clicks in [(["02_event"], [BANNER]), (["03_story_tab", "05_quest_tab"], [BANNER, QUEST_TAB])]:
            with self.subTest(shown[0]):
                sent = self.record_inputs()
                self.show_per_input(sent, f"{E}/01_campaign", *[f"{E}/{name}" for name in shown])
                self.assertTrue(open_quest_event(self.task))
                self.assert_clicks(sent, clicks)

    def test_no_banner_means_no_event(self):
        sent = self.record_inputs()
        self.show(blank(f"{E}/01_campaign", REMAINING_BOX))
        with mock.patch.object(self.task, "log_info") as log:
            self.assertFalse(open_quest_event(self.task))
        self.assertEqual(sent, [])
        log.assert_called_with("Event: no event")

    def test_a_story_only_event_is_passed_over(self):
        # The banner never changes, so the one event running has no Quest tab.
        sent = self.record_inputs()
        self.show_per_input(sent, f"{E}/01_campaign", f"{E}/02_event", f"{E}/01_campaign")
        with mock.patch("src.tasks.event.has_quest", return_value=False), mock.patch("src.tasks.event.BANNER_WAIT", 1), \
                mock.patch.object(self.task, "log_info") as log:
            self.assertFalse(open_quest_event(self.task))
        self.assert_clicks(sent, [BANNER, BACK])
        log.assert_called_with("Event: no event with a Quest tab")

    def test_an_event_seen_again_ends_the_search(self):
        # The banner changes but comes back to the same event, so its schedule repeats and the search stops instead of looping.
        sent = self.record_inputs()
        moved = blank(f"{E}/01_campaign", (0.0, 0.18, 0.20, 0.30))
        self.show_per_input(sent, f"{E}/01_campaign", f"{E}/02_event", moved, f"{E}/02_event", moved)
        with mock.patch("src.tasks.event.has_quest", return_value=False), mock.patch.object(self.task, "log_info") as log:
            self.assertFalse(open_quest_event(self.task))
        self.assert_clicks(sent, [BANNER, BACK, BANNER, BACK])
        log.assert_called_with("Event: no event with a Quest tab")

    def test_quest_numbers_read_from_mission_info(self):
        # OCR reads the title as "01 | Street ...", "10| Supply ..." or the number on its own.
        for n, name in enumerate(INFO, start=1):
            with self.subTest(name):
                self.show(f"{E}/{name}")
                self.assertEqual(quest_shown(self.task), n)

    def test_ap_tag(self):
        # OCR drops the tag's arrow on 05 and 12, "182167", so the top bar's AP splits it.
        for name, tag in [("info_q01", (182, 172)), ("info_q05", (182, 167)), ("06_info_q12", (182, 162))]:
            with self.subTest(name):
                self.show(f"{E}/{name}")
                self.assertEqual(ap_tag(self.task, owned(self.task, AP_BOX)), tag)
                self.assertTrue(affordable(self.task))

    def test_short_ap_is_not_affordable(self):
        self.show(f"{E}/info_q01")
        with mock.patch("src.tasks.event.owned", return_value=5):
            self.assertFalse(affordable(self.task))

    def test_episode_tag(self):
        self.show(f"{S}/s12_episode_info")
        self.assertEqual(ap_tag(self.task, 193, EPISODE_TAG_BOX), (193, 183))

    def test_next_row_is_the_topmost_tagged_row(self):
        # On s47 rows 01 and 02 are played and have lost their tag, so 03 is next. Row numbers do not always read, such as 02 on s11.
        for name, title, enter in [("s11_dt_list", "Ha Dong Jung", (0.882, 0.266)), ("s20_list_after", "Black Tortoise", (0.882, 0.266)),
                                   ("s47_list_cleared", "Cheo Mae", (0.882, 0.538))]:
            with self.subTest(name):
                self.show(f"{S}/{name}")
                row = next_row(self.task)
                self.assertIn(title, row.name)
                self.assertAlmostEqual(row.enter[0], enter[0], delta=0.02)
                self.assertAlmostEqual(row.enter[1], enter[1], delta=0.02)

    def test_a_locked_next_row_has_no_enter(self):
        self.show(blank(f"{S}/s47_list_cleared", (0.84, 0.50, 0.93, 0.58)))
        row = next_row(self.task)
        self.assertIn("Cheo Mae", row.name)
        self.assertIsNone(row.enter)

    def test_no_tag_means_all_played(self):
        self.show(blank(f"{S}/s47_list_cleared", (0.60, 0.18, 0.70, 0.97)))
        self.assertIsNone(next_row(self.task))

    def test_story_tab_opens_from_the_quest_tab(self):
        # An event with no tabs is already on its Story list.
        for shown, clicks in [([f"{E}/02_event", f"{E}/03_story_tab"], [STORY_TAB]), ([f"{S}/s47_list_cleared"], [])]:
            with self.subTest(shown[0]):
                sent = self.record_inputs()
                self.show_per_input(sent, *shown)
                story_tab(self.task)
                self.assert_clicks(sent, clicks)

    def test_a_quest_opens_from_its_row_or_the_lowest_row_shown(self):
        # Rows 01-07 are scrolled off, so 3 starts on row 08 and steps left. Row 12 shows, so 12 opens from it.
        for pick, shown, clicks in [(3, [f"info_q{n:02}" for n in range(8, 2, -1)], [ENTER[8]] + [INFO_LEFT] * 5), (12, ["06_info_q12"], [ENTER[12]])]:
            with self.subTest(pick=pick):
                sent = self.record_inputs()
                self.show_per_input(sent, f"{E}/05_quest_tab", *[f"{E}/{name}" for name in shown])
                self.assertEqual(open_toward(self.task, pick), pick)
                self.assert_clicks(sent, clicks)

    def test_the_walk_stops_where_the_right_arrow_cannot_pass(self):
        # Row 12 is hidden, as a locked row would be, and the right arrow does not move off 11, so the walk ends there.
        sent = self.record_inputs()
        self.show_per_input(sent, blank(f"{E}/05_quest_tab", (0.53, 0.83, 0.61, 0.89)), f"{E}/07_info_q11")
        self.assertEqual(open_toward(self.task, 12), 11)
        self.assert_clicks(sent, [ENTER[11], INFO_RIGHT, INFO_RIGHT])

    def test_nothing_set_skips_without_clicking(self):
        sent = self.record_inputs()
        self.assertEqual(self.run_part("Off"), Result.SKIPPED)
        self.assertEqual(sent, [])

    def test_a_three_starred_pick_is_swept(self):
        # Quest 12's count already reads 1, so Max leaves it there and no minus is pressed. The sweep closes back to the Quest tab.
        sent = self.record_inputs()
        after = [f"{E}/{name}" for name in ["05_quest_tab", "06_info_q12", "06_info_q12", "06_info_q12", "28_sweep_notice"]]
        self.show_per_input(sent, *after, *SWEEP_DONE, f"{E}/06_info_q12", f"{E}/30_info_closed")
        with mock.patch("src.tasks.event.open_quest_event", return_value=True):
            self.assertEqual(self.run_part("12", 1), Result.DONE)
        self.assertEqual(sent.count(NOTICE_CONFIRM), 1)

    def test_an_uncleared_pick_is_fought_then_swept_for_the_rest(self):
        # The fight on the pick is one of the runs. 0 runs stays "as many as AP allows", and 1 run is the fight alone.
        for runs, limit in [(3, 2), (0, 0), (1, None)]:
            with self.subTest(runs=runs):
                mocks = self.run_on_info("12", runs, [12, 12], [0, 3])
                self.assertEqual(mocks["result"], Result.DONE)
                mocks["fight"].assert_called_once_with(self.task, EVENT)
                if limit is None:
                    mocks["sweep"].assert_not_called()
                else:
                    mocks["sweep"].assert_called_once_with(self.task, "AP", limit, any_amount=True, closes_to=EVENT)

    def test_a_stage_on_the_way_is_fought_first(self):
        # Quest 10 has no stars, so it blocks the arrows. Fighting it is not a run of the pick.
        mocks = self.run_on_info("12", 3, [10, 12], [0, 3])
        self.assertEqual(mocks["result"], Result.DONE)
        mocks["fight"].assert_called_once_with(self.task, EVENT)
        mocks["sweep"].assert_called_once_with(self.task, "AP", 3, any_amount=True, closes_to=EVENT)

    def test_short_ap_skips_the_fight(self):
        mocks = self.run_on_info("12", 0, [12], [0], can_afford=False)
        self.assertEqual(mocks["result"], Result.SKIPPED)
        mocks["fight"].assert_not_called()
        mocks["close_info"].assert_called_once()
        mocks["log_info"].assert_called_with("Event: not enough AP for Quest 12")

    def test_a_pick_that_cannot_run_fails_with_mission_info_closed(self):
        # Locked: the arrows stop on a cleared 11. Past the pick: a dropped left arrow leaves 6 when 3 was picked, which must not spend AP.
        for case, stage, shown, stars, message in [("locked", "12", 11, 3, "Quest 12 is locked. Play more of the Event Story."),
                                                   ("under three stars", "12", 12, 2, "Quest 12 needs 3 stars to sweep"),
                                                   ("past the pick, cleared", "3", 6, 3, "could not reach Quest 3"),
                                                   ("past the pick, uncleared", "3", 6, 0, "could not reach Quest 3")]:
            with self.subTest(case):
                mocks = self.run_on_info(stage, 0, [shown], [stars])
                self.assertEqual(str(mocks["result"]), message)
                mocks["close_info"].assert_called_once()
                mocks["fight"].assert_not_called()
                mocks["sweep"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
