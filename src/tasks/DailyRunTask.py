"""Run the day's workflows in one fixed order.

Every enabled part runs on every run, and each one checks the game for work before doing any, so a second run the same day is
quick. A part that fails is logged and the rest still run, unless it stopped on a dangerous popup.
"""

from typing import Any

from ok import TaskDisabledException

from src.tasks.BaseBATask import BaseBATask
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.cafe import CafeEarningsPart
from src.tasks.cafe import CafeHeadpatPart
from src.tasks.cafe import CafeInvitePart
from src.tasks.claims import MailPart
from src.tasks.claims import TasksPart
from src.tasks.lesson import LessonsPart
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.shop import FreePackPart
from src.tasks.StartGameTask import StartGamePart

# The day's workflows, in the order they run. Start Game goes first and Tasks last, so what the other parts finish counts toward it.
# The Cafe goes before Mail, since earned AP past its limit is sent to the mailbox.
PARTS: list[Part] = [StartGamePart(), CafeEarningsPart(), CafeInvitePart(), CafeHeadpatPart(), LessonsPart(), MailPart(), FreePackPart(), TasksPart()]


class DailyRunTask(BaseBATask):
    """The one-time task that runs every enabled part of `PARTS` in order."""

    def __init__(self, *args: Any, **kwargs: Any):
        """Name the task for the GUI and give each part an on/off switch.

        Args:
            *args: Passed through to `BaseTask` by the framework.
            **kwargs: Passed through to `BaseTask` by the framework.
        """
        super().__init__(*args, **kwargs)
        self.name = "Daily Run"
        self.description = "Run the enabled daily workflows in order"
        self.parts = list(PARTS)
        self.default_config = {part.name: True for part in self.parts}
        # How each part ended on the last run, by part name.
        self.results: dict[str, Result] = {}

    def run(self):
        """Check the emulator display, run each enabled part, then log one summary line."""
        self.check_display()
        self.results = {}
        self.lobby_seen = False
        for part in self.parts:
            if not self.config.get(part.name, True):
                continue
            try:
                if not part.can_start_here(self):
                    self.go_lobby()
                result = part.run(self)
            except (TaskDisabledException, DangerousPopup):
                raise
            except Exception as error:
                self.log_error(f"{part.name} failed", error)
                result = Result.FAILED
            self.results[part.name] = result
        summary = ", ".join(f"{name} {result.value}" for name, result in self.results.items())
        self.log_info(f"Daily Run: {summary or 'nothing to do'}")
