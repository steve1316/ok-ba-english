"""Checks the Event part on saved Android frames: finding the event with a Quest tab, and the Quest tab itself.

The frames are git-ignored under `captures/event/android/`, from one running event, so a machine without them skips these tests.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from tests.ba_case import blank
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.event import BACK
from src.tasks.event import BANNER
from src.tasks.event import INFO_LEFT
from src.tasks.event import INFO_RIGHT
from src.tasks.event import QUEST_TAB
from src.tasks.event import REMAINING_BOX
from src.tasks.event import affordable
from src.tasks.event import ap_tag
from src.tasks.event import has_quest
from src.tasks.event import open_quest_event
from src.tasks.event import open_toward
from src.tasks.event import quest_shown
from src.tasks.event import quest_tab_open
from src.tasks.event import schedule
from src.tasks.pages import EVENT

# Where the Event frames are, under `captures/`.
E = "event/android"
# Mission Info on each Quest stage, 01 to 12.
INFO = [f"info_q{n:02}" for n in range(1, 11)] + ["07_info_q11", "06_info_q12"]
# Each row's Enter on the Quest tab as captured, scrolled to the bottom: rows 08 to 12.
ENTER = {8: (0.882, 0.238), 11: (0.882, 0.713), 12: (0.882, 0.873)}


class TestEvent(BATestCase):
    task_class = DailyRunTask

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
        sent = self.record_inputs()
        self.show_per_input(sent, f"{E}/01_campaign", f"{E}/02_event")
        self.assertTrue(open_quest_event(self.task))
        self.assert_clicks(sent, [BANNER])

    def test_a_story_tab_left_open_is_switched_to_quest(self):
        sent = self.record_inputs()
        self.show_per_input(sent, f"{E}/01_campaign", f"{E}/03_story_tab", f"{E}/05_quest_tab")
        self.assertTrue(open_quest_event(self.task))
        self.assert_clicks(sent, [BANNER, QUEST_TAB])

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
                self.assertEqual(ap_tag(self.task), tag)
                self.assertTrue(affordable(self.task))

    def test_short_ap_is_not_affordable(self):
        self.show(f"{E}/info_q01")
        with mock.patch("src.tasks.event.owned", return_value=5):
            self.assertFalse(affordable(self.task))

    def test_a_hidden_quest_is_reached_with_the_left_arrow(self):
        # Rows 01-07 are scrolled off, so the walk starts on the lowest row shown and steps left.
        sent = self.record_inputs()
        self.show_per_input(sent, f"{E}/05_quest_tab", *[f"{E}/info_q{n:02}" for n in range(8, 2, -1)])
        self.assertEqual(open_toward(self.task, 3), 3)
        self.assert_clicks(sent, [ENTER[8]] + [INFO_LEFT] * 5)

    def test_a_visible_quest_opens_from_its_row(self):
        sent = self.record_inputs()
        self.show_per_input(sent, f"{E}/05_quest_tab", f"{E}/06_info_q12")
        self.assertEqual(open_toward(self.task, 12), 12)
        self.assert_clicks(sent, [ENTER[12]])

    def test_the_walk_stops_where_the_right_arrow_cannot_pass(self):
        # Row 12 is hidden, as a locked row would be, and the right arrow does not move off 11, so the walk ends there.
        sent = self.record_inputs()
        self.show_per_input(sent, blank(f"{E}/05_quest_tab", (0.53, 0.83, 0.61, 0.89)), f"{E}/07_info_q11")
        self.assertEqual(open_toward(self.task, 12), 11)
        self.assert_clicks(sent, [ENTER[11], INFO_RIGHT, INFO_RIGHT])


if __name__ == "__main__":
    unittest.main()
