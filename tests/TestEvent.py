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
from src.tasks.battle import MENU
from src.tasks.battle import MENU_SKIP
from src.tasks.battle import SKIP_CONFIRM
from src.tasks.pages import BACK
from src.tasks.event import BANNER
from src.tasks.event import ENTER_EPISODE
from src.tasks.event import EPISODE_CLOSE
from src.tasks.event import EPISODE_TAG_BOX
from src.tasks.event import INFO_LEFT
from src.tasks.event import INFO_RIGHT
from src.tasks.event import QUEST_TAB
from src.tasks.event import REMAINING_BOX
from src.tasks.event import STORY_TAB
from src.tasks.event import EventPart
from src.tasks.event import StoryRow
from src.tasks.event import affordable
from src.tasks.event import ap_tag
from src.tasks.event import clear_event_story
from src.tasks.event import has_quest
from src.tasks.event import next_row
from src.tasks.event import open_quest_event
from src.tasks.event import open_toward
from src.tasks.event import play_row
from src.tasks.event import quest_shown
from src.tasks.event import quest_tab_open
from src.tasks.event import schedule
from src.tasks.event import story_tab
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.pages import EVENT
from src.tasks.pages import REWARD
from src.tasks.parts import Result
from src.tasks.sweep import AP_BOX
from src.tasks.sweep import NOTICE_CONFIRM
from src.tasks.sweep import SHORT
from src.tasks.sweep import owned

# Where the Event frames are, under `captures/`, and the Story frames from an archived event.
E = "event/android"
S = "event/android/story"
# Mission Info on each Quest stage, 01 to 12.
INFO = [f"info_q{n:02}" for n in range(1, 11)] + ["07_info_q11", "06_info_q12"]
# Each row's Enter on the Quest tab as captured, scrolled to the bottom: rows 08 to 12.
ENTER = {8: (0.882, 0.238), 11: (0.882, 0.713), 12: (0.882, 0.873)}
# Row 03's Enter on s47, and row 02's on s20, each the top open row.
ENTER_03 = (0.882, 0.538)
ENTER_02 = (0.882, 0.266)
# Bounty's Sweep Complete screens, the same on every AP and ticket sweep: after Notice Confirm, then its Skip.
SWEEP_DONE = frames("bounty/android", "07_after_confirm_6", "08_skip_shown")


class TestEvent(BATestCase):
    task_class = DailyRunTask

    def run_part(self, stage: str, runs: int = 0, story: bool = False) -> Result:
        """Run the part as if the lobby trip were done, with the player's settings.

        Args:
            stage: The "Event Quest Stage" value for this test, "Off" or a stage number.
            runs: The "Event Quest Runs" value, 0 unless the test caps the runs.
            story: The "Event Story" value, off unless the test plays the Story.

        Returns:
            What the part returned.
        """
        config = {"Event Story": story, "Event Quest Stage": stage, "Event Quest Runs": runs, "Event Quest Clearing": True}
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "part_config", return_value=config):
            return EventPart().run(self.task)

    def run_on_info(self, stage: str, runs: int, shown: list[int], stars: list[int], can_afford: bool = True) -> dict:
        """Run the part with Mission Info's reads and the battle and sweep helpers mocked, from the event's Quest tab.

        Args:
            stage: The "Event Quest Stage" value for this test.
            runs: The "Event Quest Runs" value.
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

    def test_an_uncleared_quest_is_not_stepped_past(self):
        # Quest 1 uncleared, so 2 is locked and Mission Info has no arrows.
        sent = self.record_inputs()
        self.show_per_input(sent, "event/pc/quest_tab_top", "event/pc/quest_01_info")
        self.assertEqual(open_toward(self.task, 5), 1)
        self.assertEqual(len(sent), 1)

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

    def test_a_concluded_event_is_passed_over(self):
        # Its banner still says "day(s) remaining" and its page still has a Quest tab, so only the page's own words give it away.
        sent = self.record_inputs()
        moved = blank(f"{E}/01_campaign", (0.0, 0.18, 0.20, 0.30))
        self.show_per_input(sent, f"{E}/01_campaign", "event/pc/concluded", moved, f"{E}/02_event")
        self.assertTrue(open_quest_event(self.task))
        self.assert_clicks(sent, [BANNER, BACK, BANNER])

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
        # On s47 rows 01 and 02 are played and have lost their tag, so 03 is next.
        for name, number, enter in [("s11_dt_list", "01", ENTER_02), ("s20_list_after", "02", ENTER_02), ("s47_list_cleared", "03", ENTER_03)]:
            with self.subTest(name):
                self.show(f"{S}/{name}")
                row = next_row(self.task)
                self.assertEqual(row.number, number)
                self.assertAlmostEqual(row.enter[0], enter[0], delta=0.02)
                self.assertAlmostEqual(row.enter[1], enter[1], delta=0.02)

    def test_a_locked_next_row_has_no_enter(self):
        self.show(f"{S}/s45_back")
        self.assertEqual(next_row(self.task), StoryRow("03", None))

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

    def test_play_row_skips_an_episode(self):
        # The skip lands on the first-time rewards. A tap while they animate in is ignored, so they are tapped until gone.
        sent = self.record_inputs()
        shown = ["s47_list_cleared", "s12_episode_info", "s15_story", "s16_menu", "s17_skip_dialog", "s19_reward", "s19_reward", "s46_back_b"]
        self.show_per_input(sent, *[f"{S}/{name}" for name in shown])
        with mock.patch("src.tasks.event.owned", return_value=193):
            self.assertTrue(play_row(self.task, ENTER_03))
        self.assert_clicks(sent, [ENTER_03, ENTER_EPISODE, MENU, MENU_SKIP, SKIP_CONFIRM] + [POPUP_ACTIONS[REWARD]] * 2)

    def test_play_row_fights_a_battle(self):
        sent = self.record_inputs()
        self.show_per_input(sent, f"{S}/s20_list_after", f"{S}/s25_battle_info")
        with mock.patch("src.tasks.event.affordable", return_value=True), mock.patch("src.tasks.event.fight") as fight:
            self.assertTrue(play_row(self.task, ENTER_02))
        fight.assert_called_once_with(self.task, EVENT, preset_ok=True)

    def test_play_row_short_on_ap_closes(self):
        for name, info, close in [("episode", "s12_episode_info", EPISODE_CLOSE), ("battle", "s25_battle_info", SHORT.close_x)]:
            with self.subTest(name):
                sent = self.record_inputs()
                self.show_per_input(sent, f"{S}/s47_list_cleared", f"{S}/{info}", f"{S}/s47_list_cleared")
                with mock.patch("src.tasks.event.affordable", return_value=False), mock.patch("src.tasks.event.fight") as fight:
                    self.assertFalse(play_row(self.task, ENTER_03))
                self.assert_clicks(sent, [ENTER_03, close])
                fight.assert_not_called()

    def run_story(self, rows: list, can_play: bool = True) -> dict:
        """Run `clear_event_story` with the list reads and `play_row` mocked.

        Args:
            rows: What each `next_row` call returns, in order.
            can_play: What `play_row` returns, False when the AP is short.

        Returns:
            The mocks by name, with "result" holding the count or the error raised.
        """
        mocks = {"play_row": mock.Mock(return_value=can_play), "log_info": mock.Mock()}
        with mock.patch.multiple("src.tasks.event", story_tab=mock.Mock(), next_row=mock.Mock(side_effect=rows), play_row=mocks["play_row"], UNLOCK_WAIT=0), \
                mock.patch.object(self.task, "log_info", mocks["log_info"]):
            try:
                mocks["result"] = clear_event_story(self.task)
            except RuntimeError as err:
                mocks["result"] = err
        return mocks

    def test_clear_event_story_stops(self):
        first, second = StoryRow("01", ENTER_02), StoryRow("02", ENTER_02)
        for case, rows, can_play, count, line in [("all played", [first, second, None], True, 2, "Event: Story all cleared"),
                                                  ("locked", [StoryRow("03", None)], True, 0, "Event: next Story entry is locked"),
                                                  ("number unread", [StoryRow("", ENTER_02)], True, 0, "Event: could not read the next Story row"),
                                                  ("short on AP", [first], False, 0, "Event: not enough AP for the Story")]:
            with self.subTest(case):
                mocks = self.run_story(rows, can_play)
                self.assertEqual(mocks["result"], count)
                mocks["log_info"].assert_called_with(line)

    def test_a_row_that_stays_next_raises(self):
        # The skip did not register, so the same row is next again. Playing it again would spend AP on it forever.
        row = StoryRow("01", ENTER_02)
        mocks = self.run_story([row, row])
        self.assertEqual(str(mocks["result"]), "Story 01 did not clear")
        self.assertEqual(mocks["play_row"].call_count, 1)

    def test_a_row_a_battle_just_unlocked_is_waited_for(self):
        # Back from a Story battle, row 03 keeps its padlock on s45 and opens on s46 2.5 s later. A row locked for good still stops the pass.
        for case, shown, played in [("opens", [(f"{S}/s45_back", 0.3), (f"{S}/s46_back_b", 1)], True), ("stays locked", [(f"{S}/s45_back", 1)], False)]:
            with self.subTest(case):
                self.show_timed(*shown)
                can_play = mock.Mock(return_value=False)
                with mock.patch.multiple("src.tasks.event", story_tab=mock.Mock(), play_row=can_play, UNLOCK_WAIT=1), mock.patch.object(self.task, "log_info"):
                    clear_event_story(self.task)
                self.assertEqual(can_play.called, played)
                if played:
                    self.assertAlmostEqual(can_play.call_args.args[1][1], ENTER_02[1], delta=0.02)

    def test_story_runs_before_quest(self):
        # Story clears unlock Quest stages, so it runs first, and the Quest runs on that same visit without leaving the event.
        for case, story, stage, played, result, order in [("story only", True, "Off", 2, Result.DONE, ["story"]),
                                                          ("story with nothing to play", True, "Off", 0, Result.SKIPPED, ["story"]),
                                                          ("both", True, "12", 1, Result.DONE, ["story", "tab", "quest"]),
                                                          ("quest only", False, "12", 0, Result.SKIPPED, ["open", "quest"])]:
            with self.subTest(case):
                calls = mock.Mock()
                calls.story.return_value = played
                calls.quest.return_value = Result.SKIPPED
                calls.visit.side_effect = lambda task, visit: visit(task)
                with mock.patch.multiple("src.tasks.event", clear_event_story=calls.story, open_quest_tab=calls.tab, open_quest_event=calls.open,
                                         visit_events=calls.visit), mock.patch.object(EventPart, "run_quest", calls.quest), mock.patch.object(self.task, "log_info"):
                    self.assertEqual(self.run_part(stage, story=story), result)
                self.assertEqual([name for name, _, _ in calls.mock_calls if name in ("story", "tab", "open", "quest")], order)

    def test_a_quest_opens_from_its_row_or_the_lowest_row_shown(self):
        # Rows 01-07 are scrolled off, so 3 starts on row 08 and steps left. Row 12 shows, so 12 opens from it.
        for pick, shown, clicks in [(3, [f"info_q{n:02}" for n in range(8, 2, -1)], [ENTER[8]] + [INFO_LEFT] * 5), (12, ["06_info_q12"], [ENTER[12]])]:
            with self.subTest(pick=pick):
                sent = self.record_inputs()
                self.show_per_input(sent, f"{E}/05_quest_tab", *[f"{E}/{name}" for name in shown])
                self.assertEqual(open_toward(self.task, pick), pick)
                self.assert_clicks(sent, clicks)

    def test_a_quest_a_fight_just_unlocked_is_waited_for(self):
        # Back from Quest 02 the list has scrolled to 03, which is the only row to open and still shows its padlock.
        self.show_timed(("event/pc/quest_unlocking", 0.5), ("event/pc/quest_unlocked_scrolled", 1))
        with mock.patch.object(self.task, "click_through", side_effect=TimeoutError) as click, self.assertRaises(RuntimeError):
            open_toward(self.task, 3)
        click.assert_called_once()

    def test_the_walk_stops_where_the_right_arrow_cannot_pass(self):
        # Row 12 is locked, so its "Enter" does not read, and the right arrow does not move off 11, so the walk ends there.
        sent = self.record_inputs()
        self.show_per_input(sent, blank(f"{E}/05_quest_tab", (0.84, 0.84, 0.93, 0.91)), f"{E}/07_info_q11")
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
                    mocks["sweep"].assert_called_once_with(self.task, "AP", limit, any_amount=True, closes_to=EVENT, cost=20)

    def test_a_stage_on_the_way_is_fought_first(self):
        # Quest 10 has no stars, so it blocks the arrows. Fighting it is not a run of the pick.
        mocks = self.run_on_info("12", 3, [10, 12], [0, 3])
        self.assertEqual(mocks["result"], Result.DONE)
        mocks["fight"].assert_called_once_with(self.task, EVENT)
        mocks["sweep"].assert_called_once_with(self.task, "AP", 3, any_amount=True, closes_to=EVENT, cost=20)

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
