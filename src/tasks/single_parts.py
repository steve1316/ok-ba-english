"""One task per Daily Run part, so a part can be run on its own while it is built or tested.

Each task starts the game first, then runs its one part. Unlike Daily Run, it lets an exception reach the executor, which shows it
with its screenshot. The class names are fixed, since the MCP bridge and each task's config file are keyed by them.
"""

from typing import Any

from src.fixes.task_icons import game_art
from src.fixes.task_icons import two_tone
from src.tasks.BaseBATask import ELAPSED_ROW
from src.tasks.BaseBATask import LOG_ROW
from src.tasks.BaseBATask import RESULT_ROW
from src.tasks.BaseBATask import UNREAD
from src.tasks.BaseBATask import WAITING
from src.tasks.BaseBATask import BaseBATask
from src.tasks.cafe import CafeHeadpatPart
from src.tasks.cafe import CafeInvitePart
from src.tasks.DailyRunTask import PARTS
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.parts import SINGLE_GROUP
from src.tasks.parts import Part

# Each part by its name, for the tasks below to pick theirs.
PARTS_BY_NAME = {part.name: part for part in PARTS}


class SinglePartTask(BaseBATask):
    """A one-time task that starts the game, then runs `part` alone. It has no settings of its own."""

    # The part this task runs, set by each subclass.
    part: Part
    # One part has the table to itself, so its counts get rows of their own.
    tally_rows = True

    def __init__(self, *args: Any, **kwargs: Any):
        """Name the task after its part, show the part's fine print behind Instructions and put it on the single parts tab.

        Args:
            *args: Passed through to `BaseTask` by the framework.
            **kwargs: Passed through to `BaseTask` by the framework.
        """
        super().__init__(*args, **kwargs)
        self.name = self.part.name
        self.description = self.part.description
        self.instructions = self.part.info
        self.default_config = {}
        self.group_name = SINGLE_GROUP
        self.icon = game_art(self.name)
        self.group_icon = two_tone("parts")

    def part_config(self) -> dict:
        """Read the part's settings from Daily Run, where the player sets them.

        Returns:
            Daily Run's config.
        """
        return self.get_task_by_class(DailyRunTask).config

    def info_preview(self) -> dict:
        """List the rows a run fills, all still empty.

        Returns:
            The elapsed, Log and Result rows, then the part's counts.
        """
        return dict.fromkeys((ELAPSED_ROW, LOG_ROW, RESULT_ROW, *self.part.counts), UNREAD)

    def run(self):
        """Check the emulator display, start the game, then run the part and show how it went on the Info tab."""
        self.check_display()
        self.lobby_seen = False
        self.info_clear()
        self.info[LOG_ROW] = UNREAD
        # Every row is there from the start, so the table does not grow as the part goes.
        self.info[RESULT_ROW] = WAITING
        self.info.update(dict.fromkeys(self.part.counts, UNREAD))
        PARTS[0].run(self)
        self.run_part(self.part, self.part.name)


class RunCafeEarnings(SinglePartTask):
    """Run Cafe Earnings alone."""

    part = PARTS_BY_NAME["Cafe Earnings"]


class RunCafeInvite(SinglePartTask):
    """Run Cafe Invite alone."""

    part = CafeInvitePart()


class RunCafeHeadpat(SinglePartTask):
    """Run Cafe Headpat alone."""

    part = CafeHeadpatPart()


class RunLessons(SinglePartTask):
    """Run Lessons alone."""

    part = PARTS_BY_NAME["Lessons"]


class RunMomoTalk(SinglePartTask):
    """Run MomoTalk alone."""

    part = PARTS_BY_NAME["MomoTalk"]


class RunClub(SinglePartTask):
    """Run Club alone."""

    part = PARTS_BY_NAME["Club"]


class RunMail(SinglePartTask):
    """Run Mail alone."""

    part = PARTS_BY_NAME["Mail"]


class RunFreeDailyPack(SinglePartTask):
    """Run Free Daily Pack alone."""

    part = PARTS_BY_NAME["Free Daily Pack"]


class RunShop(SinglePartTask):
    """Run Shop alone."""

    part = PARTS_BY_NAME["Shop"]


class RunMission(SinglePartTask):
    """Run Mission alone."""

    part = PARTS_BY_NAME["Mission"]


class RunEvent(SinglePartTask):
    """Run Event alone."""

    part = PARTS_BY_NAME["Event"]


class RunBounty(SinglePartTask):
    """Run Bounty alone."""

    part = PARTS_BY_NAME["Bounty"]


class RunScrimmage(SinglePartTask):
    """Run Scrimmage alone."""

    part = PARTS_BY_NAME["Scrimmage"]


class RunCommissions(SinglePartTask):
    """Run Commissions alone."""

    part = PARTS_BY_NAME["Commissions"]


class RunTacticalChallenge(SinglePartTask):
    """Run Tactical Challenge alone."""

    part = PARTS_BY_NAME["Tactical Challenge"]


class RunCrafting(SinglePartTask):
    """Run Crafting alone."""

    part = PARTS_BY_NAME["Crafting"]


class RunTasks(SinglePartTask):
    """Run Tasks alone."""

    part = PARTS_BY_NAME["Tasks"]
