"""Bring Blue Archive to the Lobby.

A stub until the core-loop branch ports BAAH's `EnterGame` flow. It only confirms a frame can be read.
"""

from typing import Any

from src.tasks.BaseBATask import BaseBATask


class StartGameTask(BaseBATask):

    def __init__(self, *args: Any, **kwargs: Any):
        """Name the task for the GUI.

        Args:
            *args: Passed through to `BaseTask` by the framework.
            **kwargs: Passed through to `BaseTask` by the framework.
        """
        super().__init__(*args, **kwargs)
        self.name = "Start Game"
        self.description = "Launch or attach to Blue Archive and wait for the Lobby"

    def run(self):
        """Check the emulator display, then read one frame and log its size."""
        self.check_display()
        frame = self.next_frame()
        self.log_info(f"connected, frame is {frame.shape[1]}x{frame.shape[0]}")
