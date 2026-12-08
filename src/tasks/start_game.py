"""Bring Blue Archive from its title screen to a lobby that has stopped throwing login popups.

Players start the game themselves, since `start_exe` is off, so this only has to tap through the title screen and the login popups, and
wake a lobby the game hid after sitting idle.
A run that finds the game already on a known page skips it. Adapted from BAAH's `EnterGame` (MIT).
"""

import time

from src.tasks.pages import LOBBY
from src.tasks.pages import PAGES
from src.tasks.parts import Part
from src.tasks.parts import Result

# Seconds from the title screen to the lobby, loading screens not counted.
START_TIMEOUT = 120
# Seconds the lobby must show clear of popups after a login before it counts. The monthly-pass reward lands 3+ s after the Notice closes.
LOBBY_HOLD = 5
# A spot of bare art on the lobby's right side, where a tap brings back the UI the game hid after sitting idle.
IDLE_TAP = (0.9, 0.45)
# Seconds a screen must go unnamed before it is taken for that idle lobby, which shows nothing to read.
IDLE_TAP_AFTER = 5
# Longest gap in seconds between two unnamed frames that still counts as one stretch of them.
MISS_GAP = 2
# Seconds an idle lobby gets to show after the tap the run opens with, before the screen is taken for a game still starting.
WAKE_TIMEOUT = 3


class StartGamePart(Part):
    """Reach the lobby after a game start. First in `PARTS`, so every later part starts in a settled game."""

    name = "Start Game"
    description = "Taps through the title screen and login popups to a settled Lobby."
    info = "Skipped when the game is already past the Lobby. Start the game yourself first."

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
            task: The running `DailyRunTask`, or a single-part task starting the game first.

        Returns:
            SKIPPED when the game was already on a page past the lobby. DONE once the lobby held: briefly when it was up or only idle,
            and for `LOBBY_HOLD` after anything else.

        Raises:
            TimeoutError: The lobby did not settle within `START_TIMEOUT`.
        """
        page = task.current_page()
        if page in PAGES.keys() - {LOBBY}:
            return Result.SKIPPED
        if page == LOBBY:
            task.wait_any({LOBBY}, START_TIMEOUT)
            return Result.DONE
        if page in (None, "lobby_idle"):
            # A lobby left idle hides its UI and shows nothing to read, so it is tapped at once. The wait presses a restore button itself.
            if page is None:
                task.click_relative(*IDLE_TAP)
            try:
                task.wait_any({LOBBY}, WAKE_TIMEOUT)
                return Result.DONE
            except TimeoutError:
                task.log_info(f"{self.name}: no lobby yet, waiting for the game to start")
        unnamed_since = missed_at = 0.0

        def wake():
            """Tap once the screen has gone unnamed for `IDLE_TAP_AFTER`, since only an input brings an idle lobby back."""
            nonlocal unnamed_since, missed_at
            now = time.time()
            if now - missed_at > MISS_GAP:
                unnamed_since = now
            missed_at = now
            if now - unnamed_since >= IDLE_TAP_AFTER:
                task.click_relative(*IDLE_TAP)
                unnamed_since = now

        task.wait_any({LOBBY}, START_TIMEOUT, on_miss=wake, hold=LOBBY_HOLD)
        return Result.DONE
