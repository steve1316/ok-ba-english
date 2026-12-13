"""The unit of a daily run: a part that does one job and says how it went.

The runner in `DailyRunTask` calls each part in a fixed order and records its `Result`, so one failure never ends the day.
"""

from collections.abc import Callable
from enum import Enum
from typing import Any
from typing import NamedTuple

from src.tasks.BaseBATask import BADGE_ANY
from src.tasks.BaseBATask import BaseBATask
from src.tasks.pages import CAMPAIGN_PAGES

# The task tabs: Daily Run on one, the tasks that run a single part on the other.
DAILY_GROUP = "Daily"
SINGLE_GROUP = "Single Parts"
# The dropdown choice, or number choice, that turns a setting off.
OFF = "Off"
# The choices of a small count that can be turned off.
COUNT_OPTIONS = [OFF, "1", "2", "3"]


class Setting(NamedTuple):
    """One of a part's own settings, shown on Daily Run in a section named after the part."""

    # The config key, also the row's label.
    key: str
    # The value before the player changes it. Its type picks the row's editor.
    default: Any
    # One line under the row.
    description: str
    # The fine print on the row's info icon.
    info: str
    # The row's ok-script `config_type` entry, such as a list's options or a number's range. None leaves the editor to the default.
    type: dict | None = None
    # The key of the setting this one depends on. The row is locked while that one is `OFF` or an empty list.
    needs: str = ""
    # Words a warning for a value under the row, or "" for none. None never warns.
    warn: Callable[[Any], str] | None = None


def off_as_zero(choice: str) -> int:
    """Read a `COUNT_OPTIONS` pick as a number.

    Args:
        choice: The saved value of a setting offering `COUNT_OPTIONS`.

    Returns:
        The count, 0 for `OFF`.
    """
    return 0 if choice == OFF else int(choice)


class Result(Enum):
    """How a part ended."""

    DONE = "DONE"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"


class Part:
    """One workflow in a daily run, such as collecting mail."""

    # Shown in the run summary.
    name = ""
    # One line saying what it does, on its single-part task.
    description = ""
    # The fine print behind its single-part task's Instructions button.
    info = ""
    # The Run Order entry the part shares with the parts that run alongside it, such as the Cafe's three. A shared entry gets one on/off
    # switch keyed by `entry_switch`. Empty makes the part its own entry, run whenever it is listed, with no switch.
    entry = ""
    # A shared entry's switch: its label and the line under it.
    entry_switch = ""
    entry_description = ""
    # The labels the part passes to `task.tally`, each a row on its single-part task from the start.
    counts: tuple[str, ...] = ()
    # The part's own settings. Parts read them through `task.part_config()`, so a part run alone sees what Daily Run saved.
    settings: tuple[Setting, ...] = ()
    # Saved values that belong to a setting's row but have none of their own, such as the runs behind a stage list. Config key -> default.
    hidden_settings: dict[str, Any] = {}
    # The settings that have the part spend AP when any is on, which is what Buy AP buys for.
    ap_settings: tuple[str, ...] = ()

    @property
    def run_entry(self) -> str:
        """Name the Run Order entry the part runs under.

        Returns:
            `entry`, or the part's own name when it has none.
        """
        return self.entry or self.name

    def spends_ap(self, config: dict) -> bool:
        """Say whether the part's settings have it spend AP.

        Args:
            config: The settings, from `task.part_config()`.

        Returns:
            True when any of `ap_settings` is on.
        """
        return any(config[key] not in (OFF, False, []) for key in self.ap_settings)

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


class CampaignPart(Part):
    """A part reached through Campaign, which can follow another one without going Home in between."""

    # Where the part's Campaign tile shows a dot when something waits, in frame fractions. None skips the check.
    badge: tuple[float, float] | None = None

    def nothing_on_tile(self, task: BaseBATask) -> bool:
        """Say whether the part's Campaign tile has no dot, logging it when so.

        Args:
            task: The running `DailyRunTask`, on Campaign.

        Returns:
            True when the part has a dot to look for and none shows.
        """
        if not self.badge or task.badge_shown(*self.badge, BADGE_ANY):
            return False
        task.log_info(f"{self.name}: no dot on its tile")
        return True

    def can_start_here(self, task: BaseBATask) -> bool:
        """Say whether the game is on Campaign or a page under it.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True when `task.go(CAMPAIGN)` can get there with Back.
        """
        return task.current_page(CAMPAIGN_PAGES) is not None
