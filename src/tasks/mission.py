"""The Mission part: sweep the player's Multi-Sweep list, then the Normal and Hard stages they name, with AP.

The bot never edits a Multi-Sweep list, it only picks the tab and the rounds. A named stage is typed like "24-3 x5" or "Hard 24-3 x3", and
every entry is checked before anything is clicked. Areas and stages are found by reading what is shown, never by trusting the scroll.
"""

import re
from typing import Any
from typing import NamedTuple

from src.tasks.BaseBATask import number
from src.tasks.pages import MISSION_AREA
from src.tasks.pages import MISSION_INFO
from src.tasks.sweep import close_info
from src.tasks.sweep import info_layout
from src.tasks.sweep import press_until
from src.tasks.sweep import press_until_changed
from src.tasks.sweep import sweep

# A stage entry: an optional "Hard" or "H", the area, a dash, the stage 1-5 or A, and an optional "x" with the runs.
STAGE_ENTRY = re.compile(r"^(?:(hard|h)\s*)?(\d+)\s*-\s*([1-5a])\s*(?:x\s*(\d+))?$", re.IGNORECASE)
# A stage label as the game shows it, "30-3" on the area page and "30-3 | Lorenzini Plaza Street" as Mission Info's title.
STAGE_LABEL = re.compile(r"^\d+-[1-5A]\b")
# Campaign's Mission tile, which opens the latest area.
MISSION_TILE = (0.60, 0.33)
# The area page's big area number, left of the area's name. A tighter crop loses area 29.
AREA_NUMBER_BOX = (0.06, 0.245, 0.16, 0.30)
# The area page's arrows. The latest area has no right arrow.
AREA_LEFT = (0.033, 0.50)
AREA_RIGHT = (0.97, 0.50)
# The area page's Normal and Hard tabs.
NORMAL_TAB = (0.627, 0.217)
HARD_TAB = (0.831, 0.218)
# The column of stage labels on the area page. Normal shows 4 rows scrolled to the bottom, Hard all 3.
LABEL_BOX = (0.53, 0.30, 0.60, 0.86)
# Where each Hard row shows "Remaining: N/3". Normal rows show nothing there.
REMAINING_BOX = (0.62, 0.30, 0.80, 0.86)
# A row's Enter button: its x, and how far below the row's label it sits.
ENTER_X = 0.874
ENTER_BELOW = 0.017
# Mission Info's stage title, at y 0.336 on the tall dialog and 0.296 on the short one. The tall one's tab strip reads above it.
INFO_TITLE_BOX = (0.10, 0.27, 0.50, 0.37)
# Mission Info's left arrow, which opens the stage before.
INFO_LEFT = (0.075, 0.50)
# The most left steps from the top visible row, since an area has at most 6 stages.
INFO_STEPS = 5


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


def area_shown(task: Any) -> int | None:
    """Read the area the area page shows.

    Args:
        task: The running `BaseBATask`, on the Mission area page.

    Returns:
        The area number, or None when it did not read.
    """
    return number(task.read_texts(AREA_NUMBER_BOX))


def info_title(task: Any) -> str | None:
    """Read which stage Mission Info is open on.

    Args:
        task: The running `BaseBATask`, on Mission Info.

    Returns:
        The stage label, such as "30-3", or None when the title did not read.
    """
    found = (STAGE_LABEL.match(text) for text in task.read_texts(INFO_TITLE_BOX))
    return next((match.group(0) for match in found if match), None)


def go_area(task: Any, area: int):
    """Step the area page's arrows until it shows `area`, checking the number after each step.

    Args:
        task: The running `BaseBATask`, on the Mission area page.
        area: The area wanted, from a stage entry.

    Raises:
        RuntimeError: The number did not read, or an arrow did not move it, so there is no such area.
    """
    shown = area_shown(task)
    while shown != area:
        if shown is None:
            raise RuntimeError("could not read the area number")
        moved = press_until_changed(task, AREA_RIGHT if area > shown else AREA_LEFT, lambda: area_shown(task), MISSION_AREA)
        if moved in (None, shown):
            raise RuntimeError(f"no area {area}, the shown one is {shown}")
        shown = moved


def open_tab(task: Any, hard: bool):
    """Click the Normal or Hard tab and wait until the rows show it, Hard rows being the ones with "Remaining".

    Args:
        task: The running `BaseBATask`, on the Mission area page.
        hard: True for the Hard tab, from a stage entry.

    Raises:
        RuntimeError: The rows still showed the other tab after two clicks.
    """
    shows_hard = lambda: any("Remaining" in text for text in task.read_texts(REMAINING_BOX))
    if not press_until(task, HARD_TAB if hard else NORMAL_TAB, lambda: shows_hard() == hard, MISSION_AREA):
        raise RuntimeError(f"the {'Hard' if hard else 'Normal'} tab did not open")


def open_stage(task: Any, area: int, stage: str):
    """Open Mission Info on a stage of the shown tab, from its row, or from the top row and Mission Info's left arrow when it is scrolled off.

    Args:
        task: The running `BaseBATask`, on the Mission area page with the stage's tab open.
        area: The stage's area, already shown.
        stage: The stage within it, "1"-"5" or "A".

    Raises:
        RuntimeError: No rows read, or the title never named the stage within `INFO_STEPS`. Mission Info is closed first in that case.
    """
    label = f"{area}-{stage}"
    rows = {box.name: task.box_centre(box)[1] for box in task.read_boxes(LABEL_BOX) if STAGE_LABEL.match(box.name)}
    if not rows:
        raise RuntimeError("no stage rows read")
    task.click_through((ENTER_X, rows.get(label, min(rows.values())) + ENTER_BELOW), MISSION_AREA, {MISSION_INFO})
    shown = info_title(task)
    for _ in range(INFO_STEPS):
        if shown == label:
            return
        stepped = press_until_changed(task, INFO_LEFT, lambda: info_title(task), MISSION_INFO)
        if stepped in (None, shown):
            break
        shown = stepped
    if shown != label:
        close_info(task, info_layout(task), MISSION_AREA)
        raise RuntimeError(f"no stage {label}")


def sweep_stage(task: Any, entry: StageEntry) -> int:
    """Find a named stage and sweep it with AP, as many times as Max allows or `entry.runs` when that is fewer.

    Args:
        task: The running `BaseBATask`, on the Mission area page.
        entry: The stage, from `parse_stage`.

    Returns:
        How many times it was swept, 0 when there was nothing to sweep. The part ends back on the area page.

    Raises:
        RuntimeError: The area, tab or stage was not found, or `sweep` refused the stage. The message starts with the stage's name.
    """
    name = f"{'Hard ' if entry.hard else ''}{entry.area}-{entry.stage}"
    try:
        go_area(task, entry.area)
        open_tab(task, entry.hard)
        open_stage(task, entry.area, entry.stage)
        count = sweep(task, "AP", entry.runs, any_amount=True, closes_to=MISSION_AREA)
    except RuntimeError as err:
        raise RuntimeError(f"{name}: {err}") from err
    if not count:
        task.log_info(f"Mission: {name}: nothing to sweep")
    return count
