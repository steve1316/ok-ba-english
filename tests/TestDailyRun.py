"""Checks the Daily Run runner: listed parts run in order, one failure does not end the run, and a dangerous popup does.

The parts are fakes, so these tests pin the runner alone. The single-part tasks are checked here too, against the real `PARTS`.
"""

import re
import time
import unittest
from unittest import mock

from ok import TaskDisabledException

from tests.ba_case import BATestCase
from src.config import config
from src.fixes.task_icons import game_art
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.DailyRunTask import PARTS
from src.tasks.DailyRunTask import RUN_ORDER
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.DailyRunTask import run_order
from src.tasks.parts import OFF
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.single_parts import RunMail
from src.tasks.single_parts import SinglePartTask
from src.tasks.start_game import StartGamePart


class FakePart(Part):
    """A part that records each run and then returns `result`, or raises it when it is an exception."""

    def __init__(self, name: str, result: Result | Exception, ran: list, entry: str = "", settings: tuple[Setting, ...] = ()):
        """Set up the fake.

        Args:
            name: Part name.
            result: What `run` returns, or the exception it raises.
            ran: Shared list each run appends `name` to.
            entry: The Run Order entry it shares with other parts, or empty to be its own.
            settings: The part's own settings, which Daily Run shows in a section named after it.
        """
        self.name = name
        self.result = result
        self.ran = ran
        self.entry = entry
        self.entry_switch = entry
        self.settings = settings

    def run(self, task) -> Result:
        """Record the run and return the set result.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            `result`.
        """
        self.ran.append(self.name)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class TestDailyRun(BATestCase):
    task_class = DailyRunTask

    def setUp(self):
        self.ran = []
        # S stands in for Start Game, which always leads and is never in the run order. C1 and C2 share the entry C, as the Cafe's parts do.
        self.task.parts = [FakePart(name, result, self.ran, entry) for name, result, entry in
                           [("S", Result.SKIPPED, ""), ("A", Result.DONE, ""), ("B", RuntimeError("B broke"), ""), ("C1", Result.SKIPPED, "C"),
                            ("C2", Result.DONE, "C")]]
        # The task and its config outlive each test, so a saved order or switch would leak into the next one.
        self.task.config.update({RUN_ORDER: ["A", "B", "C"], "C": True})
        patcher = mock.patch.object(self.task, "go_lobby")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_runs_parts_in_order_and_continues_after_failure(self):
        self.task.run()
        self.assertEqual(self.ran, ["S", "A", "B", "C1", "C2"])
        self.assertEqual(self.task.results, [("S", Result.SKIPPED), ("A", Result.DONE), ("B", Result.FAILED), ("C1", Result.SKIPPED), ("C2", Result.DONE)])

    def test_a_failed_part_and_the_run_end_go_to_the_lobby(self):
        # A failed part can leave anything up. A live run left a Notice whose dim made the Cash Shop pass for the Shop. The run ends on the lobby.
        for part in self.task.parts:
            part.can_start_here = lambda task: True
        with mock.patch.object(self.task, "go_lobby", side_effect=lambda: self.ran.append("lobby")):
            self.task.run()
        self.assertEqual(self.ran, ["S", "A", "B", "lobby", "C1", "C2", "lobby"])

    def test_only_listed_and_switched_on_entries_run(self):
        for switched, expected in [(True, ["S", "C1", "C2", "A"]), (False, ["S", "A"])]:
            with self.subTest(switched=switched):
                self.ran.clear()
                self.task.config.update({RUN_ORDER: ["C", "A"], "C": switched})
                self.task.run()
                self.assertEqual(self.ran, expected)

    def test_dangerous_popup_ends_the_run(self):
        # Carrying on would hand the next part a screen with a purchase prompt on it.
        self.task.parts[2].result = DangerousPopup("stopped on purchase")
        with self.assertRaises(DangerousPopup):
            self.task.run()
        self.assertEqual(self.ran, ["S", "A", "B"])

    def test_run_order_normalizes_the_saved_list(self):
        # A part that shares an entry is listed by the entry, so its own name from an older saved order must not run it twice.
        for name, saved, expected in [
            ("missing key takes the default, less what is gone", None, ["B", "A"]),
            ("repeats kept", ["C", "A", "C"], ["C", "A", "C"]),
            ("unknown, first part and names inside an entry dropped", ["S", "X", "C1", "B"], ["B"]),
            ("emptied", [], []),
        ]:
            with self.subTest(name), mock.patch("src.tasks.DailyRunTask.DEFAULT_ORDER", ["B", "X", "A"]):
                self.assertEqual(run_order(saved, self.task.parts), expected)

    def test_an_entry_runs_its_parts_together_each_time_it_is_listed(self):
        self.task.config[RUN_ORDER] = ["C", "A", "C"]
        self.task.run()
        self.assertEqual(self.ran, ["S", "C1", "C2", "A", "C1", "C2"])
        # An entry listed again gets rows of its own rather than writing over the first ones.
        self.assertEqual(list(self.task.info), ["Log", "Summary", "S", "C1", "C2", "A", "C1 (2)", "C2 (2)"])
        self.assertEqual(self.task.info_get("C2 (2)"), "Done in 0:00")

    def test_each_row_says_how_its_part_stands(self):
        # Every part is listed before the first one runs, and a row carries only what its own part logged as "<name>: ...".
        seen = []

        def talk(task):
            seen.append(dict(task.info))
            task.log_info("A: swept 6 at Overpass")
            task.log_info("Elsewhere: not this part")
            return Result.DONE

        self.task.parts[1].run = talk
        self.task.config[RUN_ORDER] = ["A", "B"]
        self.task.run()
        self.assertEqual({key: seen[0][key] for key in ("S", "A", "B")}, {"S": "Skipped in 0:00", "A": "Running", "B": "Waiting"})
        self.assertEqual(self.task.info_get("A"), "Done in 0:00: Swept 6 at Overpass")
        self.assertEqual(self.task.info_get("B"), "Failed in 0:00\nB broke.")

    def test_a_stopped_run_marks_its_part_and_keeps_its_time_on_top(self):
        self.task.parts[1].result = TaskDisabledException()
        with self.assertRaises(TaskDisabledException):
            self.task.run()
        self.assertEqual((self.task.info_get("A"), self.task.info_get("B")), ("Stopped in 0:00", "Waiting"))
        self.task.start_time = time.time() - 65
        # `disable` also talks to the executor, so only the row it adds is checked.
        with mock.patch.object(type(self.task), "enabled", new_callable=mock.PropertyMock, return_value=True), mock.patch("ok.BaseTask.disable"):
            self.task.disable()
        self.assertEqual(next(iter(self.task.info.items())), ("Time Elapsed", "1:05"))

    def test_run_order_offers_the_cafe_once_and_allows_repeats(self):
        # Against the real `PARTS`: the Cafe's three parts are one pickable entry with one switch, no other entry has a switch,
        # and the Shop's, Mission's, Event's, Bounty's, Scrimmage's, Commissions', Tactical Challenge's and Crafting's own settings each get a
        # section of their own.
        shop = ["Normal Items", "Tactical Challenge Items", "Tactical Challenge Refreshes"]
        mission = ["Mission Multi-Sweep List", "Mission Multi-Sweep Runs", "Mission Stages"]
        event = ["Event Story", "Event Quest Stage", "Event Quest Clearing", "Event Quest Runs"]
        run_order_type = self.task.config_type[RUN_ORDER]
        self.assertEqual(run_order_type["options_available"], ["Cafe", "Lessons", "MomoTalk", "Club", "Mail", "Free Daily Pack", "Shop", "Mission", "Event", "Bounty", "Scrimmage", "Commissions",
                                                               "Tactical Challenge", "Crafting", "Tasks"])
        self.assertTrue(run_order_type["allow_duplication"])
        self.assertEqual(set(self.task.default_config), {RUN_ORDER, "_run_order_off", "_mission_stage_runs", "Claim Cafe", *shop, *mission, *event, "Bounty Location", "Scrimmage Academy",
                                                            "Commissions Request", "Commissions Sweeps", "Tactical Challenge Tickets", "Crafting Slots", "Crafting Nodes"})
        self.assertEqual(self.task.config_sections, [("Cafe", ["Claim Cafe"]), ("Shop", shop), ("Mission", mission), ("Event", event),
                                                       ("Bounty", ["Bounty Location"]), ("Scrimmage", ["Scrimmage Academy"]), ("Commissions", ["Commissions Request", "Commissions Sweeps"]),
                                                       ("Tactical Challenge", ["Tactical Challenge Tickets"]), ("Crafting", ["Crafting Slots", "Crafting Nodes"])])

    def test_every_task_and_section_has_its_art(self):
        # The art is found by name, so a renamed part would quietly lose its icon.
        for name in [self.task.name, *(cls.part.name for cls in SinglePartTask.__subclasses__()), *self.task.config_section_icons]:
            with self.subTest(name):
                self.assertFalse(game_art(name).isNull())

    def test_dependent_rows_name_a_setting_that_can_be_off(self):
        # A misspelled or un-turn-off-able `needs` would leave the row never locking, with nothing to show for it.
        self.assertEqual(len(self.task.config_needs), 6)
        for key, needed in self.task.config_needs.items():
            with self.subTest(key):
                types = self.task.config_type[needed]
                self.assertTrue(OFF in types.get("options", []) or "options_available" in types)

    def test_wrong_android_display_stops_the_run_before_any_part(self):
        # MuMu reports its size portrait, and an override line beats the physical one.
        for size, density, runs in [
            ("Physical size: 1080x1920", "Physical density: 240", True),
            ("Physical size: 1080x1920\nOverride size: 720x1280", "Physical density: 240", False),
            ("Physical size: 1080x1920", "Physical density: 240\nOverride density: 320", False),
        ]:
            with self.subTest(size=size, density=density):
                self.ran.clear()
                shell = {"wm size": size, "wm density": density}
                with mock.patch.object(self.task, "is_adb", return_value=True), mock.patch.object(self.task, "adb_shell", side_effect=shell.get):
                    if runs:
                        self.task.run()
                    else:
                        self.assertRaisesRegex(RuntimeError, "1920x1080 at 240 DPI", self.task.run)
                self.assertEqual(bool(self.ran), runs)

    def test_every_part_but_the_first_has_a_single_task_with_its_settings(self):
        # Against the real `PARTS`, so a workflow PR that adds a part without its task, or a task that inherits dead switches, fails here.
        classes = SinglePartTask.__subclasses__()
        # A single task for a Cafe part tours both Cafes, so Daily Run's part per Cafe shares it.
        self.assertEqual(sorted(cls.part.name for cls in classes), sorted({re.sub(r" [12]", "", part.name) for part in PARTS[1:]}))
        registered = {name for _, name in config["onetime_tasks"]}
        for cls in classes:
            with self.subTest(cls.__name__):
                self.assertIn(cls.__name__, registered)
                self.assertEqual(cls(self.task.executor, None).default_config, {setting.key: setting.default for setting in cls.part.settings})

    def test_part_settings_land_in_their_own_section(self):
        # Built fresh, since __init__ reads PARTS. A settings key missing from the form would leave the part on its default forever.
        picks = Setting("Picks", ["a"], "Which to buy.", "Fine print.", {"options_available": ["a", "b"]})
        count = Setting("Count", 0, "How many.", "More print.", {"min": 0, "max": 3})
        with mock.patch("src.tasks.DailyRunTask.PARTS", [PARTS[0], FakePart("P", Result.DONE, [], settings=(picks, count))]):
            task = DailyRunTask(self.task.executor, None)
        self.assertEqual(task.default_config["Picks"], ["a"])
        self.assertEqual(task.default_config["Count"], 0)
        self.assertEqual(task.config_description["Picks"], "Which to buy.")
        self.assertEqual(task.config_type["Count"], {"min": 0, "max": 3})
        self.assertEqual(task.config_info["Picks"], "Fine print.")
        self.assertIn(("P", ["Picks", "Count"]), task.config_sections)

    def test_single_part_task_reads_daily_runs_settings(self):
        # A single-part task keeps no values of its own, so a part run alone must see what the player set on Daily Run.
        task = RunMail(self.task.executor, None)
        self.assertIs(task.part_config(), task.get_task_by_class(DailyRunTask).config)

    def test_single_part_task_starts_the_game_first_and_lets_a_failure_raise(self):
        # Daily Run absorbs a part's exception. A single-part task must not, so the executor shows the error with its screenshot.
        task = RunMail(self.task.executor, None)
        calls = []
        for patcher in [mock.patch.object(task, "check_display"), mock.patch.object(task, "go_lobby"),
                        mock.patch.object(RunMail.part, "can_start_here", return_value=False),
                        mock.patch.object(StartGamePart, "run", lambda part, task: calls.append(part.name) or Result.SKIPPED)]:
            patcher.start()
            self.addCleanup(patcher.stop)
        with mock.patch.object(RunMail.part, "run", lambda task: calls.append("Mail") or Result.DONE):
            task.run()
        self.assertEqual(calls, ["Start Game", "Mail"])
        self.assertEqual(task.info_get("Result"), "Done in 0:00")
        with mock.patch.object(RunMail.part, "run", side_effect=RuntimeError("Mail broke")), self.assertRaises(RuntimeError):
            task.run()


if __name__ == "__main__":
    unittest.main()
