"""Checks `go` and `go_lobby`: one click per hop, nothing when already there, and a re-click only when the click was dropped.

The fade test plays frames on a clock, since telling a dropped click from a slow fade is a question of how long the old page holds.
"""

import unittest
from unittest import mock

import numpy as np
from ok import TaskDisabledException

from tests.ba_case import ANDROID_FRAMES
from tests.ba_case import ANDROID_NOTICE_X
from tests.ba_case import BATestCase
from tests.ba_case import frames
from src.tasks.BaseBATask import SETTLE
from src.tasks.BaseBATask import BaseBATask
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.battle import MENU_SKIP
from src.tasks.battle import SKIP_CONFIRM
from src.tasks.bounty import BountyPart
from src.tasks.event import CONCLUDED_BOX
from src.tasks.event import EventPart
from src.tasks.event import REMAINING_BOX
from src.tasks.event import visit_events
from src.tasks.mission import MissionPart
from src.tasks.pages import BACK
from src.tasks.pages import CAMPAIGN
from src.tasks.tactical import TacticalPart
from src.tasks.pages import ENTRY
from src.tasks.pages import EVENT
from src.tasks.pages import FAQ
from src.tasks.pages import HOME

# Stands in for `RETRY_AFTER` so the retry tests take a fraction of a second.
SHORT_RETRY = 0.2
# Seconds before a re-click in the fade test, between how long its lobby and its fade hold.
FADE_RETRY = 1.0
# Seconds the settle test's game ignores input on a new page. Under `SETTLE`, as the real lobby's ~0.7s is.
GAME_SETTLE = 0.5


class TestNavigation(BATestCase):
    task_class = BaseBATask

    def test_go_lobby_from_subpage_uses_home(self):
        sent = self.record_inputs()
        self.show("mailbox_empty", "lobby")
        self.task.go_lobby()
        self.assertEqual(sent, [HOME])

    def test_go_lobby_closes_the_help_slides_then_leaves_the_page_under_them(self):
        sent = self.record_inputs()
        self.show_per_input(sent, "run1208/faq", "bounty/android/02_location_select", "lobby")
        self.task.go_lobby()
        self.assertEqual(sent, [POPUP_ACTIONS[FAQ], HOME])

    def test_go_lobby_clicks_a_popup_icon_away(self):
        sent = self.record_inputs()
        # Esc on the idle lobby would open Quit?, so its restore button has to be clicked. The Android Notice X is far from the Steam one.
        for popup, lobby, point in [
            ("lobby_idle", "lobby", (0.959, 0.047)),
            (f"{ANDROID_FRAMES}/notice", f"{ANDROID_FRAMES}/lobby", ANDROID_NOTICE_X),
        ]:
            with self.subTest(popup=popup):
                sent.clear()
                self.task.lobby_seen = False
                self.show(popup, lobby)
                self.task.go_lobby()
                self.assert_clicks(sent, [point])

    def test_go_lobby_closes_a_social_menu_left_open(self):
        # The lobby still matches through the menu, so a menu left up would pass as the lobby or stall a wait for it.
        sent = self.record_inputs()
        self.show_per_input(sent, "club/pc/w02", "club/pc/w01")
        self.task.go_lobby()
        self.assertEqual(sent, ["esc"])

    def test_go_lobby_skips_a_story_playing(self):
        # Home's spot is the story's Menu, so pressing it only opens and shuts the menu. A failed part can leave the menu open.
        sent = self.record_inputs()
        self.show_per_input(sent, "event/android/intro/05_menu_open", "event/android/story/s42_post_skip_dialog", "event/android/02_event", "lobby")
        self.task.go_lobby()
        self.assert_clicks(sent, [MENU_SKIP, SKIP_CONFIRM, HOME])

    def test_dropped_click_is_retried_after_hold(self):
        sent = self.record_inputs()
        # The first click is dropped, so the lobby holds until the second. Played per input, since each probed frame takes ~0.1s.
        self.show_per_input(sent, "lobby", "lobby", "tasks")
        with mock.patch("src.tasks.BaseBATask.RETRY_AFTER", SHORT_RETRY):
            self.task.go("tasks")
        self.assertEqual(sent, [ENTRY["tasks"], ENTRY["tasks"]])

    def test_no_retry_during_fade(self):
        sent = self.record_inputs()
        # The lobby holds well under the retry and the fade well over it, so slow probes cannot blur the two. Each probed frame takes ~0.1s.
        self.show_timed(("lobby", 0.15), ("attendance", 1.5), ("tasks", 1))
        with mock.patch("src.tasks.BaseBATask.RETRY_AFTER", FADE_RETRY):
            self.task.go("tasks")
        self.assertEqual(sent, [ENTRY["tasks"]])

    def test_new_page_settles_before_its_click(self):
        sent = self.record_inputs()
        self.show_settling(sent, GAME_SETTLE, "mailbox_empty", "lobby", "tasks")
        # The harness turns the hold off, so this test puts the real one back.
        with mock.patch("src.tasks.BaseBATask.SETTLE", SETTLE):
            self.task.go("tasks")
        self.assertEqual(sent, [HOME, ENTRY["tasks"]])

    def test_scroll_list_refuses_another_full_screen_window(self):
        # SetCursorPos fails over another full-screen game, and the drag would land in that game instead.
        with mock.patch.object(self.task, "is_adb", return_value=False), mock.patch("src.tasks.BaseBATask.foreign_full_screen", return_value=True), self.assertRaises(RuntimeError):
            self.task.scroll_list((0.72, 0.80), (0.72, 0.45))

    def test_a_stop_mid_drag_releases_the_button_and_still_stops(self):
        # The Steam drag holds the player's real left button. `operate` logs and swallows what its function raises, as ok-script's does.
        def swallow(fun):
            try:
                return fun()
            except Exception:
                return None

        hands = mock.MagicMock()
        hands.operate.side_effect = swallow
        with mock.patch.object(self.task, "is_adb", return_value=False), mock.patch("src.tasks.BaseBATask.foreign_full_screen", return_value=False), \
                mock.patch.object(type(self.task.executor), "interaction", new_callable=mock.PropertyMock, return_value=hands), \
                mock.patch.object(self.task, "next_frame", side_effect=TaskDisabledException()), self.assertRaises(TaskDisabledException):
            self.task.scroll_list((0.72, 0.80), (0.72, 0.45))
        hands.do_mouse_up.assert_called_once()

    def test_a_campaign_part_goes_back_to_campaign_and_not_home(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("bounty/android", "12_stage_list_after", "02_location_select", "01_campaign"))
        for part in (BountyPart(), TacticalPart(), MissionPart(), EventPart()):
            self.assertTrue(part.can_start_here(self.task), part.name)
        self.task.go(CAMPAIGN)
        self.assert_clicks(sent, [BACK, BACK])

    def test_back_from_event_may_land_on_the_lobby(self):
        # As it did on Steam after the Story's battles.
        sent = self.record_inputs()
        self.show_per_input(sent, "event/android/02_event", "event/pc/lobby_after_event_back", "event/android/01_campaign")
        self.task.go(CAMPAIGN)
        self.assert_clicks(sent, [BACK, ENTRY[CAMPAIGN]])

    def test_the_event_banner_is_tapped_before_it_turns_and_a_closed_event_is_passed_over(self):
        # The banner starts over whenever Campaign opens: the first event for 4 s, then the next every 3 s. A tap opens the one showing.
        for live, opens in [(0, [0]), (1, [0, 1])]:
            clock, arrived, opened = [100.0], [100.0], []

            def showing() -> int:
                """Say which of the two events the banner is on.

                Returns:
                    0 or 1.
                """
                since = clock[0] - arrived[0]
                return 0 if since < 4 else (1 + int((since - 4) // 3)) % 2

            def read(box: tuple[float, float, float, float]) -> list[str]:
                """Read the days left on Campaign, and on an event its schedule or that it has concluded.

                Args:
                    box: The region `visit_events` reads.

                Returns:
                    The text there.
                """
                if box == REMAINING_BOX:
                    return ["3 day(s) remaining"]
                if box == CONCLUDED_BOX:
                    return [] if opened[-1] == live else ["Event Period concluded."]
                return [f"Schedule: {opened[-1]}"]

            with self.subTest(live=live), mock.patch("src.tasks.event.time.time", lambda: clock[0]), \
                    mock.patch("src.tasks.event.banner_patch", lambda task: np.full((2, 2, 3), 100 * showing())), \
                    mock.patch.object(self.task, "read_texts", read), \
                    mock.patch.object(self.task, "next_frame", lambda: clock.__setitem__(0, clock[0] + 0.5)), \
                    mock.patch.object(self.task, "click_through", lambda *args: opened.append(showing()) or EVENT), \
                    mock.patch.object(self.task, "go", lambda *args, **kwargs: arrived.__setitem__(0, clock[0])):
                self.assertTrue(visit_events(self.task, lambda task: True))
                self.assertEqual(opened, opens)


if __name__ == "__main__":
    unittest.main()
