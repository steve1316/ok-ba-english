"""Checks the Daily Run runner: enabled parts run in order, one failure does not end the run, and a dangerous popup does.

The parts are fakes, so these tests pin the runner alone. The single-part tasks are checked here too, against the real `PARTS`.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from src.config import config
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.DailyRunTask import PARTS
from src.tasks.DailyRunTask import RUN_ORDER
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.DailyRunTask import run_order
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.single_parts import RunMail
from src.tasks.single_parts import SinglePartTask
from src.tasks.start_game import StartGamePart


class FakePart(Part):
    """A part that records each run and then returns `result`, or raises it when it is an exception."""

    def __init__(self, name: str, result: Result | Exception, ran: list):
        """Set up the fake.

        Args:
            name: Part name, also its on/off config key.
            result: What `run` returns, or the exception it raises.
            ran: Shared list each run appends `name` to.
        """
        self.name = name
        self.result = result
        self.ran = ran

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
        # S stands in for Start Game, which always leads and is never in the run order.
        self.task.parts = [FakePart(name, result, self.ran) for name, result in
                           [("S", Result.SKIPPED), ("A", Result.DONE), ("B", RuntimeError("B broke")), ("C", Result.SKIPPED)]]
        for part in self.task.parts:
            self.task.config[part.name] = True
        # The task and its config outlive each test, so a saved order would leak into the next one.
        self.task.config[RUN_ORDER] = ["A", "B", "C"]
        patcher = mock.patch.object(self.task, "go_lobby")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_runs_parts_in_order_and_continues_after_failure(self):
        self.task.run()
        self.assertEqual(self.ran, ["S", "A", "B", "C"])
        self.assertEqual(self.task.results, {"S": Result.SKIPPED, "A": Result.DONE, "B": Result.FAILED, "C": Result.SKIPPED})

    def test_disabled_part_is_not_run(self):
        self.task.config["C"] = False
        self.task.run()
        self.assertEqual(self.ran, ["S", "A", "B"])

    def test_dangerous_popup_ends_the_run(self):
        # Carrying on would hand the next part a screen with a purchase prompt on it.
        self.task.parts[2].result = DangerousPopup("stopped on purchase")
        with self.assertRaises(DangerousPopup):
            self.task.run()
        self.assertEqual(self.ran, ["S", "A", "B"])

    def test_run_order_normalizes_the_saved_list(self):
        # A renamed part must not vanish from runs, and a part a later PR adds must land where `PARTS` puts it, not after Tasks.
        for name, saved, expected in [
            ("missing key", None, ["A", "B", "C"]),
            ("kept", ["C", "A", "B"], ["C", "A", "B"]),
            ("unknown dropped", ["C", "X", "A", "B"], ["C", "A", "B"]),
            ("duplicate once", ["C", "C", "A", "B"], ["C", "A", "B"]),
            ("first part never listed", ["S", "B", "A", "C"], ["B", "A", "C"]),
            ("missing part at its default spot", ["C", "A"], ["C", "A", "B"]),
            ("missing first part", ["C", "B"], ["A", "C", "B"]),
        ]:
            with self.subTest(name):
                self.assertEqual(run_order(saved, self.task.parts), expected)

    def test_parts_run_in_the_saved_order_behind_the_first(self):
        self.task.config[RUN_ORDER] = ["C", "A", "B"]
        self.task.run()
        self.assertEqual(self.ran, ["S", "C", "A", "B"])
        # Each result lands on the Info tab as the part ends.
        self.assertEqual(self.task.info_get("B"), "FAILED")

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


    def test_every_part_but_the_first_has_a_settingless_single_task(self):
        # Against the real `PARTS`, so a workflow PR that adds a part without its task, or a task that inherits dead switches, fails here.
        classes = SinglePartTask.__subclasses__()
        self.assertEqual(sorted(cls.part.name for cls in classes), sorted(part.name for part in PARTS[1:]))
        registered = {name for _, name in config["onetime_tasks"]}
        for cls in classes:
            with self.subTest(cls.__name__):
                self.assertIn(cls.__name__, registered)
                self.assertEqual(cls(self.task.executor, None).default_config, {})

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
        self.assertEqual(task.info_get("Mail"), "DONE")
        with mock.patch.object(RunMail.part, "run", side_effect=RuntimeError("Mail broke")), self.assertRaises(RuntimeError):
            task.run()


if __name__ == "__main__":
    unittest.main()
