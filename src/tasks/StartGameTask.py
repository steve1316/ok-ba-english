"""Bring Blue Archive from its title screen to a lobby that has stopped throwing login popups.

Players start the game themselves, since `start_exe` is off, so this only has to tap through the title screen and the login popups.
A run that finds the game already on a known page skips it. Adapted from BAAH's `EnterGame` (MIT).
"""

from typing import Any

from src.tasks.BaseBATask import BaseBATask
from src.tasks.pages import LOBBY
from src.tasks.pages import PAGES
from src.tasks.parts import Part
from src.tasks.parts import Result

# Seconds from the title screen to the lobby, loading screens not counted.
START_TIMEOUT = 120
# Seconds the lobby must show clear of popups before it counts. The monthly-pass reward lands 3+ s after the Notice closes.
LOBBY_HOLD = 5


class StartGamePart(Part):
    """Reach the lobby after a game start. First in `PARTS`, so every later part starts in a settled game."""

    name = "Start Game"

    def can_start_here(self, task) -> bool:
        """Start wherever the game is, since a title or loading screen has no way back to the lobby.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            Always True.
        """
        return True

    def run(self, task) -> Result:
        """Wait for a settled lobby, tapping the title screen and clearing login popups on the way.

        Args:
            task: The running `DailyRunTask` or `StartGameTask`.

        Returns:
            SKIPPED when the game was already on a page past the lobby. DONE once the lobby held, from a title screen or a lobby.

        Raises:
            TimeoutError: The lobby did not settle within `START_TIMEOUT`.
        """
        # A bare lobby can still have the Notice or a reward on the way, so only another page shows the player is past them.
        if task.current_page() in PAGES.keys() - {LOBBY}:
            return Result.SKIPPED
        task.wait_any({LOBBY}, START_TIMEOUT, hold=LOBBY_HOLD)
        return Result.DONE


class StartGameTask(BaseBATask):

    def __init__(self, *args: Any, **kwargs: Any):
        """Name the task for the GUI.

        Args:
            *args: Passed through to `BaseTask` by the framework.
            **kwargs: Passed through to `BaseTask` by the framework.
        """
        super().__init__(*args, **kwargs)
        self.name = "Start Game"
        self.description = "Wait for the running game to reach the Lobby"

    def run(self):
        """Check the emulator display, then bring the game to the lobby and log how it went."""
        self.check_display()
        self.lobby_seen = False
        self.log_info(f"Start Game: {StartGamePart().run(self).value}")
