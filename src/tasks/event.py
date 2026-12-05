"""The Event part: spend AP on the player's pick of the running event's Quest stages, sweeping it once it has 3 stars.

Campaign's top-left banner cycles through the running events, and only some have a Quest tab, so the bot opens each in turn and tells
them apart by their schedule line. A stage not yet cleared is fought once with `fight`, and so is each one before it that blocks the way.
"""

import time
from typing import Any

from src.tasks.mission import TAB_BLUE
from src.tasks.mission import TAB_HALF
from src.tasks.mission import TAB_SHARE
from src.tasks.mission import TAB_SWATCH_LEFT
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import EVENT
from src.tasks.sweep import press_until

# Campaign's event banner, top left, which opens the Event page.
BANNER = (0.08, 0.235)
# Half the banner square compared to see the banner change, as a share of frame width.
BANNER_HALF = 0.03
# Mean difference per HSV channel, 0-255, that counts as a new banner. A different event's art moves it far more than this.
BANNER_DIFF = 25
# Seconds to wait for the banner to move on to the next event. It cycles on its own, so no change means one event is running.
BANNER_WAIT = 15
# Events tried before giving up, so a schedule that never reads cannot cycle forever.
MOST_EVENTS = 5
# Above the banner, "3 day(s) remaining", shown only while an event runs.
REMAINING_BOX = (0.02, 0.13, 0.15, 0.17)
# The Event page's "Schedule: 11/23/2026 19:00 - 12/07/2026 18:59" line, which tells events apart.
SCHEDULE_BOX = (0.08, 0.79, 0.47, 0.83)
# The Event page's Quest tab, and the box its label reads in. An event without Quest stages has no such tab.
QUEST_TAB = (0.74, 0.152)
QUEST_LABEL_BOX = (0.68, 0.13, 0.80, 0.18)
# The Event page's back arrow, top left, which returns to Campaign.
BACK = (0.043, 0.05)


def schedule(task: Any) -> str | None:
    """Read the Event page's schedule line.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Returns:
        The line, or None when it does not read.
    """
    return next((text for text in task.read_texts(SCHEDULE_BOX) if "Schedule" in text), None)


def has_quest(task: Any) -> bool:
    """Say whether the open event has a Quest tab.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Returns:
        True when "Quest" reads where the tab's label goes.
    """
    return any("Quest" in text for text in task.read_texts(QUEST_LABEL_BOX))


def quest_tab_open(task: Any) -> bool:
    """Say whether the Quest tab is the open one, from the dark blue fill the open tab has, as Mission's tabs do.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Returns:
        True when the swatch left of the tab's label is `TAB_BLUE`.
    """
    return task.colour_share(QUEST_TAB[0] - TAB_SWATCH_LEFT, QUEST_TAB[1], int(TAB_HALF * task.frame.shape[1]), TAB_BLUE) >= TAB_SHARE


def banner_changed(task: Any, before: Any) -> bool:
    """Wait for Campaign's banner to move on from the event just opened.

    Args:
        task: The running `BaseBATask`, on Campaign.
        before: The banner's HSV patch from before that event was opened, from `hsv_patch`.

    Returns:
        True once the banner differs by `BANNER_DIFF`, False when it did not within `BANNER_WAIT`.
    """
    half = int(BANNER_HALF * task.frame.shape[1])
    start = time.time()
    while time.time() - start < BANNER_WAIT:
        if abs(task.hsv_patch(*BANNER, half).astype(int) - before.astype(int)).mean() >= BANNER_DIFF:
            return True
        task.next_frame()
    return False


def open_quest_event(task: Any) -> bool:
    """Open the running event that has a Quest tab, on that tab, trying each event the banner cycles through.

    Args:
        task: The running `BaseBATask`, on Campaign.

    Returns:
        True on the Event page with the Quest tab open. False on Campaign when no event runs or none has a Quest tab.

    Raises:
        RuntimeError: The Quest tab did not open.
    """
    if not any("remaining" in text for text in task.read_texts(REMAINING_BOX)):
        task.log_info("Event: no event")
        return False
    seen = set()
    for _ in range(MOST_EVENTS):
        before = task.hsv_patch(*BANNER, int(BANNER_HALF * task.frame.shape[1]))
        task.click_through(BANNER, CAMPAIGN, {EVENT})
        line = schedule(task)
        # An unread schedule never matches, so a misread costs a try but cannot end the search early.
        repeat = line is not None and line in seen
        if not repeat and has_quest(task):
            if not quest_tab_open(task) and not press_until(task, QUEST_TAB, lambda: quest_tab_open(task), EVENT):
                raise RuntimeError("the Quest tab did not open")
            return True
        seen.add(line)
        task.click_through(BACK, EVENT, {CAMPAIGN})
        if repeat or not banner_changed(task, before):
            break
    task.log_info("Event: no event with a Quest tab")
    return False
