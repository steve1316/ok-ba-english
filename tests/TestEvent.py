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
from src.tasks.event import QUEST_TAB
from src.tasks.event import REMAINING_BOX
from src.tasks.event import has_quest
from src.tasks.event import open_quest_event
from src.tasks.event import quest_tab_open
from src.tasks.event import schedule
from src.tasks.pages import EVENT

# Where the Event frames are, under `captures/`.
E = "event/android"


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


if __name__ == "__main__":
    unittest.main()
