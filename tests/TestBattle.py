"""Checks the battle helper on saved Android frames: speed and AUTO by colour, the battle pages, and the chain back to the Event page.

The frames are git-ignored under `captures/event/android/`, from one Event Quest battle, so a machine without them skips these tests.
"""

import unittest
from unittest import mock

from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import load_frame
from src.tasks.battle import AUTO
from src.tasks.battle import BONUS_CONFIRM
from src.tasks.battle import DONE_CONFIRM
from src.tasks.battle import MOBILIZE
from src.tasks.battle import QUICK
from src.tasks.battle import QUICK_AUTO
from src.tasks.battle import QUICK_CONFIRM
from src.tasks.battle import REWARD_CONFIRM
from src.tasks.battle import SKIP
from src.tasks.battle import SPEED
from src.tasks.battle import START_MISSION
from src.tasks.battle import auto_on
from src.tasks.battle import fight
from src.tasks.battle import set_battle
from src.tasks.battle import speed_level
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.pages import BATTLE
from src.tasks.pages import BATTLE_DONE
from src.tasks.pages import EVENT
from src.tasks.pages import EVENT_BONUS
from src.tasks.pages import FORMATION
from src.tasks.pages import QUICK_FORMATION
from src.tasks.pages import REWARD
from src.tasks.pages import REWARD_SKIP

# Where the Event frames are, under `captures/`.
E = "event/android"
# Mission Info to the battle HUD, one frame per input. The loading screen between Mobilize and the HUD is left out, since it ends on its own.
TO_BATTLE = ["info_q01", "10_formation", "11_quick_formation", "12_quick_auto", "13_formation_set", "16_battle_hud"]
# Battle Complete back to the Event page, one frame per input.
AFTER = ["22_battle_complete", "23_event_bonus", "24_reward_anim", "25_reward_acquired", "26_back_on_event"]


class TestBattle(BATestCase):
    task_class = DailyRunTask

    def test_speed_and_auto_read_by_colour(self):
        # The game remembers the last battle's speed and AUTO, so only the colours say what they are now.
        for name, level, on in [("16_battle_hud", 3, True), ("17_speed_x1", 1, True), ("18_speed_x2", 2, True), ("19_speed_x3", 3, True),
                                ("20_auto_off", 3, False), ("21_auto_on", 3, True)]:
            for size in (None, SMALL):
                with self.subTest(name, size=size):
                    self.show(load_frame(f"{E}/{name}", size))
                    self.assertEqual(speed_level(self.task), level)
                    self.assertEqual(auto_on(self.task), on)

    def test_battle_pages_probe(self):
        for name, page in [("10_formation", FORMATION), ("11_quick_formation", QUICK_FORMATION), ("16_battle_hud", BATTLE),
                           ("22_battle_complete", BATTLE_DONE), ("23_event_bonus", EVENT_BONUS), ("24_reward_anim", REWARD_SKIP),
                           ("25_reward_acquired", REWARD), ("26_back_on_event", EVENT)]:
            with self.subTest(name):
                self.show(f"{E}/{name}")
                self.assertEqual(self.task.current_page(), page)

    def test_set_battle_presses_only_what_is_off(self):
        for shown, clicks in [(["19_speed_x3"], []), (["17_speed_x1", "18_speed_x2", "19_speed_x3"], [SPEED, SPEED]),
                              (["20_auto_off", "21_auto_on"], [AUTO])]:
            with self.subTest(shown[0]):
                sent = self.record_inputs()
                self.show_per_input(sent, *[f"{E}/{name}" for name in shown])
                set_battle(self.task)
                self.assert_clicks(sent, clicks)

    def test_fight_runs_the_chain_back_to_the_event_page(self):
        # No speed or AUTO press, since both came up set. No click at the reward popup's own (0.5, 0.878), between Go to Lobby and Confirm.
        # The battle ends with no input, so the frames move on to Battle Complete once the real `set_battle` has looked at the HUD.
        sent = self.record_inputs()
        self.show_per_input(sent, *[f"{E}/{name}" for name in TO_BATTLE])

        def set_then_finish(task):
            """Run the real `set_battle`, then end the battle. Five inputs were sent by then, so `AFTER` starts at index 5.

            Args:
                task: The running task, from `fight`.
            """
            set_battle(task)
            self.show_per_input(sent, *[f"{E}/{name}" for name in [AFTER[0]] * len(sent) + AFTER])

        with mock.patch("src.tasks.battle.set_battle", side_effect=set_then_finish):
            fight(self.task, EVENT)
        self.assert_clicks(sent, [START_MISSION, QUICK, QUICK_AUTO, QUICK_CONFIRM, MOBILIZE, DONE_CONFIRM, BONUS_CONFIRM, SKIP, REWARD_CONFIRM])

    def test_a_battle_that_never_completes_fails(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *[f"{E}/{name}" for name in TO_BATTLE])
        with mock.patch("src.tasks.battle.BATTLE_TIMEOUT", 1), self.assertRaisesRegex(RuntimeError, "battle did not finish"):
            fight(self.task, EVENT)


if __name__ == "__main__":
    unittest.main()
