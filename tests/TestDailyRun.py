"""Checks the Daily Run runner: enabled parts run in order, one failure does not end the run, and a dangerous popup does.

The parts are fakes, so these tests pin the runner alone.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.parts import Part
from src.tasks.parts import Result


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
        self.task.parts = [FakePart("A", Result.DONE, self.ran), FakePart("B", RuntimeError("B broke"), self.ran), FakePart("C", Result.SKIPPED, self.ran)]
        for part in self.task.parts:
            self.task.config[part.name] = True
        patcher = mock.patch.object(self.task, "go_lobby")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_runs_parts_in_order_and_continues_after_failure(self):
        self.task.run()
        self.assertEqual(self.ran, ["A", "B", "C"])
        self.assertEqual(self.task.results, {"A": Result.DONE, "B": Result.FAILED, "C": Result.SKIPPED})

    def test_disabled_part_is_not_run(self):
        self.task.config["C"] = False
        self.task.run()
        self.assertEqual(self.ran, ["A", "B"])

    def test_dangerous_popup_ends_the_run(self):
        # Carrying on would hand the next part a screen with a purchase prompt on it.
        self.task.parts[1].result = DangerousPopup("stopped on purchase")
        with self.assertRaises(DangerousPopup):
            self.task.run()
        self.assertEqual(self.ran, ["A", "B"])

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


if __name__ == "__main__":
    unittest.main()
