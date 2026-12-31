"""Checks the Tactical Challenge part on saved Android frames: the claims, the Standby wait, one fight, and the ticket count.

The frames are git-ignored under `captures/tactical_challenge/android/`, so a machine without them skips these tests.
"""

import contextlib
import unittest
from unittest import mock

from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.battle import MOBILIZE
from src.tasks.claims import Claims
from src.tasks.claims import press_lit
from src.tasks.pages import FULL
from src.tasks.pages import REWARD
from src.tasks.pages import TACTICAL
from src.tasks.pages import TC_RESULT
from src.tasks.parts import Result
from src.tasks.tactical import ATTACK
from src.tasks.tactical import BOTTOM_ROW
from src.tasks.tactical import CLAIMS
from src.tasks.tactical import DAILY_CLAIM
from src.tasks.tactical import RANK_CHANGED_CONFIRM
from src.tasks.tactical import SKIP_BATTLE
from src.tasks.tactical import TICKETS_BOX
from src.tasks.tactical import TIME_CLAIM
from src.tasks.tactical import TacticalPart
from src.tasks.tactical import fight_bottom
from src.tasks.tactical import skip_ticked
from src.tasks.tactical import wait_standby

# Where the frames are, under `captures/`.
FRAMES = "tactical_challenge/android"
# One fight's frames: the page after Standby, the opponent dialog, the formation, and the WIN result.
FIGHT = (f"{FRAMES}/t13_standby_done", f"{FRAMES}/t08_opponent", f"{FRAMES}/t09_formation", f"{FRAMES}/t10_after_mobilize_c")
# Covers the ticked Skip Battle box on t09.
TICK_AREA = (0.86, 0.82, 0.89, 0.85)


class TestTactical(BATestCase):
    task_class = DailyRunTask

    def test_only_lit_claims_are_pressed(self):
        # Time Reward is grey on t04. A press greys its button, as a claim does in the game, so a later pass finds it grey.
        real_lit = self.task.button_lit
        for name, pressed in [("t01_tc_entry", [TIME_CLAIM, DAILY_CLAIM]), ("t04_time_claimed", [DAILY_CLAIM])]:
            with self.subTest(name):
                self.show(f"{FRAMES}/{name}")
                done = []
                with mock.patch.object(self.task, "click_relative", side_effect=lambda *point: done.append(point)), \
                        mock.patch.object(self.task, "wait_any", return_value=REWARD), \
                        mock.patch.object(self.task, "button_lit", side_effect=lambda x, y: (x, y) not in done and real_lit(x, y)):
                    self.assertEqual(press_lit(self.task, TACTICAL, CLAIMS, "Tactical Challenge"), Claims(True, False))
                self.assertEqual(done, pressed)

    def test_refused_rewards_are_left_for_a_part_that_only_claims(self):
        # A live run at the AP limit had both claims refused and never went back, though Event spent the AP three minutes later.
        self.show(f"{FRAMES}/t01_tc_entry")
        self.task.after_ap = {}
        with self.patched_run(0), mock.patch("src.tasks.tactical.press_lit", press_lit), mock.patch.object(self.task, "click_relative"), \
                mock.patch.object(self.task, "wait_any", return_value=FULL):
            self.assertEqual(TacticalPart().run(self.task), Result.SKIPPED)
        retry, = self.task.after_ap.values()
        with self.patched_run(5, Claims(True, False)) as fight:
            self.assertEqual(retry.run(self.task), Result.DONE)
        fight.assert_not_called()

    def test_standby_wait_ends_when_the_countdown_does(self):
        with self.subTest("ends"):
            self.show_timed((f"{FRAMES}/t11_after_result", 0.5), (f"{FRAMES}/t13_standby_done", 1))
            wait_standby(self.task)
        with self.subTest("never ends"), mock.patch("src.tasks.tactical.STANDBY_TIMEOUT", 1):
            self.show(f"{FRAMES}/t11_after_result")
            self.assertRaises(TimeoutError, wait_standby, self.task)

    def test_a_lower_result_title_still_names_the_dialog(self):
        # No LOSE frame exists. Its Confirm sits higher, so its shorter dialog puts the title lower: move t10c's title down 0.10 to match.
        win = load_frame(FIGHT[3])
        height = win.shape[0]
        top, bottom, shift = int(0.17 * height), int(0.23 * height), int(0.10 * height)
        lose = blank(FIGHT[3], (0.40, 0.17, 0.60, 0.23))
        lose[top + shift:bottom + shift] = win[top:bottom]
        self.show(lose)
        self.assertEqual(self.task.current_page(), TC_RESULT)

    def test_skip_battle_tick_reads(self):
        # Steam draws the box further right than MuMu.
        for name, frame, ticked in [("ticked", f"{FRAMES}/t09_formation", True), ("unticked", blank(f"{FRAMES}/t09_formation", TICK_AREA), False),
                                    ("Steam ticked", "tactical_challenge/pc/formation_ticked", True), ("Steam unticked", "tactical_challenge/pc/formation_unticked", False)]:
            with self.subTest(name):
                self.show(frame)
                self.assertEqual(skip_ticked(self.task), ticked)

    def test_a_fight_clicks_through_to_the_result_and_back(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *FIGHT, f"{FRAMES}/t13_standby_done")
        fight_bottom(self.task)
        self.assert_clicks(sent, [BOTTOM_ROW, ATTACK, MOBILIZE, (0.501, 0.733)])

    def test_a_changed_rank_picks_another_opponent(self):
        # A live run clicked Mobilize under this Notice until it timed out, and the Notice then blocked Home.
        sent = self.record_inputs()
        self.show_per_input(sent, *FIGHT[:3], "tactical_challenge/pc/rank_changed", *FIGHT, f"{FRAMES}/t13_standby_done")
        fight_bottom(self.task)
        self.assert_clicks(sent, [BOTTOM_ROW, ATTACK, MOBILIZE, RANK_CHANGED_CONFIRM, BOTTOM_ROW, ATTACK, MOBILIZE, (0.501, 0.733)])

    def test_an_unticked_skip_battle_stops_before_mobilize(self):
        sent = self.record_inputs()
        unticked = blank(f"{FRAMES}/t09_formation", TICK_AREA)
        self.show_per_input(sent, *FIGHT[:2], unticked, unticked)
        self.assertRaises(RuntimeError, fight_bottom, self.task)
        self.assert_clicks(sent, [BOTTOM_ROW, ATTACK, SKIP_BATTLE])

    def test_a_tick_that_draws_late_is_waited_for_and_not_pressed_again(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *FIGHT[:3], FIGHT[2], FIGHT[3], f"{FRAMES}/t13_standby_done")
        with mock.patch("src.tasks.tactical.skip_ticked", side_effect=[False, False, True]):
            fight_bottom(self.task)
        self.assert_clicks(sent, [BOTTOM_ROW, ATTACK, SKIP_BATTLE, MOBILIZE, (0.501, 0.733)])

    def test_run_spends_the_set_tickets_it_owns(self):
        # t11 owns 4 tickets and t01 owns 5.
        for setting, name, fights in [(5, "t11_after_result", 4), (2, "t01_tc_entry", 2)]:
            with self.subTest(setting=setting, name=name):
                self.show(f"{FRAMES}/{name}")
                with self.patched_run(setting) as fight:
                    self.assertEqual(TacticalPart().run(self.task), Result.DONE)
                self.assertEqual(fight.call_count, fights)
        with self.subTest("tickets unread"):
            self.show(blank(f"{FRAMES}/t01_tc_entry", TICKETS_BOX))
            with self.patched_run(5):
                self.assertRaises(RuntimeError, TacticalPart().run, self.task)

    @contextlib.contextmanager
    def patched_run(self, setting: int, claims: Claims = Claims(False, False)):
        """Stub the part's navigation, claims and fights, so only its ticket count runs for real.

        Args:
            setting: The "Tactical Challenge Tickets" value the part reads.
            claims: What pressing the claim buttons gives.

        Yields:
            The `fight_bottom` mock, to count the fights.
        """
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "click_through"), mock.patch.object(self.task, "badge_shown", return_value=True), \
                mock.patch.object(self.task, "part_config", return_value={"Tactical Challenge Tickets": setting}), \
                mock.patch("src.tasks.tactical.press_lit", return_value=claims), mock.patch("src.tasks.tactical.fight_bottom") as fight:
            yield fight


if __name__ == "__main__":
    unittest.main()
