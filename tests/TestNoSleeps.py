"""Fails when task code gains a fixed sleep, the habit that made BAAH slow.

Every input in `src/tasks/` must be followed by a wait for what should appear, never by a wait for time. The exceptions pace inputs the
game drops or runs together when sent back to back, and are listed by name in `PACING`.
"""

import re
import unittest
from pathlib import Path

TASKS = Path(__file__).resolve().parent.parent / "src" / "tasks"
# A `sleep(` call, or an `after_sleep=` with any value other than 0.
SLEEP = re.compile(r"\bsleep\(|after_sleep\s*=\s*(?!0\b)[\d.]")
# The only sleeps allowed: the gap between pats, between wheel notches, and between and after a batch of sweep count presses.
PACING = re.compile(r"(task|self)\.sleep\((PAT_GAP|STEP_GAP|STEP_SETTLE|WHEEL_GAP)\)")


class TestNoSleeps(unittest.TestCase):
    def test_task_code_never_sleeps(self):
        found = [f"{path.relative_to(TASKS)}:{number}: {line.strip()}"
                 for path in sorted(TASKS.rglob("*.py"))
                 for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if SLEEP.search(line) and not PACING.search(line)]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
