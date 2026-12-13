"""One task per Daily Run part, so a part can be run on its own while it is built or tested.

Each task starts the game first, then runs its one part, showing that part's settings, which are Daily Run's own values. Unlike Daily Run,
it lets an exception reach the executor, which shows it with its screenshot. The class names are fixed, since the MCP bridge is keyed by them.
"""

from collections.abc import Callable
from collections.abc import Iterator
from collections.abc import MutableMapping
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


class SharedSettings(MutableMapping):
    """One part's settings as a single-part task shows them: a window onto Daily Run's config, so there is one saved value for both."""

    def __init__(self, source: Callable[[], Any], defaults: dict):
        """Take the keys to show.

        Args:
            source: Returns Daily Run's config. Called on each use, since the config loads after the tasks are built.
            defaults: The part's setting keys and their default values, in the order the card shows them.
        """
        self.source = source
        self.defaults = defaults

    def __getitem__(self, key: str) -> Any:
        """Read one of the part's settings.

        Args:
            key: The config key.

        Returns:
            Daily Run's saved value.

        Raises:
            KeyError: The key is not one of this part's.
        """
        if key not in self.defaults:
            raise KeyError(key)
        return self.source()[key]

    def __setitem__(self, key: str, value: Any):
        """Save a setting to Daily Run's config.

        Args:
            key: The config key.
            value: The new value, from the settings card or the MCP bridge.
        """
        self.source()[key] = value

    def __delitem__(self, key: str):
        """Refuse to drop a setting, which would take it from Daily Run.

        Args:
            key: The config key.

        Raises:
            TypeError: Always.
        """
        raise TypeError(f"{key} belongs to Daily Run")

    def __iter__(self) -> Iterator[str]:
        """List the part's setting keys.

        Returns:
            An iterator over the keys.
        """
        return iter(self.defaults)

    def __len__(self) -> int:
        """Count the part's settings.

        Returns:
            How many there are.
        """
        return len(self.defaults)

    def has_user_config(self) -> bool:
        """Tell ok-script's settings card there are rows to show.

        Returns:
            True.
        """
        return True

    def get_default(self, key: str) -> Any:
        """Give a setting's default, which the card's editors ask for.

        Args:
            key: The config key.

        Returns:
            The default value, or None for another key.
        """
        return self.defaults.get(key)

    def reset_to_default(self):
        """Put this part's settings back to their defaults, leaving the rest of Daily Run's alone."""
        for key, value in self.defaults.items():
            self[key] = value


class SinglePartTask(BaseBATask):
    """A one-time task that starts the game, then runs `part` alone, with the part's settings on its card."""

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
        settings = self.part.settings
        self.default_config = {setting.key: setting.default for setting in settings}
        self.config_description = {setting.key: setting.description for setting in settings}
        self.config_type = {setting.key: setting.type for setting in settings if setting.type}
        # For `src.fixes.sections` and `src.fixes.row_hints`, as on Daily Run.
        self.config_info = {setting.key: setting.info for setting in settings}
        self.config_needs = {setting.key: setting.needs for setting in settings if setting.needs}
        self.config_warnings = {setting.key: setting.warn for setting in settings if setting.warn}
        self.config_sections = [(self.part.run_entry, list(self.default_config))] if settings else []
        self.config_section_icons = {title: game_art(title) for title, _ in self.config_sections}
        self.group_name = SINGLE_GROUP
        self.icon = game_art(self.name)
        self.group_icon = two_tone("parts")

    def load_config(self):
        """Show Daily Run's values for the part's settings, or load an empty config for a part without any."""
        if not self.default_config:
            super().load_config()
            return
        self.config = SharedSettings(self.part_config, {**self.default_config, **self.part.hidden_settings})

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


class RunBuyAP(SinglePartTask):
    """Run Buy AP alone."""

    part = PARTS_BY_NAME["Buy AP"]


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
