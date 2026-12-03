"""Shared base for every Blue Archive task.

Screen reads use fractions of a 16:9 frame, so one code path serves the Steam client and the emulator.
"""

from typing import Any

from ok import BaseTask


class BaseBATask(BaseTask):

    def __init__(self, *args: Any, **kwargs: Any):
        """Build the task.

        Args:
            *args: Passed through to `BaseTask` by the framework.
            **kwargs: Passed through to `BaseTask` by the framework.
        """
        super().__init__(*args, **kwargs)
