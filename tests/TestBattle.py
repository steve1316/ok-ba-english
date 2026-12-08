"""Checks the battle helper on saved Android frames: speed and AUTO by colour, the battle pages, the chain back to the Event page, and story skips.

The frames are git-ignored under `captures/event/android/`, from one Event Quest battle and one Story battle, so a machine without them skips
these tests.
"""

import unittest
from unittest import mock

from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import load_frame
from src.tasks.battle import AUTO
from src.tasks.battle import BONUS_CONFIRM
from src.tasks.battle import DONE_CONFIRM
from src.tasks.battle import MENU
from src.tasks.battle import MENU_SKIP
from src.tasks.battle import MOBILIZE
from src.tasks.battle import QUICK
from src.tasks.battle import QUICK_AUTO
from src.tasks.battle import QUICK_CONFIRM
from src.tasks.battle import REWARD_CONFIRM
from src.tasks.battle import SKIP
from src.tasks.battle import SKIP_CONFIRM
from src.tasks.battle import SPEED
from src.tasks.battle import START_MISSION
from src.tasks.battle import auto_on
from src.tasks.battle import fight
from src.tasks.battle import menu_open
from src.tasks.battle import set_battle
from src.tasks.battle import skip_story
from src.tasks.battle import speed_level
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.pages import BATTLE
from src.tasks.pages import BATTLE_DONE
from src.tasks.pages import EPISODE_INFO
from src.tasks.pages import EVENT
from src.tasks.pages import EVENT_BONUS
from src.tasks.pages import MISSION_RESULT
from src.tasks.pages import FORMATION
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import QUICK_FORMATION
from src.tasks.pages import REWARD
from src.tasks.pages import REWARD_SKIP
from src.tasks.pages import STORY
from src.tasks.pages import STORY_SKIP

# Where the Event frames are, under `captures/`.
E = "event/android"
# Mission Info to the battle HUD, one frame per input. The loading screen between Mobilize and the HUD is left out, since it ends on its own.
TO_BATTLE = ["info_q01", "10_formation", "11_quick_formation", "12_quick_auto", "13_formation_set", "16_battle_hud"]
# Battle Complete back to the Event page, one frame per input.
AFTER = ["22_battle_complete", "23_event_bonus", "24_reward_anim", "25_reward_acquired", "26_back_on_event"]
# Where the Event Story frames are, under `captures/`.
S = "event/android/story"
# A Story battle from Mission Info to its HUD, one frame per input: a story plays first, with its menu already open.
STORY_TO_BATTLE = ["s25_battle_info", "s30_b_menu", "s31_b_skip_dialog", "s32_b_after_skip", "s34_quick", "s35_quick_auto", "s36_formation_set",
                   "s38_battle_1"]
# Battle Complete back to the Event page: a story plays after Battle Complete, and there is no event bonus panel.
STORY_AFTER = ["s38_battle_6", "s40_after_done_b", "s41_post_menu", "s42_post_skip_dialog", "s43_post_after", "s44_post_next", "s46_back_b"]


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

    def test_mission_result_is_read_over_battle_complete(self):
        self.show("event/pc/mission_result")
        self.assertEqual(self.task.current_page(), MISSION_RESULT)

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

    def test_a_preset_team_is_mobilized_only_where_one_is_allowed(self):
        # Quick Formation does nothing on an Event Story battle with a preset team. Anywhere else a dialog that never opens must not start a fight.
        frames = [f"{E}/info_q01", "run1208/preset_formation", "run1208/preset_formation", f"{E}/16_battle_hud"]
        for preset_ok, error, clicks in [(True, "reached the battle", [START_MISSION, QUICK, MOBILIZE]), (False, "waited", [START_MISSION, QUICK])]:
            with self.subTest(preset_ok=preset_ok):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames)
                with mock.patch("src.tasks.battle.QUICK_TIMEOUT", 1), mock.patch("src.tasks.BaseBATask.RETRY_AFTER", 30), \
                        mock.patch("src.tasks.battle.set_battle", side_effect=RuntimeError("reached the battle")), \
                        self.assertRaisesRegex((RuntimeError, TimeoutError), error):
                    fight(self.task, EVENT, preset_ok=preset_ok)
                self.assert_clicks(sent, clicks)

    def test_story_pages_probe(self):
        for name, page in [("s12_episode_info", EPISODE_INFO), ("s15_story", STORY), ("s17_skip_dialog", STORY_SKIP), ("s25_battle_info", MISSION_INFO),
                           ("s32_b_after_skip", FORMATION), ("s33_b_next", FORMATION), ("s43_post_after", REWARD_SKIP), ("s44_post_next", REWARD),
                           ("s19_reward", REWARD), ("s47_list_cleared", EVENT)]:
            with self.subTest(name):
                self.show(f"{S}/{name}")
                self.assertEqual(self.task.current_page(), page)

    def test_menu_open_reads_by_colour(self):
        for name, opened in [("s15_story", False), ("s16_menu", True), ("s30_b_menu", True), ("s40_after_done_b", False), ("s41_post_menu", True)]:
            for size in (None, SMALL):
                with self.subTest(name, size=size):
                    self.show(load_frame(f"{S}/{name}", size))
                    self.assertEqual(menu_open(self.task), opened)

    def test_skip_story(self):
        # An open menu is not pressed again, since Menu closes it.
        for shown, clicks in [(["s15_story", "s16_menu"], [MENU, MENU_SKIP, SKIP_CONFIRM]), (["s16_menu"], [MENU_SKIP, SKIP_CONFIRM])]:
            with self.subTest(shown[0]):
                sent = self.record_inputs()
                self.show_per_input(sent, *[f"{S}/{name}" for name in shown + ["s17_skip_dialog", "s32_b_after_skip"]])
                self.assertEqual(skip_story(self.task, {FORMATION}), FORMATION)
                self.assert_clicks(sent, clicks)

    def test_fight_skips_the_stories_before_and_after(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *[f"{S}/{name}" for name in STORY_TO_BATTLE])

        def set_then_finish(task):
            """Run the real `set_battle`, then end the battle on Battle Complete.

            Args:
                task: The running task, from `fight`.
            """
            set_battle(task)
            self.show_per_input(sent, *[f"{S}/{name}" for name in [STORY_AFTER[0]] * len(sent) + STORY_AFTER])

        with mock.patch("src.tasks.battle.set_battle", side_effect=set_then_finish):
            fight(self.task, EVENT)
        self.assert_clicks(sent, [START_MISSION, MENU_SKIP, SKIP_CONFIRM, QUICK, QUICK_AUTO, QUICK_CONFIRM, MOBILIZE, DONE_CONFIRM, MENU, MENU_SKIP,
                                  SKIP_CONFIRM, SKIP, REWARD_CONFIRM])


if __name__ == "__main__":
    unittest.main()
