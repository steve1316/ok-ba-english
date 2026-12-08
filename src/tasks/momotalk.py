"""The MomoTalk part: answer every unread chat and claim each Relationship Story by skipping it.

The list is first sorted by Unread, highest first, so the badged chats lead it. A chat is worked by acting on the lowest Reply header or
Relationship Story button in its pane until the pane holds still. Reply always takes option 1, since the choice changes nothing, and a story
is skipped for its Pyroxene. A row stays badged while it is selected, so the list loop remembers the names it has worked.
"""

import re
import time
from typing import Any
from typing import NamedTuple

import cv2
import numpy as np

from src.tasks.BaseBATask import BADGE_RED
from src.tasks.BaseBATask import RETRY_AFTER
from src.tasks.battle import skip_story
from src.tasks.cafe import DOWN
from src.tasks.cafe import UP
from src.tasks.cafe import arrow
from src.tasks.pages import ENTRY
from src.tasks.pages import LOBBY
from src.tasks.pages import MOMOTALK
from src.tasks.pages import MOMOTALK_SORT
from src.tasks.pages import MOMOTALK_UNREAD
from src.tasks.pages import RELATIONSHIP_STORIES
from src.tasks.pages import STORY as STORY_PAGE
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.sweep import press_until

# The chat tab on the MomoTalk window's left rail, in frame fractions.
UNREAD_TAB = (0.134, 0.38)
# The MomoTalk window's X, in frame fractions.
CLOSE = (0.875, 0.165)
# The unread list's sort field, which opens its Sort panel, and where its name is read.
SORT_FIELD = (0.415, 0.246)
SORT_FIELD_BOX = (0.37, 0.22, 0.46, 0.275)
# The button that flips the unread list's order, and where its arrow is read.
SORT_ORDER = (0.494, 0.246)
SORT_ORDER_BOX = (0.47, 0.215, 0.525, 0.28)
# The Sort panel's Unread choice and its Confirm.
SORT_UNREAD = (0.434, 0.411)
SORT_CONFIRM = (0.35, 0.66)
# Where a chat row is clicked, left of its badge, as a fraction of frame width.
ROW_X = 0.30
# The strip the row count badges sit in, as (x, y, to_x, to_y) frame fractions.
BADGE_STRIP = (0.49, 0.28, 0.52, 0.875)
# Least badge height, as a fraction of frame height. A full badge is 0.041 high and one cut off at the list's bottom edge 0.013.
BADGE_HEIGHT = 0.03
# How far above a badge's centre the student's name box starts, as a fraction of frame height.
NAME_RISE = 0.045
# The left and right of the name box, as fractions of frame width.
NAME_SPAN = (0.23, 0.48)
# The unread list's names, read before and after a scroll to tell whether it moved, as (x, y, to_x, to_y) frame fractions.
LIST_BOX = (0.23, 0.28, 0.50, 0.875)
# Where the list scroll drag starts and ends, in frame fractions. It drags the list up to show the rows below.
SCROLL_FROM = (0.35, 0.80)
SCROLL_TO = (0.35, 0.40)
# Least y of a badge that means unread chats may go on below, as a fraction of frame height. The list's last full row is at or under it.
MORE_BELOW_Y = 0.74
# Most chats and list scrolls one run may take, so a list that keeps changing cannot hold the run.
MAX_CHATS = 30
MAX_SCROLLS = 10
# The chat pane on the right, as (x, y, to_x, to_y) frame fractions.
PANE_BOX = (0.54, 0.20, 0.90, 0.87)
# Option 1's x, and how far below the "Reply" header it sits, measured 0.077-0.081 over three frames, in frame fractions.
OPTION_X = 0.745
OPTION_DROP = 0.078
# How far below a story button other text may sit with the button still new, as a fraction of frame height. Steam's "Space" hint is 0.029 below.
UNDER_BUTTON = 0.05
# The Relationship Stories panel's Begin Relationship Story button, in frame fractions.
BEGIN = (0.718, 0.785)
# Side of the grey square the pane is resized to before two frames are compared, so the pixel count below holds at any resolution.
PANE_SIDE = 480
# Least grey difference for a pixel of that square to count as changed, and how many such pixels mean the pane moved. A still pane has
# none, and two typing dots going out is about 50.
PIXEL_CHANGE = 30
CHANGED_PIXELS = 15
# Seconds the pane must hold still with nothing to act on before the chat counts as finished. A story button came ~4 s after its message.
QUIET = 6.0
# Most seconds to wait for one step, so a pane that never holds still cannot hold the run.
STEP_TIMEOUT = 60
# Most steps one chat may take, so a chat that keeps going cannot hold the run.
MAX_STEPS = 40
# Seconds a story may take to start after Begin, through its title card.
STORY_TIMEOUT = 30
# What a step asks for.
REPLY = "reply"
STORY = "story"
# The header over a chat's reply options, whose icon reads as a stray "I" before it, and the end of a Relationship Event's button.
REPLY_HEADER = re.compile(r"^.?\s*Reply$")
STORY_BUTTON = re.compile(r"Relationship Story$")


class Row(NamedTuple):
    """One badged chat on the unread list."""

    # The student's name, the first OCR piece of the name box. It can carry an outfit after the name.
    name: str
    # The badge's centre, as a fraction of frame height.
    y: float


class Step(NamedTuple):
    """What a chat waits on."""

    # `REPLY` or `STORY`.
    kind: str
    # Where to click for it, in frame fractions.
    point: tuple[float, float]


def sorted_by_unread(task: Any) -> bool:
    """Say whether the unread list's sort field reads Unread, either way round.

    Args:
        task: The running `BaseBATask`, on `MOMOTALK_UNREAD`.

    Returns:
        True when it does.
    """
    return "Unread" in " ".join(task.read_texts(SORT_FIELD_BOX))


def sort_unread(task: Any):
    """Sort the unread list by Unread, highest first, touching only what is not set already.

    Args:
        task: The running `BaseBATask`, on `MOMOTALK_UNREAD`.

    Raises:
        RuntimeError: The list still did not read as sorted afterwards.
    """
    if not sorted_by_unread(task):
        # The panel slides in and takes a moment to register a choice, like the Cafe's. A tap on either too soon is lost.
        task.click_through(SORT_FIELD, MOMOTALK_UNREAD, {MOMOTALK_SORT})
        task.wait_any({MOMOTALK_SORT}, hold=RETRY_AFTER)
        task.click_relative(*SORT_UNREAD)
        task.wait_any({MOMOTALK_SORT}, hold=RETRY_AFTER)
        task.click_through(SORT_CONFIRM, MOMOTALK_SORT, {MOMOTALK_UNREAD})
        if not sorted_by_unread(task):
            raise RuntimeError("the unread list would not sort by Unread")
    # Only an up arrow is tapped, since a tap on an unread arrow could flip a list that was right.
    sign = arrow(task, SORT_ORDER_BOX)
    if sign == UP:
        task.click_relative(*SORT_ORDER)
        task.wait_any({MOMOTALK_UNREAD}, hold=RETRY_AFTER)
        sign = arrow(task, SORT_ORDER_BOX)
    if sign != DOWN:
        raise RuntimeError("the unread list would not sort highest first")


def badged_rows(task: Any) -> list[Row]:
    """Find the unread list's rows that carry a count badge, so the chat waits on the student.

    Args:
        task: The running `BaseBATask`, on `MOMOTALK_UNREAD`.

    Returns:
        The rows top to bottom. A badge cut off at the list's edge is left out.
    """
    height, width = task.frame.shape[:2]
    left, top, right, bottom = (round(edge * size) for edge, size in zip(BADGE_STRIP, (width, height, width, height)))
    hsv = cv2.cvtColor(task.frame[top:bottom, left:right], cv2.COLOR_BGR2HSV)
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for low, high in BADGE_RED:
        mask |= cv2.inRange(hsv, low, high)
    count, _, stats, centres = cv2.connectedComponentsWithStats(mask)
    rows = []
    for label in sorted(range(1, count), key=lambda label: centres[label][1]):
        if stats[label, cv2.CC_STAT_HEIGHT] < BADGE_HEIGHT * height:
            continue
        y = (top + centres[label][1]) / height
        names = task.read_texts((NAME_SPAN[0], y - NAME_RISE, NAME_SPAN[1], y))
        rows.append(Row(names[0] if names else "", y))
    return rows


def read_step(task: Any) -> Step | None:
    """Read the lowest thing in the chat pane to act on: a Reply's option 1, or a new Relationship Story button.

    A story button is new only while no message sits below it. A short chat leaves it high in the pane, and an old one has messages after it.

    Args:
        task: The running `BaseBATask`, on `MOMOTALK_UNREAD` with a chat open.

    Returns:
        The step, or None when the pane shows neither.
    """
    steps = []
    texts = [(box.name, *task.box_centre(box)) for box in task.read_boxes(PANE_BOX)]
    lowest = max((y for _, _, y in texts), default=0.0)
    for name, x, y in texts:
        if REPLY_HEADER.search(name):
            steps.append(Step(REPLY, (OPTION_X, y + OPTION_DROP)))
        elif STORY_BUTTON.search(name) and lowest - y <= UNDER_BUTTON:
            steps.append(Step(STORY, (x, y)))
    return max(steps, key=lambda step: step.point[1], default=None)


def pane_crop(task: Any) -> np.ndarray:
    """Resize the chat pane to a grey square, for telling whether it changed.

    Args:
        task: The running `BaseBATask`, with a chat open.

    Returns:
        The `PANE_SIDE` square as signed integers, so two can be subtracted.
    """
    height, width = task.frame.shape[:2]
    left, top, right, bottom = (round(edge * size) for edge, size in zip(PANE_BOX, (width, height, width, height)))
    grey = cv2.cvtColor(task.frame[top:bottom, left:right], cv2.COLOR_BGR2GRAY)
    return cv2.resize(grey, (PANE_SIDE, PANE_SIDE), interpolation=cv2.INTER_AREA).astype(np.int16)


def next_step(task: Any, claimed: bool = False) -> Step | None:
    """Wait for the chat's next step, while the student types, until the pane holds still for `QUIET`.

    Args:
        task: The running `BaseBATask`, on `MOMOTALK_UNREAD` with a chat open.
        claimed: Whether `work_chat` already claimed a story here. Its button stays in the chat, so story buttons are then ignored.

    Returns:
        The step, or None once the pane held still with nothing to act on, or after `STEP_TIMEOUT`, so the chat is finished.
    """
    last, still_since = None, 0.0
    deadline = time.time() + STEP_TIMEOUT
    while time.time() < deadline:
        task.next_frame()
        task.wait_any({MOMOTALK_UNREAD}, hold=0)
        step = read_step(task)
        if step and not (claimed and step.kind == STORY):
            return step
        crop = pane_crop(task)
        if last is None or np.count_nonzero(np.abs(crop - last) > PIXEL_CHANGE) > CHANGED_PIXELS:
            still_since = time.time()
        last = crop
        if time.time() - still_since >= QUIET:
            return None
    return None


def work_chat(task: Any) -> int:
    """Answer the open chat's Replies with option 1 and skip its Relationship Story, until it is finished.

    Args:
        task: The running `BaseBATask`, on `MOMOTALK_UNREAD` with a chat open.

    Returns:
        How many steps were taken.

    Raises:
        RuntimeError: A reply did not send.
    """
    claimed = False
    for taken in range(MAX_STEPS):
        step = next_step(task, claimed)
        if step is None:
            return taken
        if step.kind == REPLY:
            if not press_until(task, step.point, lambda: read_step(task) != step, MOMOTALK_UNREAD):
                raise RuntimeError("the reply did not send")
        else:
            task.click_through(step.point, MOMOTALK_UNREAD, {RELATIONSHIP_STORIES})
            task.click_through(BEGIN, RELATIONSHIP_STORIES, {STORY_PAGE}, STORY_TIMEOUT)
            skip_story(task, {MOMOTALK_UNREAD})
            claimed = True
    return MAX_STEPS


def work_list(task: Any) -> int:
    """Open each badged chat on the unread list once and work it, scrolling down only while the badges reach the bottom row.

    A row stays badged while it is selected, even after its chat ends, so a name is opened only once a run. The list is sorted by Unread, so a
    row without a badge below the last badged one means no unread chat is further down.

    Args:
        task: The running `BaseBATask`, on `MOMOTALK_UNREAD`.

    Returns:
        How many chats were worked.
    """
    worked = set()
    scrolls = 0
    before = None
    lowest = 0.0
    while len(worked) < MAX_CHATS:
        task.next_frame()
        rows = badged_rows(task)
        # Kept across looks, since an answered row loses its badge.
        lowest = max([lowest, *(row.y for row in rows)])
        row = next((row for row in rows if row.name not in worked), None)
        if row:
            task.step(f"MomoTalk: answering {row.name}")
            task.click_relative(ROW_X, row.y)
            work_chat(task)
            worked.add(row.name)
            task.tally("Chats answered", len(worked), f"{len(worked)} chat(s) answered")
            continue
        names = task.read_texts(LIST_BOX)
        if lowest < MORE_BELOW_Y or names == before or scrolls == MAX_SCROLLS:
            break
        before = names
        lowest = 0.0
        task.scroll_list(SCROLL_FROM, SCROLL_TO)
        scrolls += 1
    return len(worked)


class MomoTalkPart(Part):
    """Answer every unread MomoTalk chat and claim each Relationship Story."""

    name = "MomoTalk"
    counts = ("Chats answered",)
    description = "Answers every unread MomoTalk chat and claims each Relationship Story by skipping it."
    info = "Picks reply option 1. Runs after Lessons, since a relationship rank-up can unlock a new chat or story."

    def run(self, task) -> Result:
        """Open MomoTalk's unread chats when the lobby shows its badge, work through them, and close the window again.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when a chat was worked. SKIPPED when the lobby showed no badge or no row carried one.
        """
        if task.nothing_badged(MOMOTALK):
            task.log_info(f"{self.name}: nothing unread")
            return Result.SKIPPED
        try:
            # Not `go`, since the window can open on either tab and `go` waits for one name.
            task.go_lobby()
            if task.click_through(ENTRY[MOMOTALK], LOBBY, {MOMOTALK, MOMOTALK_UNREAD}) == MOMOTALK:
                task.click_through(UNREAD_TAB, MOMOTALK, {MOMOTALK_UNREAD})
            sort_unread(task)
            worked = work_list(task)
        finally:
            # `go_lobby` has no Home button to press on this window, so the part closes it. A failure can leave an old frame behind.
            task.next_frame()
            shown = task.current_page({MOMOTALK, MOMOTALK_UNREAD})
            if shown:
                task.click_through(CLOSE, shown, {LOBBY})
        if worked:
            task.step(f"{self.name}: answered {worked} chat(s)")
        else:
            task.log_info(f"{self.name}: nothing unread")
        return Result.DONE if worked else Result.SKIPPED
