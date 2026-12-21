"""Run the day's workflows, Start Game first and the rest as the player listed them in the Run Order.

A part runs once per time its entry is listed, and each one checks the game for work before doing any, so a repeat is quick. A part
that fails is logged and the rest still run, unless it stopped on a dangerous popup.
"""

from collections import Counter
from typing import Any

from ok import TaskDisabledException

from src.fixes.order_list import LIST_RUNS
from src.fixes.order_list import NEW_RUNS
from src.fixes.task_icons import game_art
from src.tasks.BaseBATask import ELAPSED_ROW
from src.tasks.BaseBATask import LOG_ROW
from src.tasks.BaseBATask import SUMMARY_ROW
from src.tasks.BaseBATask import UNREAD
from src.tasks.BaseBATask import WAITING
from src.tasks.BaseBATask import BaseBATask
from src.tasks.BaseBATask import DangerousPopup
from src.tasks.bounty import BountyPart
from src.tasks.buy_ap import BuyAPPart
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
from src.tasks.pages import CAFE_1
from src.tasks.pages import CAFE_2
from src.tasks.parts import DAILY_GROUP
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.scrimmage import ScrimmagePart
from src.tasks.shop import FreePackPart
from src.tasks.start_game import StartGamePart
from src.tasks.tactical import TacticalPart

# The day's workflows, in the order they are offered. Start Game always goes first and is not in the Run Order. Mission goes before
# Commissions, which at 0 sweeps spends all the AP and would leave it none. Cafe 1 is finished before the one move to Cafe 2.
PARTS: list[Part] = [StartGamePart(), CafeEarningsPart(), CafeInvitePart(CAFE_1), CafeHeadpatPart(CAFE_1), CafeInvitePart(CAFE_2), CafeHeadpatPart(CAFE_2), LessonsPart(),
                     MomoTalkPart(), ClubPart(), MailPart(), FreePackPart(), ShopPart(), BuyAPPart(), MissionPart(), EventPart(), BountyPart(), ScrimmagePart(), CommissionsPart(), TacticalPart(),
                     CraftingPart(), TasksPart()]
# The config key holding the entries that run after the first part, in order, repeats allowed.
RUN_ORDER = "Run Order"
# The positions in the Run Order that are disabled. The underscore keeps it out of the settings form.
RUN_ORDER_OFF = "_run_order_off"
# The Info row of a part that is disabled in the Run Order. `src.fixes.info_table` colours its name by it.
DISABLED = "Disabled"
# The entries listed until the player changes the Run Order, the rest being there to add. Tasks follows the parts that count toward it,
# and Mail goes last to collect what was sent to the mailbox.
DEFAULT_ORDER = ["Cafe", "Lessons", "MomoTalk", "Club", "Crafting", "Free Daily Pack", "Bounty", "Scrimmage", "Tactical Challenge", "Tasks", "Mail"]
# The Run Order row's description, the text on its info icon, the help at the top of its Edit List dialog, one line per action, and the
# dialog's options title, options caption and list title.
RUN_ORDER_DESCRIPTION = "The parts that run after Start Game, in order. A part can be listed more than once."
RUN_ORDER_INFO = ("By default Tasks runs after everything that counts toward it, and Mail runs last to collect what the others sent. "
                  "Listing a part twice runs it again at that point, such as Mail at the end as well.")
RUN_ORDER_HELP = ("Click a part to add it to the end. The same part can be added more than once.\n"
                  "Drag a part, or use Move Up and Move Down, to change when it runs.\n"
                  "Disable skips the selected part but keeps its place. Remove takes it out.")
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
        self.default_config = {RUN_ORDER: run_order(None, self.parts), RUN_ORDER_OFF: [], **{switch: True for switch in switches}}
        self.config_description = {RUN_ORDER: RUN_ORDER_DESCRIPTION, **{switch: part.entry_description for switch, part in switches.items()}}
        self.config_type = {RUN_ORDER: {"options_available": names, "allow_duplication": True, "list_help": RUN_ORDER_HELP,
                                       "list_headings": RUN_ORDER_HEADINGS, "list_off": RUN_ORDER_OFF}}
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
        self.config_info = {RUN_ORDER: RUN_ORDER_INFO}
        self.config_needs = {setting.key: setting.needs for part in self.parts for setting in part.settings if setting.needs}
        self.config_warnings = {setting.key: setting.warn for part in self.parts for setting in part.settings if setting.warn}
        for part in self.parts:
            self.default_config.update(part.hidden_settings)
        for setting in (setting for part in self.parts for setting in part.settings):
            self.default_config[setting.key] = setting.default
            self.config_description[setting.key] = setting.description
            self.config_info[setting.key] = setting.info
            if setting.type:
                self.config_type[setting.key] = setting.type
        # How each part ended on the last run, in run order, as (part name, result). A part listed twice appears twice.
        self.results: list[tuple[str, Result]] = []
        # How many Run Order parts have ended this run. `results` also holds the retries, so its length does not say.
        self.ended = 0
        # The parts waiting for AP to be spent, by name, so one refused twice waits once.
        self.after_ap: dict[str, Part] = {}

    def load_config(self):
        """Load the saved config, then clean its run order so the settings row shows the order a run will use."""
        super().load_config()
        saved, off = self.config.get(RUN_ORDER) or [], self.config.get(RUN_ORDER_OFF) or []
        order = run_order(self.config.get(RUN_ORDER), self.parts)
        # Dropping an entry that no longer exists moves the rows after it up, and their disabled marks with them.
        kept = [position for position, name in enumerate(saved) if name in order]
        self.config[RUN_ORDER_OFF] = [new for new, old in enumerate(kept) if old in off]
        self.config[RUN_ORDER] = order
        for setting in (setting for part in self.parts for setting in part.settings if setting.type and LIST_RUNS in setting.type):
            # A pick that is no longer offered goes with its runs, and the rest keep theirs.
            runs_key, picked = setting.type[LIST_RUNS], self.config.get(setting.key) or []
            runs = self.config.get(runs_key) or []
            offered = [position for position, name in enumerate(picked) if name in setting.type["options_available"]]
            self.config[setting.key] = [picked[position] for position in offered]
            self.config[runs_key] = [runs[position] if position < len(runs) else NEW_RUNS for position in offered]

    def queued(self) -> list[tuple[Part, bool, str]]:
        """List the parts of the next run in order, from the Run Order and the switches.

        Returns:
            Each part with whether it is enabled and its Info row. A part listed again is numbered, "Event (2)", so it has a row of its own.
        """
        off = self.config.get(RUN_ORDER_OFF) or []
        order = enumerate(run_order(self.config.get(RUN_ORDER), self.parts))
        queue = [(part, position not in off) for position, name in order for part in self.parts[1:] if part.run_entry == name]
        queued, listed = [], Counter()
        for part, on in [(self.parts[0], True), *queue]:
            if not part.entry or self.config.get(part.entry_switch, True):
                listed[part.name] += 1
                queued.append((part, on, part.name if listed[part.name] == 1 else f"{part.name} ({listed[part.name]})"))
        return queued

    def later_parts(self) -> list[Part]:
        """List the enabled parts still to run after the running one.

        Returns:
            The parts, in Run Order.
        """
        return [part for part, on, _ in self.queued() if on][self.ended + 1:]

    def retry_after_ap(self, part: Part, waiting: str):
        """Keep a part to run once a later one has spent AP, with an Info row of its own from now on.

        Args:
            part: The part that finishes what the running one was refused, such as `TacticalRewardsPart`.
            waiting: What its row says until it runs.
        """
        self.after_ap[part.name] = part
        self.info[part.name] = waiting

    def info_preview(self) -> dict:
        """List the rows a run would fill, so the Info tab shows them before the first one.

        Returns:
            The elapsed, Log and Summary rows, then a row per part, empty or marked disabled.
        """
        parts = {row: UNREAD if on else DISABLED for _, on, row in self.queued()}
        return {**dict.fromkeys((ELAPSED_ROW, LOG_ROW, SUMMARY_ROW), UNREAD), **parts}

    def attempt(self, part: Part, row: str, from_lobby: bool) -> Result:
        """Run a part and record how it ended, turning an error into FAILED so the run goes on.

        Args:
            part: The part to run.
            row: Its Info row.
            from_lobby: True to start it from the lobby, as after a failed part.

        Returns:
            The part's `Result`.

        Raises:
            TaskDisabledException: The player stopped the run.
            DangerousPopup: A popup came up that the run must not go past.
        """
        try:
            result = self.run_part(part, row, from_lobby=from_lobby)
        except (TaskDisabledException, DangerousPopup):
            raise
        except Exception as error:
            self.log_error(f"{part.name} failed: ", error)
            result = Result.FAILED
        self.results.append((part.name, result))
        ended = Counter(result for _, result in self.results)
        self.info[SUMMARY_ROW] = ", ".join(f"{ended[kind]} {kind.value.lower()}" for kind in Result if ended[kind])
        return result

    def run(self):
        """Check the emulator display, run the first part and then the parts of each enabled, switched-on entry, then end on the lobby.

        A part after a failed one starts from the lobby, since a failure can leave anything up, such as a Notice over the page it was on.
        """
        self.check_display()
        self.results = []
        self.ended = 0
        self.after_ap = {}
        self.info_clear()
        self.lobby_seen = False
        queue = self.queued()
        self.info[LOG_ROW] = UNREAD
        self.info[SUMMARY_ROW] = UNREAD
        self.info.update({row: WAITING if on else DISABLED for _, on, row in queue})
        result = None
        for part, on, row in queue:
            if not on:
                continue
            result = self.attempt(part, row, from_lobby=result == Result.FAILED)
            self.ended += 1
            if result != Result.DONE or not part.spends_ap(self.part_config()):
                continue
            # Emptied first, since a retry that is refused again puts itself back for the next part that spends AP.
            waiting, self.after_ap = self.after_ap, {}
            for retry in waiting.values():
                result = self.attempt(retry, retry.name, from_lobby=result == Result.FAILED)
        if self.results:
            try:
                self.go_lobby()
            except (TaskDisabledException, DangerousPopup):
                raise
            except Exception as error:
                self.log_error("Going back to the Lobby failed: ", error)
        summary = ", ".join(f"{name} {result.value}" for name, result in self.results)
        self.log_info(f"Daily Run: {summary or 'nothing to do'}")
