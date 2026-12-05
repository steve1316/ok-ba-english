"""The Mission part: sweep the player's Multi-Sweep list, then the Normal and Hard stages they name, with AP.

The bot never edits a Multi-Sweep list, it only picks the tab and the rounds. A named stage is typed like "24-3 x5" or "Hard 24-3 x3", and
every entry is checked before anything is clicked. Areas and stages are found by reading what is shown, never by trusting the scroll.
"""

import re
from typing import NamedTuple

# A stage entry: an optional "Hard" or "H", the area, a dash, the stage 1-5 or A, and an optional "x" with the runs.
STAGE_ENTRY = re.compile(r"^(?:(hard|h)\s*)?(\d+)\s*-\s*([1-5a])\s*(?:x\s*(\d+))?$", re.IGNORECASE)


class StageEntry(NamedTuple):
    """One stage from the "Mission stages" setting."""

    # True for a Hard stage, which has 3 tries a day.
    hard: bool
    # The area number, such as 24.
    area: int
    # The stage within the area, "1"-"5", or "A" on Normal only.
    stage: str
    # The most sweeps to run. 0 sweeps as many as Max allows.
    runs: int


def parse_stage(text: str) -> StageEntry:
    """Read one typed stage entry, such as "24-3 x5", "Hard 24-3 x3" or "h24-3".

    Args:
        text: One entry from the "Mission stages" setting, as the player typed it.

    Returns:
        The entry.

    Raises:
        ValueError: The entry does not fit the pattern, or names a Hard stage A, which does not exist.
    """
    found = STAGE_ENTRY.match(text.strip())
    if not found or (found.group(1) and found.group(3).upper() == "A"):
        raise ValueError(f"bad Mission stage {text!r}")
    return StageEntry(bool(found.group(1)), int(found.group(2)), found.group(3).upper(), int(found.group(4) or 0))
