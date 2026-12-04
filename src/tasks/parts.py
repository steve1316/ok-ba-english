"""The unit of a daily run: a part that does one job and says how it went.

The runner in `DailyRunTask` calls each part in a fixed order and records its `Result`, so one failure never ends the day.
"""

from enum import Enum

from src.tasks.BaseBATask import BaseBATask

# The task tabs: Daily Run on one, the tasks that run a single part on the other.
DAILY_GROUP = "Daily"
SINGLE_GROUP = "Single Parts"


class Result(Enum):
    """How a part ended."""

    DONE = "DONE"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"


class Part:
    """One workflow in a daily run, such as collecting mail."""

    # Shown in the run summary and used as the on/off config key of a part with a switch.
    name = ""
    # One line saying what it does, under its switch or on its single-part task.
    description = ""
    # The fine print on the switch's info icon.
    info = ""
    # The Run order entry the part shares with the parts that run alongside it, such as the Cafe's three. Each part in a shared entry gets
    # an on/off switch under a header of that name. Empty makes the part its own entry, run whenever it is listed, with no switch.
    entry = ""

    @property
    def run_entry(self) -> str:
        """Name the Run order entry the part runs under.

        Returns:
            `entry`, or the part's own name when it has none.
        """
        return self.entry or self.name

    def can_start_here(self, task: BaseBATask) -> bool:
        """Say whether the part can start from the current screen, which spares the trip to the lobby.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            False here. A part that can start from a known page overrides it.
        """
        return False

    def run(self, task: BaseBATask) -> Result:
        """Do the part's work.

        Args:
            task: The running `DailyRunTask`, which holds the screen and input helpers.

        Returns:
            DONE when the work was done, SKIPPED when the game showed nothing to do.
        """
        raise NotImplementedError
