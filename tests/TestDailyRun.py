"""Checks the Daily Run runner: listed parts run in order, one failure does not end the run, and a dangerous popup does.

The parts are fakes, so these tests pin the runner alone. The single-part tasks are checked here too, against the real `PARTS`.
"""

import re
import unittest
from unittest import mock

from tests.ba_case import BATestCase
from src.config import config
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.DailyRunTask import PARTS
from src.tasks.DailyRunTask import RUN_ORDER
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.DailyRunTask import run_order
from src.tasks.parts import OFF
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.single_parts import RunMail
from src.tasks.single_parts import SinglePartTask
from src.tasks.start_game import StartGamePart


class FakePart(Part):
    """A part that records each run and then returns `result`, or raises it when it is an exception."""

    def __init__(self, name: str, result: Result | Exception, ran: list, entry: str = ""):
        """Set up the fake.

        Args:
            name: Part name.
            result: What `run` returns, or the exception it raises.
            ran: Shared list each run appends `name` to.
            entry: The Run Order entry it shares with other parts, or empty to be its own.
        """
        self.name = name
        self.result = result
        self.ran = ran
        self.entry = entry
        self.entry_switch = entry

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

    def test_a_part_sees_only_the_enabled_parts_after_it(self):
        # Buy AP buys for what is still to come, so a part already run or switched off must not count.
        seen = []
        self.task.parts[1].run = lambda task: seen.append([part.name for part in task.later_parts()]) or Result.DONE
        self.task.config.update({RUN_ORDER: ["B", "A", "C"], "C": False})
        self.task.run()
        self.assertEqual(seen, [[]])
        self.task.config.update({RUN_ORDER: ["A", "B", "C"], "C": False})
        self.task.run()
        self.assertEqual(seen[-1], ["B"])

    def test_a_refused_part_is_retried_after_each_part_that_spends_ap(self):
        # The retry is refused once and done the next time. It is not in the Run Order, so the parts after it must still see the right ones ahead.
        start, refused, skipped, spender, spender_too = self.task.parts
        retry, later = FakePart("R", Result.SKIPPED, self.ran), []

        def refuse_once(task) -> Result:
            self.ran.append("R")
            if self.ran.count("R") == 2:
                return Result.DONE
            task.retry_after_ap(retry, "waiting")
            return Result.SKIPPED

        retry.run = refuse_once
        refused.run = lambda task: task.retry_after_ap(retry, "waiting") or Result.DONE
        skipped.result = Result.SKIPPED
        spender.result = Result.DONE
        spender_too.run = lambda task: later.append([part.name for part in task.later_parts()]) or Result.DONE
        for part in (skipped, spender, spender_too):
            part.spends_ap = lambda config: True
        self.task.config[RUN_ORDER] = ["A", "B", "C", "C"]
        self.task.run()
        self.assertEqual(self.ran, ["S", "B", "C1", "R", "R", "C1"])
        self.assertEqual(later, [["C1", "C2"], []])

    def test_parts_spend_ap_only_when_something_is_set(self):
        # `ap_settings` names settings by key, so a renamed key would break Buy AP's look-ahead in a real run.
        for part in (part for part in PARTS if part.ap_settings):
            with self.subTest(part.name):
                defaults = {setting.key: setting.default for setting in part.settings}
                self.assertLessEqual(set(part.ap_settings), set(defaults))
                blanks = {bool: False, list: [], str: OFF}
                off = {**defaults, **{key: blanks[type(defaults[key])] for key in part.ap_settings}}
                self.assertFalse(part.spends_ap(off))
                self.assertTrue(part.spends_ap({**off, part.ap_settings[-1]: "1"}))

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
            ("unknown, first part and names inside an entry dropped", ["S", "X", "C1", "B"], ["B"]),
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
