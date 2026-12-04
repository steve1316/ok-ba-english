"""Run the day's workflows, Start Game first and the rest in the order the player set.

Every enabled part runs on every run, and each one checks the game for work before doing any, so a second run the same day is
quick. A part that fails is logged and the rest still run, unless it stopped on a dangerous popup.
"""

from typing import Any

from ok import TaskDisabledException

from src.fixes.task_icons import two_tone
from src.tasks.BaseBATask import BaseBATask
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.cafe import CafeEarningsPart
from src.tasks.cafe import CafeHeadpatPart
from src.tasks.cafe import CafeInvitePart
from src.tasks.claims import MailPart
from src.tasks.claims import TasksPart
from src.tasks.lesson import LessonsPart
from src.tasks.parts import DAILY_GROUP
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.shop import FreePackPart
from src.tasks.start_game import StartGamePart

# The day's workflows, in their default order. Start Game always goes first and is not in the run order. By default Tasks goes last,
# so what the other parts finish counts toward it, and the Cafe goes before Mail, since earned AP past its limit is sent to the mailbox.
PARTS: list[Part] = [StartGamePart(), CafeEarningsPart(), CafeInvitePart(), CafeHeadpatPart(), LessonsPart(), MailPart(), FreePackPart(), TasksPart()]
# The config key holding the player's order for every part but the first.
RUN_ORDER = "Run order"
# The Run order row's description and the text on its info icon.
RUN_ORDER_DESCRIPTION = "The order the parts run in. Switches below decide which run."
# The text behind Daily Run's Instructions button, one paragraph per setup rule.
INSTRUCTIONS = ("Start Blue Archive yourself first. Daily Run takes over from the title screen or the Lobby.\n\n"
                "Steam: keep the game window uncovered while it runs.\n\n"
                "Emulator: set MuMu to 1920x1080 at 240 DPI. The run stops before any part otherwise.\n\n"
                "Parts run in the Run order. A part that fails is logged and the rest still run.")
RUN_ORDER_INFO = ("Start Game always runs first. By default Mail follows the Cafe to catch AP over the limit, and Tasks runs last so everything "
                  "else counts toward it.")


def run_order(saved: list | None, parts: list[Part]) -> list[str]:
    """Clean a saved run order so it names every part but the first exactly once.

    Unknown names are dropped, and a part the list lacks goes in right after the nearest part ahead of it in `parts`, so a part added
    later lands at its default spot.

    Args:
        saved: The `RUN_ORDER` config value, or None when the config predates it.
        parts: The task's parts in default order, the first of which always runs first.

    Returns:
        The part names in the order they run, the first part left out.
    """
    default = [part.name for part in parts[1:]]
    order = []
    for name in saved or []:
        if name in default and name not in order:
            order.append(name)
    for index, name in enumerate(default):
        if name not in order:
            before = [other for other in default[:index] if other in order]
            order.insert(order.index(before[-1]) + 1 if before else 0, name)
    return order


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
        self.group_name = DAILY_GROUP
        self.icon = two_tone("calendar")
        self.group_icon = two_tone("calendar")
        self.instructions = INSTRUCTIONS
        self.parts = list(PARTS)
        names = [part.name for part in self.parts]
        self.default_config = {RUN_ORDER: names[1:], **{name: True for name in names}}
        self.config_description = {RUN_ORDER: RUN_ORDER_DESCRIPTION, **{part.name: part.description for part in self.parts}}
        self.config_type = {RUN_ORDER: {"options_available": names[1:], "reorder_only": True}}
        # Header title -> the switches under it, for `src.fixes.sections`. The Run order row is in none, so it stays above them.
        self.config_sections: list[tuple[str, list[str]]] = []
        for part in self.parts:
            if not self.config_sections or self.config_sections[-1][0] != part.section:
                self.config_sections.append((part.section, []))
            self.config_sections[-1][1].append(part.name)
        # Config key -> the fine print on its info icon, for `src.fixes.row_hints`.
        self.config_info = {RUN_ORDER: RUN_ORDER_INFO, **{part.name: part.info for part in self.parts}}
        # How each part ended on the last run, by part name.
        self.results: dict[str, Result] = {}

    def load_config(self):
        """Load the saved config, then clean its run order so the settings row shows the order a run will use."""
        super().load_config()
        self.config[RUN_ORDER] = run_order(self.config.get(RUN_ORDER), self.parts)

    def run(self):
        """Check the emulator display, run each enabled part in the player's order, then log one summary line."""
        self.check_display()
        self.results = {}
        self.info_clear()
        self.lobby_seen = False
        by_name = {part.name: part for part in self.parts}
        for part in [self.parts[0], *(by_name[name] for name in run_order(self.config.get(RUN_ORDER), self.parts))]:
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
            self.info_set(part.name, result.value)
        summary = ", ".join(f"{name} {result.value}" for name, result in self.results.items())
        self.log_info(f"Daily Run: {summary or 'nothing to do'}")
