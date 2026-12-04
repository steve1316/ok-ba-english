"""Sweep a stage from its Mission Info: Max, Start Sweep, the Notice, Skip and the summary, then back to the Stage List.

Bounty, Scrimmage and Commissions all open the same Mission Info, Notice and Sweep Complete screens, so each opens its own stage and
calls `sweep`. The Sweep Complete window grows into its final layout as its animation ends, and a tap at the old Skip spot then opens an
item tooltip, so Skip is clicked only where OCR reads it on that frame.
"""

import re
import time
from typing import Any

import cv2
import numpy as np

from src.tasks.BaseBATask import RETRY_AFTER
from src.tasks.item_shop import number
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import STAGE_LIST
from src.tasks.pages import SWEEP_DONE
from src.tasks.pages import SWEEP_NOTICE

# "Tickets Owned N/6", top left of Bounty's Location Select and Scrimmage's Academy Select. N can pass the daily cap.
TICKETS_BOX = (0.04, 0.12, 0.24, 0.17)
TICKETS = re.compile(r"(\d+)\s*/\s*\d+")
# The Stage List's Enter buttons, all at x 0.873. The list opens scrolled to the latest 3-starred stage, the bottom-most one shown.
ENTER_BOX = (0.80, 0.18, 0.95, 0.95)
# Mission Info's three objective stars, yellow once earned.
STARS = ((0.128, 0.508), (0.128, 0.556), (0.128, 0.602))
# Half a star patch's side, as a fraction of frame width.
STAR_HALF = 0.01
# Share of a star patch that must be yellow. An earned star reads 0.23-0.27 at 1920x1080 and 1280x720, the plain panel 0.
STAR_SHARE = 0.10
MAX = (0.845, 0.417)
COUNT_BOX = (0.68, 0.39, 0.78, 0.45)
START_SWEEP = (0.73, 0.563)
CLOSE_X = (0.88, 0.195)
# The Notice's body, "Use 15 Bounty Ticket to Sweep 15" over "time(s)?".
NOTICE_BODY_BOX = (0.30, 0.41, 0.70, 0.51)
NOTICE_CONFIRM = (0.598, 0.70)
NOTICE_CANCEL = (0.40, 0.70)
# Where "Skip" shows while Sweep Complete animates the rewards.
SKIP_BOX = (0.40, 0.67, 0.60, 0.75)
# Where "Confirm" shows once Sweep Complete reaches its final layout.
SUMMARY_CONFIRM_BOX = (0.42, 0.78, 0.58, 0.84)
SUMMARY_CONFIRM = (0.50, 0.81)
# Seconds from the Notice's Confirm to the summary, loading screens and reward animation included.
SWEEP_TIMEOUT = 60


def tickets_owned(task: Any) -> int | None:
    """Read how many tickets the player owns, from "Tickets Owned N/6".

    Args:
        task: The running `BaseBATask`, on Bounty's Location Select or Scrimmage's Academy Select.

    Returns:
        N, or None when the line did not read.
    """
    found = TICKETS.search(" ".join(task.read_texts(TICKETS_BOX)))
    return int(found.group(1)) if found else None


def latest_enter(task: Any) -> tuple[float, float] | None:
    """Find the Enter button of the latest stage on the Stage List.

    Args:
        task: The running `BaseBATask`, on a Stage List.

    Returns:
        The bottom-most Enter's centre in frame fractions, or None when no Enter reads.
    """
    height, width = task.frame.shape[:2]
    enters = [box for box in task.read_boxes(ENTER_BOX) if box.name == "Enter"]
    if not enters:
        return None
    x, y = max(enters, key=lambda box: box.y).center()
    return x / width, y / height


def stars_earned(task: Any) -> int:
    """Count the objective stars Mission Info shows as earned.

    Args:
        task: The running `BaseBATask`, on Mission Info.

    Returns:
        How many of `STARS` read yellow, 0-3.
    """
    half = int(STAR_HALF * task.frame.shape[1])
    shares = []
    for x, y in STARS:
        patch = task.hsv_patch(x, y, half)
        shares.append(np.count_nonzero(cv2.inRange(patch, (15, 100, 150), (35, 255, 255))) / (patch.shape[0] * patch.shape[1]))
    return sum(share >= STAR_SHARE for share in shares)


def skip_to_summary(task: Any):
    """Wait from the Notice's Confirm until the summary's Confirm shows, clicking Skip on the way.

    Args:
        task: The running `BaseBATask`, just after the Notice's Confirm.

    Raises:
        TimeoutError: The summary did not show within `SWEEP_TIMEOUT`.
    """
    start = time.time()
    skipped_at = 0.0
    while not (task.current_page({SWEEP_DONE}) == SWEEP_DONE and "Confirm" in task.read_texts(SUMMARY_CONFIRM_BOX)):
        now = time.time()
        skip = next((box for box in task.read_boxes(SKIP_BOX) if box.name == "Skip"), None)
        if skip and now - skipped_at > RETRY_AFTER:
            x, y = skip.center()
            task.click_relative(x / task.frame.shape[1], y / task.frame.shape[0])
            skipped_at = now
        if now - start > SWEEP_TIMEOUT:
            raise TimeoutError(f"no sweep summary after {SWEEP_TIMEOUT}s")
        task.next_frame()


def close_info(task: Any):
    """Close Mission Info back to the Stage List.

    Args:
        task: The running `BaseBATask`, on Mission Info.
    """
    task.click_through(CLOSE_X, MISSION_INFO, {STAGE_LIST})


def sweep(task: Any, ticket: str) -> int:
    """Sweep the open stage as many times as Max allows, then go back to the Stage List.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        ticket: What a sweep spends as the Notice names it, such as "Bounty Ticket". The Notice must name it before Confirm.

    Returns:
        How many times the stage was swept. 0 when Max left nothing to sweep.

    Raises:
        RuntimeError: The stage is not 3-starred, or the Notice did not name `ticket` and the count. Mission Info is closed first.
    """
    if stars_earned(task) < 3:
        close_info(task)
        raise RuntimeError("needs 3 stars to sweep")
    task.click_relative(*MAX)
    task.next_frame()
    task.wait_any({MISSION_INFO})
    count = number(task.read_texts(COUNT_BOX))
    if not count:
        close_info(task)
        return 0
    task.click_through(START_SWEEP, MISSION_INFO, {SWEEP_NOTICE})
    text = " ".join(task.read_texts(NOTICE_BODY_BOX))
    if f"{count} {ticket}" not in text or f"Sweep {count}" not in text:
        task.click_relative(*NOTICE_CANCEL)
        task.next_frame()
        task.wait_any({MISSION_INFO})
        close_info(task)
        raise RuntimeError(f"sweep notice read {text!r}")
    task.click_relative(*NOTICE_CONFIRM)
    skip_to_summary(task)
    task.click_through(SUMMARY_CONFIRM, SWEEP_DONE, {MISSION_INFO})
    close_info(task)
    return count
