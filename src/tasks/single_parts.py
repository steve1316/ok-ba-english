"""One task per Daily Run part, so a part can be run on its own while it is built or tested.

Each task starts the game first, then runs its one part. Unlike Daily Run, it lets an exception reach the executor, which shows it
with its screenshot. The class names are fixed, since the MCP bridge and each task's config file are keyed by them.
"""

from typing import Any

from src.fixes.task_icons import two_tone
from src.tasks.BaseBATask import BaseBATask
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
    # The stem of the task's icon in `icons/tasks/`, set by each subclass.
    icon_name: str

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
        self.icon = two_tone(self.icon_name)
        self.group_icon = two_tone("parts")

    def part_config(self) -> dict:
        """Read the part's settings from Daily Run, where the player sets them.

        Returns:
            Daily Run's config.
        """
        return self.get_task_by_class(DailyRunTask).config

    def run(self):
        """Check the emulator display, start the game, then run the part and show how it ended on the Info tab."""
        self.check_display()
        self.lobby_seen = False
        PARTS[0].run(self)
        if not self.part.can_start_here(self):
            self.go_lobby()
        self.info_set(self.part.name, self.part.run(self).value)


class RunCafeEarnings(SinglePartTask):
    """Run Cafe Earnings alone."""

    part = PARTS_BY_NAME["Cafe Earnings"]
    icon_name = "cup"


class RunCafeInvite(SinglePartTask):
    """Run Cafe Invite alone."""

    part = PARTS_BY_NAME["Cafe Invite"]
    icon_name = "cup"


class RunCafeHeadpat(SinglePartTask):
    """Run Cafe Headpat alone."""

    part = PARTS_BY_NAME["Cafe Headpat"]
    icon_name = "cup"


class RunLessons(SinglePartTask):
    """Run Lessons alone."""

    part = PARTS_BY_NAME["Lessons"]
    icon_name = "book"


class RunMomoTalk(SinglePartTask):
    """Run MomoTalk alone."""

    part = PARTS_BY_NAME["MomoTalk"]
    icon_name = "chat"


class RunClub(SinglePartTask):
    """Run Club alone."""

    part = PARTS_BY_NAME["Club"]
    icon_name = "people"


class RunMail(SinglePartTask):
    """Run Mail alone."""

    part = PARTS_BY_NAME["Mail"]
    icon_name = "mail"


class RunFreeDailyPack(SinglePartTask):
    """Run Free Daily Pack alone."""

    part = PARTS_BY_NAME["Free Daily Pack"]
    icon_name = "gift"


class RunShop(SinglePartTask):
    """Run Shop alone."""

    part = PARTS_BY_NAME["Shop"]
    icon_name = "cart"


class RunMission(SinglePartTask):
    """Run Mission alone."""

    part = PARTS_BY_NAME["Mission"]
    icon_name = "flag"


class RunEvent(SinglePartTask):
    """Run Event alone."""

    part = PARTS_BY_NAME["Event"]
    icon_name = "star"


class RunBounty(SinglePartTask):
    """Run Bounty alone."""

    part = PARTS_BY_NAME["Bounty"]
    icon_name = "target"


class RunScrimmage(SinglePartTask):
    """Run Scrimmage alone."""

    part = PARTS_BY_NAME["Scrimmage"]
    icon_name = "swords"


class RunCommissions(SinglePartTask):
    """Run Commissions alone."""

    part = PARTS_BY_NAME["Commissions"]
    icon_name = "briefcase"


class RunTacticalChallenge(SinglePartTask):
    """Run Tactical Challenge alone."""

    part = PARTS_BY_NAME["Tactical Challenge"]
    icon_name = "swords"


class RunCrafting(SinglePartTask):
    """Run Crafting alone."""

    part = PARTS_BY_NAME["Crafting"]
    icon_name = "flask"


class RunTasks(SinglePartTask):
    """Run Tasks alone."""

    part = PARTS_BY_NAME["Tasks"]
    icon_name = "list"
