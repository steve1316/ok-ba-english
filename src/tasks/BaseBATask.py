"""Shared base for every Blue Archive task.

Screen reads use fractions of a 16:9 frame, so one code path serves the Steam client and the emulator.
"""

from ok import BaseTask


class BaseBATask(BaseTask):
    """Base class the Blue Archive tasks share. Holds the page helpers once workflows land."""
