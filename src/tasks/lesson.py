"""The Lessons part: spend the day's Lesson tickets, rooms whose students are still ranked under 20 first.

Adapted from BAAH's `InTimeTable` (MIT), which taps the rooms the user listed. Here each room's heart ranks are read from the All Locations
panel and a ticket goes to the room that raises the most ranks under 20. The bar loosens each lap round the locations, so no ticket is left.
"""

import re
from typing import NamedTuple

import cv2
import numpy as np

from src.tasks.BaseBATask import BADGE_ANY
from src.tasks.BaseBATask import upscaler
from src.tasks.pages import ALL_LOCATIONS
from src.tasks.pages import LESSON
from src.tasks.pages import LESSON_REPORT
from src.tasks.pages import LOCATION
from src.tasks.pages import LOCATION_INFO
from src.tasks.parts import Part
from src.tasks.parts import Result

# The All Locations panel's 3x3 room grid: each card column's x range, and the y of each row's room name.
COLS = ((0.103, 0.362), (0.372, 0.631), (0.641, 0.900))
ROWS = (0.297, 0.507, 0.719)
# Reach of a card's name box above and below its name row.
NAME_REACH = 0.03
# A card's portrait band below its name row: the green checks sit at the top of it and the heart ranks at the bottom.
CHECK_BAND = (0.04, 0.09)
RANK_BAND = (0.08, 0.15)
# How far below the name row a card is tapped.
TAP_DROP = 0.05
# Rank reads are upscaled this much, since unscaled reads missed 3 of 17 heart ranks.
RANK_SCALE = 2
# A rank under this still gains from a lesson.
RANK_CAP = 20
# HSV range of the green check on a portrait of a room already held today.
CHECK_LOW = (33, 80, 150)
CHECK_HIGH = (55, 255, 255)
# Share of the check band that must be check green. One check covers ~1.0% of it and a green-haired student ~0.1%.
CHECK_SHARE = 0.004
# "Tickets Owned N/M", top of the panel, and the top-right card naming the location on its map, such as "Rank 12 Schale Office". The
# name box stops above the "MAX" label a maxed rank bar shows just under the name.
TICKETS_BOX = (0.42, 0.19, 0.58, 0.23)
# The same count on the Lesson page, top left, before any location is opened.
PAGE_TICKETS_BOX = (0.03, 0.11, 0.21, 0.17)
TICKETS = re.compile(r"(\d+) ?/ ?\d+")
LOCATION_BOX = (0.72, 0.13, 0.98, 0.178)
LOCATION_RANK = re.compile(r"Rank ?\d*")
# A card's level badge, read in its name box beside the name.
LEVEL = re.compile(r"^Lv\.? ?\d*$", re.IGNORECASE)
RANK = re.compile(r"^\d{1,2}$")
# Location Info's Start Lesson, which spends one ticket, and the Lesson Report's Confirm.
START = (0.5, 0.763)
REPORT_CONFIRM = (0.5, 0.773)
# Seconds from Start to the report. Several rank-up and reward popups can show in between.
REPORT_TIMEOUT = 30
# The Lesson page's first location row, the map's All Locations button, the panel's X, and the map's right arrow to the next location.
FIRST_LOCATION = (0.7, 0.26)
ALL_LOCATIONS_BUTTON = (0.91, 0.922)
PANEL_X = (0.888, 0.141)
NEXT_LOCATION = (0.972, 0.503)
# Seconds before All Locations is tapped again. The map's title still reads under the panel, and a second tap closes it, so this outlasts
# the ~2.6 s the panel's title can take to read.
PANEL_RETRY = 5
# Seconds the map may take to show the next location's name after the arrow, before the arrow is tapped once more.
NEXT_WAIT = 5
# The All Locations button, which reads "Now Loading" while the next map loads.
ALL_LOCATIONS_BOX = (0.83, 0.89, 0.99, 0.95)
# Seconds the new name must hold with the button back. Just after the arrow the old name still shows, cut by the panel X tap's ripple.
NEXT_SETTLE = 0.5
# The lowest score a room needs on each lap round the locations. The last lap spends on any room not held today.
BARS = (2, 1, 0)


class Room(NamedTuple):
    """One room card on the All Locations panel."""

    # The room's name, such as "Hangar".
    name: str
    # Each recruited student's heart rank, left to right. An unrecruited student shows no number and is left out.
    ranks: list[int]
    # True once the room was held today, shown by green checks on its portraits.
    done: bool
    # Where to tap the card, in frame fractions.
    point: tuple[float, float]


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# Reading the panel


def checked(task, x0: float, x1: float, y: float) -> bool:
    """Say whether a card's portraits carry the green check of a room held today.

    Args:
        task: The running `BaseBATask`, whose current frame is read.
        x0: The card's left edge, from `COLS`.
        x1: The card's right edge.
        y: The card's name row, from `ROWS`.

    Returns:
        True when enough of the check band is check green.
    """
    height, width = task.frame.shape[:2]
    band = task.frame[int((y + CHECK_BAND[0]) * height):int((y + CHECK_BAND[1]) * height), int(x0 * width):int(x1 * width)]
    mask = cv2.inRange(cv2.cvtColor(band, cv2.COLOR_BGR2HSV), CHECK_LOW, CHECK_HIGH)
    return np.count_nonzero(mask) / mask.size > CHECK_SHARE


def read_rooms(task) -> list[Room]:
    """Read every room card on the All Locations panel.

    Args:
        task: The running `BaseBATask`, with the panel open.

    Returns:
        The rooms left to right and top to bottom. Empty grid slots are left out.
    """
    rooms = []
    for y in ROWS:
        for x0, x1 in COLS:
            name = " ".join(text for text in task.read_texts((x0, y - NAME_REACH, x1, y + NAME_REACH)) if not LEVEL.match(text))
            if not name:
                continue
            boxes = sorted(task.ocr(x0, y + RANK_BAND[0], x1, y + RANK_BAND[1], frame_processor=upscaler(RANK_SCALE)), key=lambda box: box.x)
            ranks = [int(box.name) for box in boxes if RANK.match(box.name)]
            rooms.append(Room(name, ranks, checked(task, x0, x1, y), ((x0 + x1) / 2, y + TAP_DROP)))
    return rooms


def tickets_left(task, box: tuple[float, float, float, float] = TICKETS_BOX) -> int:
    """Read how many Lesson tickets are left, from a "Tickets Owned N/M".

    Args:
        task: The running `BaseBATask`, with the panel open or on the Lesson page.
        box: Where the count is, `PAGE_TICKETS_BOX` on the Lesson page.

    Returns:
        N.

    Raises:
        RuntimeError: The count could not be read, so the part fails instead of passing for one with no tickets left.
    """
    found = TICKETS.search(" ".join(task.read_texts(box)))
    if not found:
        raise RuntimeError("could not read the Lesson ticket count")
    task.step(f"Lessons: read {found.group(1)} ticket(s) left")
    return int(found.group(1))


def location_name(task) -> str:
    """Read the name of the location whose map is open.

    Args:
        task: The running `BaseBATask`, on the Select Location page.

    Returns:
        The name with its "Rank N" stripped, such as "Schale Office".
    """
    return LOCATION_RANK.sub("", " ".join(task.read_texts(LOCATION_BOX))).strip()


def map_loaded(task) -> bool:
    """Say whether the location's map has finished loading, by its All Locations button.

    Args:
        task: The running `BaseBATask`, on the Select Location page.

    Returns:
        True when the button reads "All Locations" rather than "Now Loading".
    """
    return "All Locations" in " ".join(task.read_texts(ALL_LOCATIONS_BOX))


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# Choosing a room


def score(room: Room) -> int:
    """Count the students a lesson in this room would still help.

    Args:
        room: A card from `read_rooms`.

    Returns:
        How many of its ranks are under `RANK_CAP`, or 0 when the room was held today.
    """
    return 0 if room.done else sum(rank < RANK_CAP for rank in room.ranks)


def pick(rooms: list[Room], bar: int) -> Room | None:
    """Choose the room the next ticket goes to.

    Args:
        rooms: The cards from `read_rooms`.
        bar: The lowest score a room may have, from the lap's `BARS` entry. At 0 any room not done with a student in it passes.

    Returns:
        The highest-scoring room that passes, ties going to the lower ranks under `RANK_CAP`, or None when none passes.
    """
    passing = [room for room in rooms if not room.done and room.ranks and score(room) >= bar]
    return min(passing, key=lambda room: (-score(room), sum(rank for rank in room.ranks if rank < RANK_CAP)), default=None)


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# Holding a lesson


def hold_lesson(task, room: Room):
    """Spend one ticket on a room, from the All Locations panel and back to it.

    A "Relationship rank up!" card shows between Start and the report only when a student ranked up, and the wait clears it on the way.

    Args:
        task: The running `BaseBATask`, with the panel open and a ticket left.
        room: The card from `pick` to hold the lesson in.
    """
    task.click_through(room.point, ALL_LOCATIONS, {LOCATION_INFO})
    task.click_through(START, LOCATION_INFO, {LESSON_REPORT}, REPORT_TIMEOUT)
    task.click_through(REPORT_CONFIRM, LESSON_REPORT, {ALL_LOCATIONS})


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# The part


class LessonsPart(Part):
    """Spend the Lesson tickets, best rooms first, loosening the bar each lap until the tickets run out."""

    name = "Lessons"
    counts = ("Tickets used",)
    description = "Spends Lesson tickets, rooms with students under rank 20 first."
    info = "Later laps take any room not held today, so no ticket is left."

    def enter(self, task) -> bool:
        """Open the first location's map from wherever the game is, unless there are no tickets, by the lobby's dot or the Lesson page's count.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True once the map is up. False when the lobby shows no dot on Lesson, or the page reads 0 tickets.
        """
        if task.nothing_badged(LESSON, BADGE_ANY):
            task.log_info(f"{self.name}: no dot on Lesson")
            return False
        task.go(LESSON)
        if tickets_left(task, PAGE_TICKETS_BOX) == 0:
            task.log_info(f"{self.name}: no tickets left")
            return False
        task.click_through(FIRST_LOCATION, LESSON, {LOCATION})
        return True

    def open_panel(self, task):
        """Open the All Locations panel over the map.

        Args:
            task: The running `DailyRunTask`, on a location's map.
        """
        task.click_through(ALL_LOCATIONS_BUTTON, LOCATION, {ALL_LOCATIONS}, timeout=15, retry_after=PANEL_RETRY)

    def close_panel(self, task):
        """Close the All Locations panel, back to the map.

        Args:
            task: The running `DailyRunTask`, with the panel open.
        """
        task.click_through(PANEL_X, ALL_LOCATIONS, {LOCATION})

    def next_location(self, task, name: str) -> str:
        """Go on to the next location with the map's right arrow. After the last location it comes round to the first.

        Args:
            task: The running `DailyRunTask`, on a location's map.
            name: The location being left, from `location_name`.

        Returns:
            The new location's name.

        Raises:
            TimeoutError: The map still showed `name` after two taps.
        """
        for _ in range(2):
            task.click_relative(*NEXT_LOCATION)
            if task.wait_until(lambda: map_loaded(task) and location_name(task) not in ("", name), time_out=NEXT_WAIT, settle_time=NEXT_SETTLE):
                return location_name(task)
        raise TimeoutError(f"{self.name}: the map stayed on {name}")

    def run(self, task) -> Result:
        """Walk the locations lap by lap, holding lessons in the rooms that pass the lap's bar.

        A lap ends when the arrow brings back a location already seen in it. The part stops at 0 tickets or after the last bar's lap.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when a ticket was spent, SKIPPED when none was.
        """
        if not self.enter(task):
            return Result.SKIPPED
        name = location_name(task)
        spent = 0
        for bar in BARS:
            seen = set()
            while name not in seen:
                seen.add(name)
                self.open_panel(task)
                while (tickets := tickets_left(task)) > 0 and (room := pick(read_rooms(task), bar)):
                    task.log_info(f"Lesson in {room.name} at {name}, ranks {room.ranks}, {tickets} tickets left")
                    hold_lesson(task, room)
                    spent += 1
                    used = f"{spent}/{spent + tickets - 1}"
                    task.tally("Tickets used", used, f"{used} tickets used")
                self.close_panel(task)
                if tickets == 0:
                    return self.report(task, spent, tickets)
                name = self.next_location(task, name)
        return self.report(task, spent, tickets)

    def report(self, task, spent: int, tickets: int) -> Result:
        """Say how many lessons were held and end the part.

        Args:
            task: The running `DailyRunTask`.
            spent: Lessons held this run.
            tickets: Lesson tickets left, as last read.

        Returns:
            DONE when a ticket was spent, SKIPPED when none was.
        """
        if spent:
            task.step(f"{self.name}: held {spent}, {tickets} tickets left")
            return Result.DONE
        task.log_info(f"{self.name}: no room to hold a lesson in, {tickets} tickets left" if tickets else f"{self.name}: no tickets left")
        return Result.SKIPPED
