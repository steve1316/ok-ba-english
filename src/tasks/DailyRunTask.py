"""Run the day's workflows, Start Game first and the rest as the player listed them in the Run Order.

A part runs once per time its entry is listed, and each one checks the game for work before doing any, so a repeat is quick. A part
that fails is logged and the rest still run, unless it stopped on a dangerous popup.
"""

from typing import Any

from ok import TaskDisabledException

from src.fixes.task_icons import game_art
from src.tasks.BaseBATask import BaseBATask
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.bounty import BountyPart
from src.tasks.cafe import CafeEarningsPart
from src.tasks.cafe import CafeHeadpatPart
from src.tasks.cafe import CafeInvitePart
from src.tasks.claims import MailPart
from src.tasks.claims import TasksPart
from src.tasks.club import ClubPart
from src.tasks.commissions import CommissionsPart
from src.tasks.crafting import CraftingPart
from src.tasks.event import EventPart
from src.tasks.item_shop import ShopPart
from src.tasks.mission import MissionPart
from src.tasks.lesson import LessonsPart
from src.tasks.momotalk import MomoTalkPart
from src.tasks.parts import DAILY_GROUP
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.scrimmage import ScrimmagePart
from src.tasks.shop import FreePackPart
from src.tasks.start_game import StartGamePart
from src.tasks.tactical import TacticalPart

# The day's workflows, in the order they are offered. Start Game always goes first and is not in the Run Order. Mission goes before
# Commissions, whose default of as many sweeps as AP allows would leave it none.
PARTS: list[Part] = [StartGamePart(), CafeEarningsPart(), CafeInvitePart(), CafeHeadpatPart(), LessonsPart(),
                     MomoTalkPart(), ClubPart(), MailPart(), FreePackPart(), ShopPart(), MissionPart(), EventPart(), BountyPart(), ScrimmagePart(), CommissionsPart(), TacticalPart(),
                     CraftingPart(), TasksPart()]
# The config key holding the entries that run after the first part, in order, repeats allowed.
RUN_ORDER = "Run Order"
# The entries listed until the player changes the Run Order, the rest being there to add. Tasks follows the parts that count toward it,
# and Mail goes last to collect what was sent to the mailbox.
DEFAULT_ORDER = ["Cafe", "Lessons", "Club", "Crafting", "Free Daily Pack", "Bounty", "Scrimmage", "Tactical Challenge", "Tasks", "Mail"]
# The Run Order row's description, the text on its info icon, the help at the top of its Edit List dialog, one line per action, and the
# dialog's options title, options caption and list title.
RUN_ORDER_DESCRIPTION = "The parts that run after Start Game, in order. A part can be listed more than once."
RUN_ORDER_INFO = ("By default Tasks runs after everything that counts toward it, and Mail runs last to collect what the others sent. "
                  "Listing a part twice runs it again at that point, such as Mail at the end as well.")
RUN_ORDER_HELP = ("Click a part to add it to the end. The same part can be added more than once.\n"
                  "Drag a part, or use Move Up and Move Down, to change when it runs.\n"
                  "Remove takes the selected part out.")
RUN_ORDER_HEADINGS = ("Parts", "Click a part to add it to the end.", "Run Order: top runs first")
# The text behind Daily Run's Instructions button, one paragraph per setup rule.
INSTRUCTIONS = ("Start Blue Archive yourself first. Daily Run takes over from the title screen or the Lobby.\n\n"
                "Steam: keep the game window uncovered while it runs.\n\n"
                "Emulator: set MuMu to 1920x1080 at 240 DPI. The run stops before any part otherwise.\n\n"
                "Parts run in the Run Order. A part that fails is logged and the rest still run.")


def entries(parts: list[Part]) -> list[str]:
    """List the Run Order entries for every part but the first, in `PARTS` order, each once.

    Args:
        parts: The task's parts, the first of which always runs first.

    Returns:
        Each part's `run_entry`.
    """
    return list(dict.fromkeys(part.run_entry for part in parts[1:]))


def run_order(saved: list | None, parts: list[Part]) -> list[str]:
    """Clean a saved Run Order down to the entries `parts` still has, keeping repeats and the player's order.

    Args:
        saved: The `RUN_ORDER` config value, or None when the config predates it.
        parts: The task's parts, the first of which always runs first.

    Returns:
        The entries in the order they run, or those of `DEFAULT_ORDER` when nothing was saved.
    """
    known = entries(parts)
    return [name for name in (DEFAULT_ORDER if saved is None else saved) if name in known]


class DailyRunTask(BaseBATask):
    """The one-time task that runs every enabled part of `PARTS` in order."""

    def __init__(self, *args: Any, **kwargs: Any):
        """Name the task for the GUI, offer its parts in the Run Order and give each shared entry an on/off switch.

        Args:
            *args: Passed through to `BaseTask` by the framework.
            **kwargs: Passed through to `BaseTask` by the framework.
        """
        super().__init__(*args, **kwargs)
        self.name = "Daily Run"
        self.description = "Run the daily workflows in the Run Order"
        self.group_name = DAILY_GROUP
        self.icon = self.group_icon = game_art(self.name)
        self.instructions = INSTRUCTIONS
        self.parts = list(PARTS)
        names = entries(self.parts)
        switches = {part.entry_switch: part for part in self.parts if part.entry}
        self.default_config = {RUN_ORDER: run_order(None, self.parts), **{switch: True for switch in switches}}
        self.config_description = {RUN_ORDER: RUN_ORDER_DESCRIPTION, **{switch: part.entry_description for switch, part in switches.items()}}
        self.config_type = {RUN_ORDER: {"options_available": names, "allow_duplication": True, "list_help": RUN_ORDER_HELP,
                                       "list_headings": RUN_ORDER_HEADINGS}}
        # Header title -> the settings under it, for `src.fixes.sections`. The Run Order is in none, so it stays above.
        sections = {}
        for part in self.parts:
            keys = [part.entry_switch] if part.entry else []
            keys += [setting.key for setting in part.settings]
            if keys:
                # By entry, so the parts sharing a switch share its section. A dict, to list that switch once.
                sections.setdefault(part.run_entry, {}).update(dict.fromkeys(keys))
        self.config_sections = [(title, list(keys)) for title, keys in sections.items()]
        self.config_section_icons = {title: game_art(title) for title, _ in self.config_sections}
        # Config key -> the fine print on its info icon, and the key it is locked without, for `src.fixes.row_hints`.
        self.config_info = {RUN_ORDER: RUN_ORDER_INFO, **{switch: part.entry_info for switch, part in switches.items()}}
        self.config_needs = {setting.key: setting.needs for part in self.parts for setting in part.settings if setting.needs}
        for setting in (setting for part in self.parts for setting in part.settings):
            self.default_config[setting.key] = setting.default
            self.config_description[setting.key] = setting.description
            self.config_info[setting.key] = setting.info
            if setting.type:
                self.config_type[setting.key] = setting.type
        # How each part ended on the last run, in run order, as (part name, result). A part listed twice appears twice.
        self.results: list[tuple[str, Result]] = []

    def load_config(self):
        """Load the saved config, then clean its run order so the settings row shows the order a run will use."""
        super().load_config()
        self.config[RUN_ORDER] = run_order(self.config.get(RUN_ORDER), self.parts)

    def run(self):
        """Check the emulator display, run the first part and then the parts of each listed, switched-on entry, then log one summary line.

        A part after a failed one starts from the lobby, since a failure can leave anything up, such as a Notice over the page it was on.
        """
        self.check_display()
        self.results = []
        self.info_clear()
        self.lobby_seen = False
        queue = [part for name in run_order(self.config.get(RUN_ORDER), self.parts) for part in self.parts[1:] if part.run_entry == name]
        result = None
        for part in [self.parts[0], *queue]:
            if part.entry and not self.config.get(part.entry_switch, True):
                continue
            try:
                if result == Result.FAILED or not part.can_start_here(self):
                    self.go_lobby()
                result = part.run(self)
            except (TaskDisabledException, DangerousPopup):
                raise
            except Exception as error:
                self.log_error(f"{part.name} failed", error)
                result = Result.FAILED
            self.results.append((part.name, result))
            self.info_set(part.name, result.value)
        summary = ", ".join(f"{name} {result.value}" for name, result in self.results)
        self.log_info(f"Daily Run: {summary or 'nothing to do'}")
