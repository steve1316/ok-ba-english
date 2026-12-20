"""Sweep a stage from its Mission Info: Max, Start Sweep, the Notice, Skip and the summary, then back to the page it opened from.

Bounty, Scrimmage and Commissions all open the same Mission Info, Notice and Sweep Complete screens, so they share `TicketSweepPart`. Mission
stages also open a taller Mission Info with every button lower, which `sweep` tells apart by its title. It refuses a stage short of 3 stars
and confirms the Notice only when it names what is spent and the count.
"""

import re
import time
from typing import Any
from typing import Callable
from typing import NamedTuple

from src.tasks.BaseBATask import RETRY_AFTER
from src.tasks.BaseBATask import number
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import MISSION_INFO_BOX
from src.tasks.pages import SKIP_BOX
from src.tasks.pages import STAGE_LIST
from src.tasks.pages import SUMMARY_CONFIRM_BOX
from src.tasks.pages import SWEEP_CONFIRM
from src.tasks.pages import SWEEP_DONE
from src.tasks.pages import SWEEP_NOTICE
from src.tasks.pages import SWEEP_SKIP
from src.tasks.parts import OFF
from src.tasks.parts import CampaignPart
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
PLUS = (0.793, 0.418)
# Seconds between the count's plus or minus presses, and the wait after the last one before the count is read.
STEP_GAP = 0.25
STEP_SETTLE = 0.5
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
# Sweep Complete by its title or either of its buttons, so any one of them says the sweep started.
SWEEP_SUMMARY = {SWEEP_DONE, SWEEP_SKIP, SWEEP_CONFIRM}
SUMMARY_CONFIRM = (0.50, 0.81)
# Seconds from the Notice's Confirm to the summary, loading screens and reward animation included.
SWEEP_TIMEOUT = 60
# A "Mission Info" title centred above this y is the tall dialog's, at 0.149. The short dialog's sits at 0.191.
TALL_ABOVE = 0.17


class CountButtons(NamedTuple):
    """A sweep count's buttons and the box it reads in."""

    # The Max button, which sets the count to all the tickets or AP allow.
    max: tuple[float, float]
    # The minus button, which lowers the count by one.
    minus: tuple[float, float]
    # The plus button, which raises the count by one.
    plus: tuple[float, float]
    # The count between the minus and plus buttons.
    box: tuple[float, float, float, float]


class InfoLayout(NamedTuple):
    """Where one size of Mission Info puts its stars and buttons."""

    # The three objective stars, yellow once earned.
    stars: tuple[tuple[float, float], ...]
    # The count's buttons and box.
    count: CountButtons
    # The Start Sweep button.
    start_sweep: tuple[float, float]
    # The X, top right.
    close_x: tuple[float, float]


# The short Mission Info, which Bounty, Scrimmage, Commissions and a Mission stage without Concentrated Command tabs open.
SHORT = InfoLayout(STARS, CountButtons(MAX, MINUS, PLUS, COUNT_BOX), START_SWEEP, CLOSE_X)
# The tall Mission Info of a Mission stage with Concentrated Command tabs, measured on Hard 30-3 and Normal 30-5.
TALL = InfoLayout(((0.128, 0.551), (0.128, 0.598), (0.128, 0.644)), CountButtons((0.846, 0.456), (0.669, 0.456), (0.793, 0.456), (0.68, 0.43, 0.78, 0.49)),
                  (0.73, 0.603), (0.88, 0.152))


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


def info_layout(task: Any) -> InfoLayout:
    """Say which size of Mission Info is open, from where its title sits.

    Args:
        task: The running `BaseBATask`, on Mission Info.

    Returns:
        `TALL` when the title sits above `TALL_ABOVE`, else `SHORT`.
    """
    # OCR boxes split the title into "Mission" and "Info".
    title = next((box for box in task.read_boxes(MISSION_INFO_BOX) if box.name.startswith("Mission")), None)
    return TALL if title and task.box_centre(title)[1] < TALL_ABOVE else SHORT


def stars_earned(task: Any, layout: InfoLayout = SHORT) -> int:
    """Count the objective stars Mission Info shows as earned.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        layout: The open dialog's layout, from `info_layout`.

    Returns:
        How many of the layout's stars read yellow, 0-3.
    """
    return sum(star_lit(task, x, y, STAR_HALF, STAR_SHARE) for x, y in layout.stars)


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


def press_until(task: Any, point: tuple[float, float], check: Callable[[], bool], page: str, retry_if: Callable[[], bool] | None = None) -> bool:
    """Click a button until `check` passes, clicking once more if it has not passed within `RETRY_AFTER`.

    Args:
        task: The running `BaseBATask`, on `page`.
        point: The button, such as a tab.
        check: Says whether the click landed, from the current frame.
        page: The page the button is on, which a stray popup is cleared back to between checks.
        retry_if: Says whether the first click was dropped, so the second may be sent. None always sends it. Without it, `check` gets
            the same time again with no second click.

    Returns:
        True once `check` passed, False when it did not within two rounds of `RETRY_AFTER`.
    """
    for attempt in range(2):
        if not attempt or retry_if is None or retry_if():
            task.click_relative(*point)
        clicked_at = time.time()
        while time.time() - clicked_at < RETRY_AFTER:
            task.next_frame()
            task.wait_any({page}, hold=0)
            if check():
                return True
    return False


def press_until_changed(task: Any, point: tuple[float, float], read: Callable[[], Any], page: str) -> Any:
    """Click a button and read the value it sets, through `press_until`.

    Args:
        task: The running `BaseBATask`, on `page`.
        point: The button, such as a count's Max or an area arrow.
        read: Reads the value off the current frame, None when it does not read.
        page: The page the value shows on.

    Returns:
        The new value. The value from before, which is None when it did not read either, when no frame read a new one.
    """
    before = read()
    latest = before

    def moved() -> bool:
        """Read the value, and say whether it is a new one.

        Returns:
            True when the value read and differs from `before`.
        """
        nonlocal latest
        latest = read()
        return latest is not None and latest != before

    return latest if press_until(task, point, moved, page) else before


def press_count(task: Any, point: tuple[float, float], buttons: CountButtons) -> int | None:
    """Click a sweep count button and read the count it sets, through `press_until_changed`.

    Args:
        task: The running `BaseBATask`, on the count's page.
        point: The button, `buttons.max`, `buttons.minus` or `buttons.plus`.
        buttons: The count's buttons and box.

    Returns:
        The count after the clicks, or the one from before when it did not move.
    """
    count = press_until_changed(task, point, lambda: number(task.read_texts(buttons.box)), MISSION_INFO)
    task.step(f"Sweep count reads {count}")
    return count


def set_count(task: Any, buttons: CountButtons, limit: int, cost: int = 0) -> int | None:
    """Set the count to `limit` the way that takes fewer presses: plus from where it starts, or Max and then minus.

    Only a caller that gives `cost` can be sent up with plus, since that needs to know what Max would set. The presses go `STEP_GAP` apart
    and the count is read after the last one, then any press the game dropped is made up one at a time.

    Args:
        task: The running `BaseBATask`, on the count's page.
        buttons: The count's buttons and box.
        limit: The most to set, from the part's setting. 0 keeps Max.
        cost: The AP one sweep takes, from the caller. 0 when unknown, which always starts at Max.

    Returns:
        The count set. None or 0 when Max left nothing, since the game's dimmed 0 never reads.

    Raises:
        RuntimeError: Plus or minus did not move the count or lost it. Nothing is closed.
    """
    count = number(task.read_texts(buttons.box)) if limit and cost else None
    have = owned(task, AP_BOX) if count and count <= limit else None
    top = have // cost if have is not None else 0
    if have is not None:
        task.step(f"Read {have} AP, so Max would be {top}")
    # Going up takes `limit - count` presses. Going down takes one for Max, then `top - limit`.
    up = have is not None and limit <= top and limit - count <= 1 + top - limit
    if not up:
        count = press_count(task, buttons.max, buttons)
    if not count or not limit or count == limit or (count < limit and not up):
        return count
    for _ in range(abs(limit - count)):
        task.click_relative(*(buttons.plus if up else buttons.minus))
        task.sleep(STEP_GAP)
    task.sleep(STEP_SETTLE)
    task.next_frame()
    # One frame can miss the number, so it gets a moment to read.
    before, count = count, task.wait_until(lambda: number(task.read_texts(buttons.box)), time_out=RETRY_AFTER, settle_time=0)
    task.step(f"Sweep count reads {count}")
    if count is None:
        raise RuntimeError(f"sweep count lost after {before}")
    while count != limit:
        stepped = press_count(task, buttons.plus if count < limit else buttons.minus, buttons)
        if stepped in (None, count):
            raise RuntimeError(f"sweep count stuck at {count}")
        count = stepped
    return count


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
    # OCR can read the count's leading digits twice, as "Sweep 1 13" for 13, so one such stray token is let through.
    digits = str(count)
    stray = "|".join(digits[:end] for end in range(1, len(digits) + 1))
    return bool(re.search(spend, text) and re.search(rf"Sweep (?:(?:{stray}) )?{count}(?!\d| \d)", text))


def close_info(task: Any, layout: InfoLayout = SHORT, closes_to: str = STAGE_LIST):
    """Close Mission Info back to the page it opened from.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        layout: The open dialog's layout, from `info_layout`.
        closes_to: The page under Mission Info, the Stage List or the Mission area page.
    """
    task.click_through(layout.close_x, MISSION_INFO, {closes_to})


def sweep(task: Any, ticket: str, limit: int = 0, any_amount: bool = False, closes_to: str = STAGE_LIST, cost: int = 0) -> int:
    """Sweep the open stage as many times as Max allows, or `limit` times when that is fewer, then close Mission Info.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        ticket: What a sweep spends as the Notice names it, such as "Bounty Ticket" or "AP". The Notice must name it before Confirm.
        limit: The most sweeps to run, from the part's setting. 0 sweeps as many as Max allows.
        any_amount: Passed to `notice_matches`, True when the Notice names the total cost rather than the count.
        closes_to: The page under Mission Info, the Stage List or the Mission area page.
        cost: Passed to `set_count`, the AP one sweep takes, or 0 when unknown.

    Returns:
        How many times the stage was swept. 0 when Max left nothing to sweep.

    Raises:
        RuntimeError: The stage is not 3-starred, the count would not step, or the Notice did not name `ticket` and the
            count. Mission Info is closed first.
    """
    layout = info_layout(task)
    if stars_earned(task, layout) < 3:
        close_info(task, layout, closes_to)
        raise RuntimeError("needs 3 stars to sweep")
    try:
        count = set_count(task, layout.count, limit, cost)
    except RuntimeError:
        close_info(task, layout, closes_to)
        raise
    # The game's 0 is dimmed and OCR never reads it (frame 02 at 17 AP), so a count that never read is 0 rather than a miss.
    if not count:
        close_info(task, layout, closes_to)
        return 0
    task.click_through(layout.start_sweep, MISSION_INFO, {SWEEP_NOTICE})
    text = " ".join(task.read_texts(NOTICE_BODY_BOX))
    if not notice_matches(text, count, ticket, any_amount):
        task.click_through(NOTICE_CANCEL, SWEEP_NOTICE, {MISSION_INFO})
        close_info(task, layout, closes_to)
        raise RuntimeError(f"sweep notice read {text!r}")
    task.step(f"Sweeping {count} time(s)")
    task.click_through(NOTICE_CONFIRM, SWEEP_NOTICE, SWEEP_SUMMARY)
    skip_to_summary(task)
    task.click_through(SUMMARY_CONFIRM, SWEEP_CONFIRM, {MISSION_INFO})
    close_info(task, layout, closes_to)
    return count


class TicketSweepPart(CampaignPart):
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

    @property
    def counts(self) -> tuple[str, ...]:
        """Name the part's count rows.

        Returns:
            The place setting's last word, such as "Location", then what `run` counts.
        """
        return self.settings[0].key.split()[-1], "Sweeps" if self.any_amount else "Tickets used"

    def run(self, task) -> Result:
        """Open the picked place and sweep its latest 3-starred stage. The part ends on the Stage List.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when anything was swept. SKIPPED when the place is `OFF`, the tile has no dot, there was none of `ticket`, or Max left nothing.

        Raises:
            RuntimeError: The setting names an unknown place, the stock did not read, no stage is 3-starred, or `sweep` refused the stage.
        """
        setting = self.settings[0].key
        name = task.part_config()[setting]
        if name == OFF:
            task.log_info(f"{self.name}: {setting} is {OFF}")
            return Result.SKIPPED
        if name not in self.places:
            raise RuntimeError(f"unknown {setting} {name!r}")
        task.go(CAMPAIGN)
        if self.nothing_on_tile(task):
            return Result.SKIPPED
        task.click_through(self.tile, CAMPAIGN, {self.select_page})
        stock = owned(task, self.stock_box)
        task.step(f"{self.name}: read {stock} {self.ticket} owned")
        if stock is None:
            raise RuntimeError(f"could not read {self.ticket}s")
        if stock == 0:
            task.log_info(f"{self.name}: no {self.ticket}")
            return Result.SKIPPED
        task.tally(setting.split()[-1], name)
        task.step(f"{self.name}: opening {name}")
        task.click_through(self.places[name], self.select_page, {STAGE_LIST})
        latest = latest_enter(task)
        if latest is None:
            raise RuntimeError("no 3-starred stage")
        task.click_through(latest, STAGE_LIST, {MISSION_INFO})
        limit = task.part_config()[self.limit_setting] if self.limit_setting else 0
        count = sweep(task, self.ticket, limit, self.any_amount)
        if not count:
            task.log_info(f"{self.name}: nothing to sweep at {name}")
            return Result.SKIPPED
        if self.any_amount:
            task.tally("Sweeps", count, f"{count} sweep(s)")
        else:
            task.tally("Tickets used", f"{count}/{stock}", f"{count}/{stock} tickets used")
        task.step(f"{self.name}: swept {count} at {name}")
        return Result.DONE
