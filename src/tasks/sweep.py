"""Sweep a stage from its Mission Info: Max, Start Sweep, the Notice, Skip and the summary, then back to the Stage List.

Bounty, Scrimmage and Commissions all open the same Mission Info, Notice and Sweep Complete screens, so they share `TicketSweepPart`. `sweep`
refuses a stage short of 3 stars and confirms the Notice only when it names what is spent and the count.
"""

import re
import time
from typing import Any

from src.tasks.BaseBATask import RETRY_AFTER
from src.tasks.BaseBATask import number
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import STAGE_LIST
from src.tasks.pages import SWEEP_DONE
from src.tasks.pages import SWEEP_NOTICE
from src.tasks.parts import Part
from src.tasks.parts import Result

# "Tickets Owned N/6", top left of Bounty's Location Select and Scrimmage's Academy Select. N can pass the daily cap.
TICKETS_BOX = (0.04, 0.12, 0.24, 0.17)
TICKETS = re.compile(r"(\d+)\s*/\s*\d+")
# The top bar's AP, "139/240", which Commissions spends instead of tickets. N can pass the cap.
AP_BOX = (0.37, 0.005, 0.47, 0.06)
# The Stage List's Enter buttons, all at x 0.873.
ENTER_BOX = (0.80, 0.18, 0.95, 0.95)
# A Stage List row's three stars: their x, and how far below the row's Enter centre they sit, the same on Bounty and Scrimmage lists.
ROW_STARS = (0.550, 0.563, 0.576)
ROW_STARS_BELOW = 0.027
# Half a row star patch's side, as a fraction of frame width.
ROW_STAR_HALF = 0.006
# Share of a row star patch that must be yellow. An earned star reads 0.43-0.56 at 1920x1080 and 1280x720.
ROW_STAR_SHARE = 0.20
# Mission Info's three objective stars, yellow once earned.
STARS = ((0.128, 0.508), (0.128, 0.556), (0.128, 0.602))
# Half a star patch's side, as a fraction of frame width.
STAR_HALF = 0.01
# Share of a star patch that must be yellow. An earned star reads 0.23-0.27 at 1920x1080 and 1280x720, the plain panel 0.
STAR_SHARE = 0.10
# HSV bounds of an earned star's yellow.
STAR_YELLOW = ((15, 100, 150), (35, 255, 255))
# Mission Info's Max button, which sets the sweep count to all the tickets or AP allow.
MAX = (0.845, 0.417)
# Mission Info's minus button, which lowers the sweep count by one.
MINUS = (0.669, 0.418)
# The sweep count between Mission Info's - and + buttons.
COUNT_BOX = (0.68, 0.39, 0.78, 0.45)
# Mission Info's Start Sweep button.
START_SWEEP = (0.73, 0.563)
# Mission Info's X, top right.
CLOSE_X = (0.88, 0.195)
# The Notice's body, "Use 15 Bounty Ticket to Sweep 15" over "time(s)?".
NOTICE_BODY_BOX = (0.30, 0.41, 0.70, 0.51)
NOTICE_CONFIRM = (0.598, 0.70)
NOTICE_CANCEL = (0.40, 0.70)
# Where "Skip" shows while Sweep Complete animates the rewards. The window then grows into its final layout, and a tap at the old Skip
# spot opens an item tooltip, so Skip is clicked only where OCR reads it on that frame.
SKIP_BOX = (0.40, 0.67, 0.60, 0.75)
# Where "Confirm" shows once Sweep Complete reaches its final layout.
SUMMARY_CONFIRM_BOX = (0.42, 0.78, 0.58, 0.84)
SUMMARY_CONFIRM = (0.50, 0.81)
# Seconds from the Notice's Confirm to the summary, loading screens and reward animation included.
SWEEP_TIMEOUT = 60


def owned(task: Any, box: tuple[float, float, float, float] = TICKETS_BOX) -> int | None:
    """Read how many tickets or AP the player owns, from an "N/M" line.

    Args:
        task: The running `BaseBATask`, on a part's select page.
        box: Where the line is, `TICKETS_BOX` for "Tickets Owned N/6" or `AP_BOX` for the top bar's AP.

    Returns:
        N, or None when the line did not read.
    """
    found = TICKETS.search(" ".join(task.read_texts(box)))
    return int(found.group(1)) if found else None


def star_lit(task: Any, x: float, y: float, half: float, share: float) -> bool:
    """Say whether the star at a point reads as earned, from how much of the patch around it is yellow.

    Args:
        task: The running `BaseBATask`.
        x: The star's centre as a fraction of frame width, from `STARS` or `ROW_STARS`.
        y: The star's centre as a fraction of frame height.
        half: Half the patch's side as a fraction of frame width, `STAR_HALF` or `ROW_STAR_HALF`.
        share: The yellow share that counts as earned, `STAR_SHARE` or `ROW_STAR_SHARE`.

    Returns:
        True when at least `share` of the patch is `STAR_YELLOW`.
    """
    return task.colour_share(x, y, int(half * task.frame.shape[1]), STAR_YELLOW) >= share


def latest_enter(task: Any) -> tuple[float, float] | None:
    """Find the Enter button of the latest 3-starred stage on the Stage List, the lowest row whose own stars are all yellow.

    Args:
        task: The running `BaseBATask`, on a Stage List.

    Returns:
        That Enter's centre in frame fractions, or None when no row shows 3 stars.
    """
    centres = sorted((task.box_centre(box) for box in task.read_boxes(ENTER_BOX) if box.name == "Enter"), key=lambda centre: centre[1], reverse=True)
    return next(((x, y) for x, y in centres if all(star_lit(task, star, y + ROW_STARS_BELOW, ROW_STAR_HALF, ROW_STAR_SHARE) for star in ROW_STARS)), None)


def stars_earned(task: Any) -> int:
    """Count the objective stars Mission Info shows as earned.

    Args:
        task: The running `BaseBATask`, on Mission Info.

    Returns:
        How many of `STARS` read yellow, 0-3.
    """
    return sum(star_lit(task, x, y, STAR_HALF, STAR_SHARE) for x, y in STARS)


def skip_to_summary(task: Any):
    """Wait from the Notice's Confirm until the summary's Confirm shows, clicking Skip on the way.

    Args:
        task: The running `BaseBATask`, just after the Notice's Confirm.

    Raises:
        TimeoutError: The summary did not show within `SWEEP_TIMEOUT`.
    """
    start = time.time()
    skipped_at = 0.0
    # Only the summary shows Confirm this low, so Confirm here needs no title check. Skip is read only while it is not up.
    while "Confirm" not in task.read_texts(SUMMARY_CONFIRM_BOX):
        now = time.time()
        skip = next((box for box in task.read_boxes(SKIP_BOX) if box.name == "Skip"), None)
        if skip and now - skipped_at > RETRY_AFTER:
            task.click_relative(*task.box_centre(skip))
            skipped_at = now
        if now - start > SWEEP_TIMEOUT:
            raise TimeoutError(f"no sweep summary after {SWEEP_TIMEOUT}s")
        task.next_frame()


def press_count(task: Any, point: tuple[float, float]) -> int | None:
    """Click a sweep count button and read the count it sets, clicking once more if the count has not moved within `RETRY_AFTER`.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        point: The button, `MAX` or `MINUS`.

    Returns:
        The count after the clicks. The count from before, which is None when it did not read either, when no frame read a new count.
    """
    before = number(task.read_texts(COUNT_BOX))
    for _ in range(2):
        task.click_relative(*point)
        clicked_at = time.time()
        while time.time() - clicked_at < RETRY_AFTER:
            task.next_frame()
            task.wait_any({MISSION_INFO}, hold=0)
            count = number(task.read_texts(COUNT_BOX))
            if count is not None and count != before:
                return count
    return before


def notice_matches(text: str, count: int, ticket: str, any_amount: bool = False) -> bool:
    """Say whether the sweep Notice spends `ticket` for exactly `count` sweeps.

    Args:
        text: The Notice body as read, such as "Use 15 Bounty Ticket to Sweep 15 time(s)?" or "Use 120 AP to Sweep 3 time(s)?".
        count: The sweep count set on Mission Info.
        ticket: What the sweep should spend, from the caller.
        any_amount: True when the Notice names the total cost rather than the count, as AP does. Any whole amount then passes.

    Returns:
        True when the Notice names `ticket` with the right amount, and "Sweep" with `count` as a whole number.
    """
    ticket = re.escape(ticket)
    spend = rf"(?<!\d)\d+ {ticket}(?!\w)" if any_amount else rf"(?<!\d)(?:{count} {ticket}|{ticket} {count}(?!\d))"
    return bool(re.search(spend, text) and re.search(rf"Sweep {count}(?!\d)", text))


def close_info(task: Any):
    """Close Mission Info back to the Stage List.

    Args:
        task: The running `BaseBATask`, on Mission Info.
    """
    task.click_through(CLOSE_X, MISSION_INFO, {STAGE_LIST})


def sweep(task: Any, ticket: str, limit: int = 0, any_amount: bool = False) -> int:
    """Sweep the open stage as many times as Max allows, or `limit` times when that is fewer, then go back to the Stage List.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        ticket: What a sweep spends as the Notice names it, such as "Bounty Ticket" or "AP". The Notice must name it before Confirm.
        limit: The most sweeps to run, from the part's setting. 0 sweeps as many as Max allows.
        any_amount: Passed to `notice_matches`, True when the Notice names the total cost rather than the count.

    Returns:
        How many times the stage was swept. 0 when Max left nothing to sweep.

    Raises:
        RuntimeError: The stage is not 3-starred, minus did not move the count or lost it, or the Notice did not name `ticket` and the
            count. Mission Info is closed first.
    """
    if stars_earned(task) < 3:
        close_info(task)
        raise RuntimeError("needs 3 stars to sweep")
    count = press_count(task, MAX)
    while count and limit and count > limit:
        lowered = press_count(task, MINUS)
        if lowered in (None, count):
            close_info(task)
            raise RuntimeError(f"sweep count stuck at {count}")
        count = lowered
    # The game's 0 is dimmed and OCR never reads it (frame 02 at 17 AP), so a count that never read is 0 rather than a miss.
    if not count:
        close_info(task)
        return 0
    task.click_through(START_SWEEP, MISSION_INFO, {SWEEP_NOTICE})
    text = " ".join(task.read_texts(NOTICE_BODY_BOX))
    if not notice_matches(text, count, ticket, any_amount):
        task.click_through(NOTICE_CANCEL, SWEEP_NOTICE, {MISSION_INFO})
        close_info(task)
        raise RuntimeError(f"sweep notice read {text!r}")
    task.click_through(NOTICE_CONFIRM, SWEEP_NOTICE, {SWEEP_DONE})
    skip_to_summary(task)
    task.click_through(SUMMARY_CONFIRM, SWEEP_DONE, {MISSION_INFO})
    close_info(task)
    return count


class TicketSweepPart(Part):
    """Sweep the latest 3-starred stage of the place its first setting names, as many times as Max allows or `limit_setting` says.

    Subclasses set the four values below, and may change the three after them.
    """

    # The part's tile on Campaign.
    tile: tuple[float, float]
    # The page the tile opens, which shows the tickets owned and lists the places.
    select_page: str
    # Each place's row on that page, keyed by the name the setting offers.
    places: dict[str, tuple[float, float]]
    # What a sweep spends, as its Notice names it.
    ticket: str
    # Where the select page shows how much of `ticket` the player owns.
    stock_box = TICKETS_BOX
    # True when the Notice names the total cost rather than the sweep count.
    any_amount = False
    # The setting that caps the sweeps, 0 meaning Max. None sweeps as many times as Max allows.
    limit_setting: str | None = None

    def run(self, task) -> Result:
        """Open the picked place and sweep its latest 3-starred stage. The part ends on the Stage List.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when anything was swept. SKIPPED when there was none of `ticket`, or Max left nothing to sweep.

        Raises:
            RuntimeError: The setting names an unknown place, the stock did not read, no stage is 3-starred, or `sweep` refused the stage.
        """
        setting = self.settings[0].key
        name = task.part_config()[setting]
        if name not in self.places:
            raise RuntimeError(f"unknown {setting} {name!r}")
        task.go(CAMPAIGN)
        task.click_through(self.tile, CAMPAIGN, {self.select_page})
        stock = owned(task, self.stock_box)
        if stock is None:
            raise RuntimeError(f"could not read {self.ticket}s")
        if stock == 0:
            task.log_info(f"{self.name}: no {self.ticket}")
            return Result.SKIPPED
        task.click_through(self.places[name], self.select_page, {STAGE_LIST})
        latest = latest_enter(task)
        if latest is None:
            raise RuntimeError("no 3-starred stage")
        task.click_through(latest, STAGE_LIST, {MISSION_INFO})
        limit = task.part_config()[self.limit_setting] if self.limit_setting else 0
        count = sweep(task, self.ticket, limit, self.any_amount)
        task.log_info(f"{self.name}: swept {count} at {name}")
        return Result.DONE if count else Result.SKIPPED
