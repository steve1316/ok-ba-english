"""The Cafe parts: claim the Earnings, invite the lowest-ranked student, and pat every student who wants it.

Adapted from BAAH's `CollectPower`, `InviteStudent` and `TouchHead` (MIT). BAAH invites a fixed row and taps five points around
each template hit. Here the invite dialog is read before it is confirmed, and each headpat taps one mark found by its strokes.
"""

import re

import cv2
import numpy as np

from src.tasks.BaseBATask import BADGE_ANY
from src.tasks.BaseBATask import BADGE_YELLOW
from src.tasks.BaseBATask import RETRY_AFTER
from src.tasks.BaseBATask import titled
from src.tasks.pages import CAFE_1
from src.tasks.pages import CAFE_2
from src.tasks.pages import DIALOGS
from src.tasks.pages import EARNINGS_PANEL
from src.tasks.pages import FULL
from src.tasks.pages import INVITE
from src.tasks.pages import LOBBY
from src.tasks.pages import MOMOTALK
from src.tasks.pages import RANK_UP
from src.tasks.pages import REWARD
from src.tasks.pages import SORT
from src.tasks.parts import Part
from src.tasks.parts import Result

# Seconds a Cafe may take to load, from the lobby or from the other Cafe. Its "Tip!" screen is not a known loading screen.
CAFE_LOAD = 30
# The lobby's Cafe button. It opens whichever Cafe was open last.
CAFE_ENTRY = (0.078, 0.945)
# "Move to Cafe No. N", top left.
MOVE = (0.108, 0.141)
# The yellow dot on that button, lit while the other Cafe has students left to pat.
MOVE_DOT = (0.172, 0.119)
# Least yellow share that counts as the dot. It reads 0.12-0.17 lit, and a panned view can put 0.012 of the wall stripe there.
MOVE_DOT_SHARE = 0.06
# Most moves Headpat makes while checking both Cafes, so a mark it cannot reach does not hold the run.
MAX_MOVES = 6
# The free Invitation ticket, and the label above it: "Available for Use", or a cooldown timer. "Bonus Invitation" beside it is paid.
INVITATION = (0.692, 0.905)
INVITATION_LABEL = (0.64, 0.80, 0.75, 0.86)
# The MomoTalk list's sort field, which opens the Sort panel, and the arrow that flips the order.
SORT_FIELD = (0.568, 0.211)
SORT_FIELD_BOX = (0.52, 0.19, 0.62, 0.235)
ARROW = (0.648, 0.211)
ARROW_BOX = (0.63, 0.18, 0.68, 0.24)
# Which way `arrow` reads the arrow: up while the list runs lowest first, down while it runs highest first.
UP = "\u2191"
DOWN = "\u2193"
# The arrow's blue as HSV bounds for `cv2.inRange`, read at hue 103. The menu icon beside it is grey, so only the arrow falls inside.
ARROW_BLUE = ((95, 70, 60), (115, 255, 230))
# Least share of `ARROW_BOX` the blue must fill to count as a drawn arrow. One fills 1.6-1.9% on either client and at 1280x720.
ARROW_SHARE = 0.008
# How many times one half of the arrow's blue must outweigh the other to hold its wide head. Measured at 1.8-2.3x.
HEAD_RATIO = 1.4
# Seconds to keep reading the arrow while it reads neither way, such as on a frame still redrawing.
ARROW_WAIT = 2.0
# The Sort panel's Relationship Rank choice and its Confirm.
RELATIONSHIP = (0.414, 0.443)
SORT_CONFIRM = (0.498, 0.547)
# Each list row's Invite button sits at `INVITE_X`, the first at `FIRST_ROW` and each next one `ROW_GAP` lower. Five show unscrolled.
INVITE_X = 0.602
FIRST_ROW = 0.304
ROW_GAP = 0.109
ROWS = 5
# A row's Cafe tag, name and rank, left of its Invite button: an x range past the pin star, and the reach above and below the button.
ROW_X = (0.335, 0.53)
ROW_UP = 0.045
ROW_DOWN = 0.055
# The invite confirm dialog, read whole before it is confirmed.
DIALOG_BOX = (0.2, 0.15, 0.8, 0.88)
# Words that mean the dialog is not a plain free invite. Pyroxene or Purchase would spend currency.
REFUSE = ("pyroxene", "purchase", "already")
# A row's "No. 2" tag, on a student who is in that Cafe now. The digit may read as a piece of its own.
TAG = re.compile(r"^No\.? ?\d?$")
# Students picked for one invite before giving up, since the list can still reorder just after it opens.
INVITE_TRIES = 3
# The invite flow's dialogs, closed with Esc on the way out.
LIST_DIALOGS = {SORT, INVITE, MOMOTALK}
# The "Cafe Earnings N %" button, bottom right, and the box its fill reads in. One panel claims both Cafes.
EARNINGS = (0.915, 0.92)
EARNINGS_BOX = (0.84, 0.88, 0.99, 0.97)
PERCENT = re.compile(r"(\d+(?:\.\d+)?) ?%")
# The panel's Claim, yellow while there is something to claim and grey after, and its X.
CLAIM = (0.5, 0.73)
PANEL_X = (0.767, 0.205)
# Frame width the headpat mark sizes below were measured at.
MARK_WIDTH = 2137
# HSV range of the mark's yellow strokes.
MARK_LOW = (20, 150, 200)
MARK_HIGH = (32, 255, 255)
# A stroke's pixel area range and its longest side. Each mark is three strokes, a flat ~60x23 one between two ~40x33 ones.
STROKE_AREA = (300, 1100)
STROKE_SIDE = 70
# Most distance from the flat stroke to a short one of the same mark. A mark can lose one short stroke behind furniture.
MARK_REACH = 60
# From the flat stroke's centre to the student's head, where a tap lands.
MARK_TAP = (70, 5)
# Cafe buttons a mark can sit under, as `(x, y, to_x, to_y)`: the top bar, the Move row, the side icons, the expand
# button and the bottom bar. The bottom bar holds the paid Bonus Invitation, so a tap there could spend Pyroxene.
UI_BOXES = ((0, 0, 1, 0.08), (0, 0.08, 0.4, 0.19), (0, 0.19, 0.1, 0.45), (0.9, 0.08, 1, 0.18), (0, 0.84, 1, 1))
# Seconds between one pat and the next. A mark clears about 0.1 s after its tap, so without this the taps run together.
PAT_GAP = 1.0
# Seconds a mark may take to clear after its tap.
PAT_WAIT = 3
# Distance, as a fraction of frame width, inside which a mark counts as the one tapped. A student walks less than this while it clears.
SAME_MARK = 0.05
# Most taps in one view of a Cafe, so a mark that keeps coming back cannot hold the run.
MAX_TAPS = 20
# The views patted in each Cafe: bottom left, right, then left. Each is the `(key, seconds)` holds that pan the camera there from the
# last one. The camera stops at the room's edge, so a 2 second hold crosses the room and each view is the same every run.
PANS = ((("a", 2), ("s", 1)), (("d", 2),), (("a", 2),))
# The emulator's stand-in for each pan key, which it cannot hold: a drag `(x, y, to_x, to_y)` across open floor, against the pan.
DRAGS = {"a": (0.15, 0.5, 0.85, 0.5), "d": (0.85, 0.5, 0.15, 0.5), "s": (0.45, 0.8, 0.45, 0.25)}
# The emulator's views, as `PANS` but in drags: left and down, then right, then left. A drag moves the room only a little, so these are counted
# by drags and not by seconds.
DRAG_PANS = ((("a", 2), ("s", 2)), (("d", 2),), (("a", 2),))
# Seconds each drag takes. On MuMu a 0.31-of-height drag at this speed moved the room 0.063-0.085.
DRAG_TIME = 0.6
# Seconds the finger rests at a drag's end before it lifts, so the camera does not coast on.
DRAG_REST = 0.2
# The pinch that zooms the emulator's Cafe out: two fingers `(x, y, to_x, to_y)` closing in over the room, clear of `UI_BOXES`.
PINCH = ((0.2, 0.5, 0.45, 0.5), (0.8, 0.5, 0.55, 0.5))
# Moves in each pinch. They are sent with no pause between, so more of them make a slower pinch. 400 take about 0.1 s on MuMu.
PINCH_STEPS = 400
# Pinches made at once. One goes from the closest zoom to the widest on MuMu, and the rest are for an emulator that drops some of the moves.
PINCHES = 3
# Where the pinch script is written on the emulator, a folder adb can always write to.
PINCH_SCRIPT = "/data/local/tmp/ok_ba_pinch.txt"
# Wheel notches that zoom the Steam client's Cafe out. 14 go from the closest zoom to the widest, and the rest are spare.
ZOOM_NOTCHES = 18
# Open floor, where a tap brings the Cafe's hidden buttons back.
FLOOR = (0.3, 0.75)
# Most times the "Relationship rank up!" card is tapped after one pat, since a pat can rank up more than once.
RANK_UP_TAPS = 3


def find_marks(frame: np.ndarray) -> list[tuple[float, float]]:
    """Find the headpat marks on a Cafe frame: a fan of yellow strokes beside each student who wants one.

    Each mark is known by its flat middle stroke with a short stroke beside it. Yellow furniture, such as the arcade's star, has no
    flat stroke. Marks are drawn over the room at one size whatever the zoom, so only the frame width scales them.

    Args:
        frame: The BGR frame, from `task.frame`.

    Returns:
        Where to tap each student, in frame fractions.
    """
    height, width = frame.shape[:2]
    size = width / MARK_WIDTH
    mask = cv2.inRange(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV), MARK_LOW, MARK_HIGH)
    count, _, stats, centres = cv2.connectedComponentsWithStats(mask)
    strokes = [(centres[i], stats[i, 2] >= 2 * stats[i, 3]) for i in range(1, count)
               if STROKE_AREA[0] * size ** 2 <= stats[i, 4] <= STROKE_AREA[1] * size ** 2 and max(stats[i, 2:4]) <= STROKE_SIDE * size]
    return [(float(centre[0] + MARK_TAP[0] * size) / width, float(centre[1] + MARK_TAP[1] * size) / height)
            for centre, flat in strokes
            if flat and any(not other_flat and np.hypot(*(centre - other)) < MARK_REACH * size for other, other_flat in strokes)]


def clear_of_ui(point: tuple[float, float]) -> bool:
    """Say whether a tap at a point lands on the room, on screen and not on a Cafe button.

    Args:
        point: A tap point in frame fractions, from `find_marks`.

    Returns:
        True when the point is inside the frame and in none of `UI_BOXES`. A mark half off the edge puts its tap past it, where it never clears.
    """
    x, y = point
    return 0 <= x <= 1 and 0 <= y <= 1 and not any(left <= x <= right and top <= y <= bottom for left, top, right, bottom in UI_BOXES)


def near(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Say whether two tap points are within `SAME_MARK` of each other, so they are one student's mark.

    Args:
        a: One point in frame fractions, from `find_marks`.
        b: The other point in frame fractions.

    Returns:
        True when the points are closer than `SAME_MARK` of the frame width, on a 16:9 frame.
    """
    return np.hypot(a[0] - b[0], (a[1] - b[1]) * 9 / 16) < SAME_MARK


def pan(task, key: str, amount: int):
    """Pan the Cafe's camera one way: hold the key on the Steam client, or drag the floor on the emulator.

    Args:
        task: The running `DailyRunTask`, showing a Cafe.
        key: A pan key from `PANS`.
        amount: Seconds to hold the key on Steam, or drags to make on the emulator, from `PANS` or `DRAG_PANS`.
    """
    if not task.is_adb():
        task.send_key(key, down_time=amount)
        return
    for _ in range(amount):
        task.swipe_relative(*DRAGS[key], duration=DRAG_TIME, settle_time=DRAG_REST)


def zoom_out(task):
    """Zoom the Cafe all the way out, since the pans only cross the room from there: the wheel on Steam, or a pinch on the emulator.

    If it fails, the pans go on at the zoom the Cafe is at.

    Args:
        task: The running `DailyRunTask`, showing a Cafe.
    """
    zoomed = pinch_out(task) if task.is_adb() else task.turn_wheel(-ZOOM_NOTCHES)
    if not zoomed:
        task.log_warning("Could not zoom the Cafe out")


def pinch_out(task) -> bool:
    """Pinch the emulator's Cafe with two fingers. Android's `input` command has one, so this goes through `monkey`, which Android ships with.

    Args:
        task: The running `DailyRunTask`, showing a Cafe on an emulator.

    Returns:
        True when `monkey` sent the pinches. Its output is logged when it did not.
    """
    points = [round(value * size) for finger in PINCH for value, size in zip(finger, (task.width, task.height) * 2)]
    pinch = f"PinchZoom({','.join(map(str, points))},{PINCH_STEPS})\\n"
    script = f"type= raw events\\ncount= 1\\nspeed= 1.0\\nstart data >>\\n{pinch * PINCHES}"
    output = task.adb_shell(f"printf '{script}' > {PINCH_SCRIPT} && monkey -f {PINCH_SCRIPT} 1 2>&1") or ""
    if "Events injected" in output:
        return True
    task.log_warning(f"The pinch was not sent: {output[-200:]}")
    return False


def clear_rank_up(task):
    """Tap away the "Relationship rank up!" card a pat can raise, which covers the Cafe until it is tapped.

    Args:
        task: The running `DailyRunTask`, just after a pat.
    """
    for _ in range(RANK_UP_TAPS):
        task.next_frame()
        if task.current_page({RANK_UP}) is None:
            return
        task.dismiss_popup(RANK_UP)
        task.sleep(PAT_GAP)


def other_cafe(cafe: str) -> str:
    """Name the Cafe that is not this one.

    Args:
        cafe: `CAFE_1` or `CAFE_2`.

    Returns:
        The other of the two.
    """
    return CAFE_2 if cafe == CAFE_1 else CAFE_1


def enter_cafe(task) -> str:
    """Open a Cafe from the lobby, or stay in the one on screen.

    Args:
        task: The running `DailyRunTask`.

    Returns:
        The Cafe that showed, `CAFE_1` or `CAFE_2`.
    """
    here = task.current_page({CAFE_1, CAFE_2})
    if here:
        return here
    task.step("Entering the Cafe")
    return task.click_through(CAFE_ENTRY, LOBBY, {CAFE_1, CAFE_2}, CAFE_LOAD)


class CafePart(Part):
    """A part that runs in the Cafes, so it can start in either one without the trip to the lobby."""

    entry = "Cafe"
    entry_switch = "Claim Cafe"
    entry_description = "Claims Cafe earnings, invites a student to each Cafe and pats everyone."

    def __init__(self, cafe: str | None = None):
        """Cover both Cafes, or only one when Daily Run lists the part once per Cafe.

        Args:
            cafe: `CAFE_1` or `CAFE_2`, which also puts its number in the part's name. None for both Cafes.
        """
        self.cafe = cafe
        if cafe:
            self.name = self.name.replace("Cafe", titled(cafe))

    def tour(self, task, visit) -> list:
        """Run a visit in each Cafe this part covers, moving there first when needed.

        Args:
            task: The running `DailyRunTask`.
            visit: The part's per-Cafe step, called with the task and the Cafe on screen.

        Returns:
            What `visit` returned in each Cafe, in the order visited.
        """
        if self.cafe is None:
            return visit_both(task, visit)
        here = enter_cafe(task)
        if here != self.cafe:
            task.step(f"Moving to {titled(self.cafe)}")
            task.click_through(MOVE, here, {self.cafe}, CAFE_LOAD)
        return [visit(task, self.cafe)]

    def can_start_here(self, task) -> bool:
        """Start in either Cafe without going back to the lobby.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True when a Cafe is already up.
        """
        return task.current_page({CAFE_1, CAFE_2}) is not None

    def nothing_waiting(self, task) -> bool:
        """Say whether the lobby shows no dot on Cafe, so none of the Cafe parts has anything to do, and log the skip.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True only on the lobby with neither a red nor a yellow dot.
        """
        if not task.nothing_badged(CAFE_1, BADGE_ANY):
            return False
        task.log_info(f"{self.name}: no dot on Cafe")
        return True


def visit_both(task, visit) -> list:
    """Run a visit in the Cafe that opens, then move to the other Cafe and run it there.

    Args:
        task: The running `DailyRunTask`.
        visit: A part's per-Cafe step, called with the task and the Cafe on screen.

    Returns:
        What `visit` returned in each Cafe, in the order visited.
    """
    here = enter_cafe(task)
    there = other_cafe(here)
    first = visit(task, here)
    task.step("Moving to the other Cafe")
    task.click_through(MOVE, here, {there}, CAFE_LOAD)
    return [first, visit(task, there)]


def invitation_ready(task) -> bool:
    """Say whether the Cafe on screen has its free Invitation ready.

    Args:
        task: The running task, showing a Cafe.

    Returns:
        True when the label above the ticket reads "Available for Use" rather than a cooldown timer.
    """
    return any("Available" in text for text in task.read_texts(INVITATION_LABEL))


def sorted_by_rank(task) -> bool:
    """Say whether the open MomoTalk list is sorted by Relationship Rank, either way round.

    Args:
        task: The running task, showing the MomoTalk list.

    Returns:
        True when the sort field reads Relationship Rank.
    """
    return "Relationship Rank" in " ".join(task.read_texts(SORT_FIELD_BOX))


def arrow_on(frame: np.ndarray, box: tuple[float, float, float, float] = ARROW_BOX) -> str:
    """Read which way the MomoTalk list's sort arrow points, from which half of its blue holds the wide head.

    Args:
        frame: The BGR frame, from `task.frame`.
        box: Where the arrow button is, as (x, y, to_x, to_y) frame fractions. The lobby's MomoTalk has it elsewhere than the Cafe's.

    Returns:
        `UP` while the list runs lowest first, `DOWN` while it runs highest first, or "" when `box` holds no clear arrow.
    """
    height, width = frame.shape[:2]
    x, y, to_x, to_y = box
    crop = frame[int(y * height):int(to_y * height), int(x * width):int(to_x * width)]
    blue = cv2.inRange(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV), *ARROW_BLUE) > 0
    if blue.mean() < ARROW_SHARE:
        return ""
    rows = np.flatnonzero(blue.any(axis=1))
    middle = (rows[0] + rows[-1] + 1) // 2
    upper, lower = int(blue[:middle].sum()), int(blue[middle:].sum())
    if upper > HEAD_RATIO * lower:
        return UP
    return DOWN if lower > HEAD_RATIO * upper else ""


def arrow(task, box: tuple[float, float, float, float] = ARROW_BOX) -> str:
    """Read the open MomoTalk list's sort arrow, on each new frame until it reads one way.

    Args:
        task: The running task, showing the MomoTalk list.
        box: Where the arrow button is, passed to `arrow_on`.

    Returns:
        What `arrow_on` reads, or "" when it read neither way within `ARROW_WAIT`.
    """
    return task.wait_until(lambda: arrow_on(task.frame, box), time_out=ARROW_WAIT) or ""


def free_rows(task) -> list[tuple[int, str]]:
    """List the visible rows whose student is in no Cafe, with each one's name.

    Args:
        task: The running task, showing the MomoTalk list.

    Returns:
        `(row, name)` pairs, top to bottom, with `row` counting from 0.
    """
    rows = []
    for row in range(ROWS):
        y = FIRST_ROW + row * ROW_GAP
        texts = task.read_texts((ROW_X[0], y - ROW_UP, ROW_X[1], y + ROW_DOWN))
        names = [text for text in texts if not text.isdigit()]
        if names and not any(TAG.match(text) for text in texts):
            rows.append((row, names[0]))
    return rows


def invite_allowed(body: str, name: str) -> bool:
    """Say whether a confirm dialog is a plain invite of one student, which is safe to confirm.

    Args:
        body: Every text OCR read in the dialog, joined, from `DIALOG_BOX`.
        name: The student the tapped row named, from `free_rows`. The list cuts a long one short, inside its parentheses.

    Returns:
        True when the dialog speaks of inviting that student and names no cost and no Cafe they are already in.
    """
    text = body.lower().replace(" ", "")
    student = name.lower().replace(" ", "")
    # An unclosed bracket means the name was cut off, and OCR can read the cut as one more letter.
    if student.count("(") > student.count(")"):
        student = student.rstrip(".")[:-1]
    return "invit" in text and student in text and not any(word in text for word in REFUSE)


def close_list(task, cafe: str):
    """Close the invite flow's dialogs with Esc, one at a time, until the Cafe shows.

    Args:
        task: The running task.
        cafe: The Cafe under the dialogs, `CAFE_1` or `CAFE_2`.
    """
    for _ in range(len(LIST_DIALOGS)):
        if task.current_page(LIST_DIALOGS) is None:
            return
        task.send_key("esc")
        task.wait_any({cafe, *LIST_DIALOGS}, hold=RETRY_AFTER)


class CafeEarningsPart(CafePart):
    """Claim the Credits and AP both Cafes have earned, from the one panel."""

    name = "Cafe Earnings"
    counts = ("Earnings",)
    description = "Claims the AP and Credits both Cafes have earned."
    info = "Left unclaimed when AP is already at its limit, since the game refuses the claim."

    def run(self, task) -> Result:
        """Open the Earnings panel unless it reads empty, claim if Claim is lit, and close the panel.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when the earnings were claimed. SKIPPED when there was nothing to claim.

        Raises:
            RuntimeError: Claim was still lit after the claim.
        """
        if self.nothing_waiting(task):
            return Result.SKIPPED
        cafe = enter_cafe(task)
        fill = PERCENT.search(" ".join(task.read_texts(EARNINGS_BOX)))
        task.step(f"{self.name}: the button reads {fill.group(0) if fill else None}")
        if fill and float(fill.group(1)) == 0:
            task.log_info(f"{self.name}: nothing to claim")
            return Result.SKIPPED
        task.click_through(EARNINGS, cafe, {EARNINGS_PANEL})
        claimed = False
        try:
            if task.button_lit(*CLAIM):
                # AP already at its limit refuses the claim, and confirming that closes the panel. AP that would pass the limit is
                # claimed, and a notice after the reward says it went to the mailbox, which the wait's hold sees and clears.
                claimed = task.click_through(CLAIM, EARNINGS_PANEL, {REWARD, FULL}) == REWARD
                page = task.wait_any({EARNINGS_PANEL, cafe}, hold=RETRY_AFTER)
                if page == EARNINGS_PANEL and task.button_lit(*CLAIM):
                    raise RuntimeError(f"{self.name}: Claim is still lit after the claim")
                if claimed:
                    task.tally("Earnings", "Claimed", "claimed the earnings")
                    task.step(f"{self.name}: claimed the earnings")
                else:
                    task.log_info(f"{self.name}: AP is at its limit, left unclaimed")
        finally:
            # Closed on every way out, since the Cafe title reads through the panel and the next Cafe part would start under it.
            if task.current_page({EARNINGS_PANEL}):
                task.click_through(PANEL_X, EARNINGS_PANEL, {cafe})
        return Result.DONE if claimed else Result.SKIPPED


class CafeInvitePart(CafePart):
    """Invite the lowest-ranked free student in each Cafe whose Invitation is ready."""

    name = "Cafe Invite"
    counts = ("Invited",)
    description = "Invites the lowest-ranked free student to each Cafe."
    info = "Only a plain invite is confirmed, never one that costs Pyroxene."

    def run(self, task) -> Result:
        """Invite in each Cafe this part covers.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when a student was invited. SKIPPED when the Invitations were on cooldown.

        Raises:
            RuntimeError: An invite was left unconfirmed, as `invite_in` says.
        """
        if self.nothing_waiting(task):
            return Result.SKIPPED
        if any(self.tour(task, self.invite_in)):
            return Result.DONE
        task.log_info(f"{self.name}: " + ("the Invitation is on cooldown" if self.cafe else "both Invitations are on cooldown"))
        return Result.SKIPPED

    def invite_in(self, task, cafe: str) -> bool:
        """Spend this Cafe's Invitation on the first free student of the list, sorted lowest rank first.

        Args:
            task: The running `DailyRunTask`, showing `cafe`.
            cafe: The Cafe on screen, `CAFE_1` or `CAFE_2`.

        Returns:
            True when a student was invited. False when the Invitation is on cooldown.

        Raises:
            RuntimeError: The list would not sort, every visible student is in a Cafe, no dialog in `INVITE_TRIES` was a plain invite of
                the student picked, or the invite did not take. The list is closed first.
        """
        if not invitation_ready(task):
            return False
        task.click_through(INVITATION, cafe, {MOMOTALK})
        try:
            self.sort_list(task)
            for _ in range(INVITE_TRIES):
                rows = free_rows(task)
                if not rows:
                    raise RuntimeError(f"{self.name}: every listed student is in a Cafe already")
                row, student = rows[0]
                task.step(f"{self.name}: inviting {student}")
                task.click_through((INVITE_X, FIRST_ROW + row * ROW_GAP), MOMOTALK, {INVITE})
                body = " ".join(task.read_texts(DIALOG_BOX))
                if invite_allowed(body, student):
                    break
                # The rows can move up between the read and the tap, which then lands on the next student. The list is read again.
                task.step(f"{self.name}: the dialog was not for {student}, picking again. It read {body!r}")
                task.send_key("esc")
                task.wait_any({MOMOTALK})
            else:
                raise RuntimeError(f"{self.name}: left unconfirmed, the dialog read {body!r}")
            # Space confirms on the Steam client only, so Confirm is clicked where it reads.
            confirm = task.find_probe(DIALOGS[INVITE])
            if confirm is None:
                raise RuntimeError(f"{self.name}: left unconfirmed, Confirm did not read")
            task.click_through(confirm, INVITE, {cafe, MOMOTALK})
        finally:
            close_list(task, cafe)
        if invitation_ready(task):
            raise RuntimeError(f"{self.name}: the invite of {student} did not take")
        invited = task.tally_joined("Invited", student)
        task.tally("Invited", invited, f"invited {invited}")
        task.step(f"{self.name}: invited {student}")
        return True

    def sort_list(self, task):
        """Sort the open MomoTalk list by Relationship Rank, lowest first, touching only what is not set already.

        Args:
            task: The running `DailyRunTask`, showing the MomoTalk list.

        Raises:
            RuntimeError: The list still did not read as sorted afterwards.
        """
        if not sorted_by_rank(task):
            # The panel slides in and takes a moment to register a choice. A tap on either too soon is lost.
            task.click_through(SORT_FIELD, MOMOTALK, {SORT})
            task.wait_any({SORT}, hold=RETRY_AFTER)
            task.click_relative(*RELATIONSHIP)
            task.wait_any({SORT}, hold=RETRY_AFTER)
            task.click_through(SORT_CONFIRM, SORT, {MOMOTALK})
            if not sorted_by_rank(task):
                raise RuntimeError(f"{self.name}: the list would not sort by Relationship Rank")
        # Only a down arrow is tapped, since a tap on an unread arrow could flip a list that was right.
        sign = arrow(task)
        if sign == DOWN:
            task.click_relative(*ARROW)
            task.wait_any({MOMOTALK}, hold=RETRY_AFTER)
            sign = arrow(task)
        if sign != UP:
            raise RuntimeError(f"{self.name}: the list would not sort lowest first")


class CafeHeadpatPart(CafePart):
    """Pat every student in both Cafes who shows a headpat mark, going back to a Cafe that still has some."""

    name = "Cafe Headpat"
    counts = ("Pats",)
    description = "Pats every student in both Cafes once."
    info = "Pans the camera to find students out of view, then goes back to a Cafe that still shows a dot."

    def run(self, task) -> Result:
        """Pat in each Cafe this part covers, then check both Cafes unless this covers Cafe 1 alone, which leaves that to Cafe 2's turn.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when any student was patted. SKIPPED when no mark cleared.
        """
        if self.nothing_waiting(task):
            return Result.SKIPPED
        patted = sum(self.tour(task, self.pat_in))
        if self.cafe != CAFE_1:
            patted += self.pat_leftovers(task)
        if patted:
            return Result.DONE
        task.log_info(f"{self.name}: no student to pat")
        return Result.SKIPPED

    def pat_leftovers(self, task) -> int:
        """Move between the Cafes, patting again where the dot shows, until neither one has a dot for the other.

        A Cafe's own students only show as a dot from the other Cafe, so each is checked from across.

        Args:
            task: The running `DailyRunTask`, showing a Cafe this part has just patted in.

        Returns:
            How many more students were patted.
        """
        here = task.current_page({CAFE_1, CAFE_2})
        clear = set()
        patted = 0
        for _ in range(MAX_MOVES):
            task.wait_any({here}, hold=RETRY_AFTER)
            there = other_cafe(here)
            left = task.badge_shown(*MOVE_DOT, (BADGE_YELLOW,), MOVE_DOT_SHARE)
            if left:
                clear.discard(there)
            else:
                clear.add(there)
            if len(clear) == 2:
                return patted
            task.step(f"Checking {titled(there)}")
            task.click_through(MOVE, here, {there}, CAFE_LOAD)
            here = there
            if left:
                patted += self.pat_in(task, here)
        task.log_info(f"{self.name}: a Cafe still shows its dot, left as it is")
        return patted

    def pat_in(self, task, cafe: str) -> int:
        """Zoom out, pan as `PANS` says, patting after each pan, then bring back any hidden buttons.

        Args:
            task: The running `DailyRunTask`, showing `cafe`.
            cafe: The Cafe on screen, `CAFE_1` or `CAFE_2`.

        Returns:
            How many students were patted.
        """
        task.wait_any({cafe}, hold=RETRY_AFTER)
        zoom_out(task)
        patted = 0
        for holds in DRAG_PANS if task.is_adb() else PANS:
            for key, amount in holds:
                pan(task, key, amount)
            patted += self.pat_view(task)
        if task.current_page({cafe}) is None:
            task.click_relative(*FLOOR)
            task.wait_any({cafe})
        task.step(f"{self.name}: patted {patted} in {titled(cafe)}")
        return patted

    def pat_view(self, task) -> int:
        """Tap each mark in view and clear of the buttons until none is left.

        A mark gets a second tap if the first did not clear it, since that tap may only have brought the hidden buttons back.

        Args:
            task: The running `DailyRunTask`, showing a Cafe.

        Returns:
            How many students were patted.
        """
        task.next_frame()
        patted = 0
        # Each tap that did not clear its mark. A mark with two of them is left alone.
        failed = []
        for _ in range(MAX_TAPS):
            marks = [mark for mark in find_marks(task.frame) if clear_of_ui(mark) and sum(near(mark, miss) for miss in failed) < 2]
            if not marks:
                break
            point = marks[0]
            task.click_relative(*point)
            if task.wait_until(lambda: not any(near(mark, point) for mark in find_marks(task.frame)), time_out=PAT_WAIT,
                               settle_time=0):
                patted += 1
                pats = int(task.tally_value("Pats") or 0) + 1
                task.tally("Pats", pats, f"{pats} pat(s)")
                task.step(f"{self.name}: patted {pats} so far")
            else:
                failed.append(point)
            task.sleep(PAT_GAP)
            clear_rank_up(task)
        return patted
