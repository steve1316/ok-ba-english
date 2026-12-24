"""Shared base for every Blue Archive task.

Screen reads use fractions of a 16:9 frame, so one code path serves the Steam client and the emulator.
"""

import os
import re
import time
from collections.abc import Callable
from collections.abc import Iterable
from typing import Any
from typing import NamedTuple

import cv2
import numpy as np
import win32api
import win32con
import win32gui
import win32process
from ok import BaseTask
from ok import TaskDisabledException

from src.tasks.pages import BACK
from src.tasks.pages import BADGES
from src.tasks.pages import CAFE_1
from src.tasks.pages import CAFE_2
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import CAMPAIGN_PAGES
from src.tasks.pages import DANGEROUS
from src.tasks.pages import DIALOGS
from src.tasks.pages import ENTRY
from src.tasks.pages import FAQ
from src.tasks.pages import FULL
from src.tasks.pages import GUIDE
from src.tasks.pages import HOME
from src.tasks.pages import LOADING
from src.tasks.pages import LOBBY
from src.tasks.pages import LOGIN
from src.tasks.pages import OVERFLOW
from src.tasks.pages import PAGES
from src.tasks.pages import POPUPS
from src.tasks.pages import Probe
from src.tasks.pages import RANK_UP
from src.tasks.pages import REWARD
from src.tasks.pages import SOCIAL
from src.tasks.pages import STORY
from src.tasks.pages import TITLE

# Frame height that probe OCR reads at. Smaller frames are upscaled to it, since 720p titles misread ("Maillbox"). 2x splits long titles.
OCR_HEIGHT = 1080
# Seconds a screen may still show after its click before the click counts as dropped. A page holds ~350 ms and then fades ~300 ms.
RETRY_AFTER = 1.5
# Seconds a page must show before a wait returns it, since the game drops input on a page still animating in. A new lobby
# dropped clicks 0.4s and 0.66s in and took most from 0.7s on. At 1.0s, 26 of 27 Steam hops and 22 of 22 MuMu hops took the first click.
SETTLE = 1.0
# HSV saturation above which a button counts as lit. Claim All reads 208-255 when yellow and 3-11 when grey.
LIT_SATURATION = 100
# Half the side of the square a badge check reads, as a fraction of frame width. The dot is ~10 px across at 2137 wide.
BADGE_RADIUS = 0.012
# Share of that square that must be badge red. A dot fills ~3.9% of it and an icon with no dot 0%.
BADGE_SHARE = 0.015
# The badge red as HSV bounds for `cv2.inRange`, in two ranges since red's hue wraps past 180.
BADGE_RED = (((0, 150, 150), (8, 255, 255)), ((172, 150, 150), (180, 255, 255)))
# The yellow some icons' dot turns instead, read at hue 22 on Cafe and Lesson.
BADGE_YELLOW = ((12, 150, 150), (32, 255, 255))
# Either colour, for the icons that show both.
BADGE_ANY = (*BADGE_RED, BADGE_YELLOW)
# Seconds between wheel notches. Notches sent back to back merge into one.
WHEEL_GAP = 0.1
# Seconds a wait may last in all, loading screens included, before it gives up on a game that never finishes loading.
LOADING_CAP = 300
# Seconds a page or dialog gets to open, loading screens not counted. A slow night on MuMu took up to 21s where 4s is usual.
PAGE_TIMEOUT = 30
# Popup action that clicks the popup's own template where it matched, for an icon the Android client draws elsewhere.
ICON = "icon"
# What clears each popup: a click point in frame fractions, a key name, or `ICON`.
POPUP_ACTIONS = {
    # Cancel. Confirm, beside it at (0.598, 0.699), quits the game.
    "quit": (0.401, 0.700),
    "menu": "esc",
    # The help slides' X.
    FAQ: (0.794, 0.184),
    # "CLICK TO START", or "TOUCH TO START" on Android.
    TITLE: (0.5, 0.868),
    # The Notice web view's X.
    "notice": ICON,
    # The restore button. A tap can be dropped, which the wait's retry covers.
    "lobby_idle": ICON,
    # "CLICK TO CONTINUE" under the reward list.
    REWARD: (0.5, 0.878),
    # Confirm. The notice closes and leaves the claim unclaimed.
    FULL: (0.5, 0.732),
    # Confirm. The AP is in the mailbox already.
    OVERFLOW: (0.5, 0.70),
    # The Cafe visitor Guide's Confirm.
    GUIDE: (0.5, 0.638),
    # Tap anywhere. Shown only when a student ranked up, after a lesson or a headpat.
    RANK_UP: (0.5, 0.5),
    # The lobby's Social menu has no close button.
    SOCIAL: "esc",
}
# The one emulator display the templates and click points are measured on. `wm size` may report it either way round.
ANDROID_SIZE = (1920, 1080)
ANDROID_DPI = 240
# Seconds an emulator list swipe takes. A slow swipe scrolls the Shop grid ~1:1, and a quick one flings it past where it was aimed.
SWIPE_TIME = 1.5
# Cursor moves a Steam list drag is split into, one per frame. The game ignores a drag that jumps straight to its end.
DRAG_STEPS = 20
# Window classes of the desktop itself, which fills the monitor whenever nothing else has focus.
DESKTOP_CLASSES = {"Progman", "WorkerW"}
# Info rows: the framework's last logged line, kept on top, and how long the run took, added above it once the run ends.
LOG_ROW = "Log"
ELAPSED_ROW = "Time Elapsed"
# A single part's row for how it ended, and Daily Run's row counting how its parts ended.
RESULT_ROW = "Result"
SUMMARY_ROW = "Summary"
# How the Log row names a page being opened, where the page's own name reads badly.
PAGE_TITLES = {CAFE_1: "Cafe 1", CAFE_2: "Cafe 2"}
# What a part's row reads before the part ends. `UNREAD` holds the Log row's place until something is logged.
WAITING = "Waiting"
RUNNING = "Running"
UNREAD = "-"


class Tally(NamedTuple):
    """One count a part keeps, shown as its own row on a single part and inside the part's row on Daily Run."""

    # The value as the single part's row shows it, such as "5/5".
    value: str
    # The same count as words for Daily Run's row, such as "5/5 tickets used". "" leaves it off that row.
    phrase: str


class DangerousPopup(RuntimeError):
    """A popup from `DANGEROUS` is up, such as a purchase prompt. Nothing was clicked, and the whole run has to stop."""


def in_lines(boxes: list[Any]) -> list[Any]:
    """Order OCR boxes line by line, left to right. ok-script orders the words of one line by their few pixels of height jitter.

    Args:
        boxes: ok-script's text boxes from one read.

    Returns:
        The same boxes, so words on a line join into the sentence the screen shows.
    """
    lines: list[list[Any]] = []
    for box in sorted(boxes, key=lambda box: box.y + box.height / 2):
        # A box whose middle is above the bottom of the line's first box shares that line.
        if lines and box.y + box.height / 2 < lines[-1][0].y + lines[-1][0].height:
            lines[-1].append(box)
        else:
            lines.append([box])
    return [box for line in lines for box in sorted(line, key=lambda box: box.x)]


def upscaler(scale: float) -> Callable[[np.ndarray], np.ndarray]:
    """Make an OCR `frame_processor` that enlarges each cropped box before it is read.

    Args:
        scale: How many times larger, from `read_texts`' frame height or a caller's own constant.

    Returns:
        The processor, for ok-script's `ocr`.
    """
    return lambda image: cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)


def capitalized(text: str) -> str:
    """Capitalize the first letter and leave the rest as it is, unlike `str.capitalize`.

    Args:
        text: The words, from the caller.

    Returns:
        The words, or "" for "".
    """
    return text[:1].upper() + text[1:]


def titled(page: str) -> str:
    """Name a page or popup as the Log row writes it.

    Args:
        page: A name from `pages.py`, such as "mission_info".

    Returns:
        The name from `PAGE_TITLES`, or the name in words with capitals.
    """
    return PAGE_TITLES.get(page, page.replace("_", " ").title())


def number(texts: list[str]) -> int | None:
    """Read the first whole number among OCR texts, such as "2,356".

    Args:
        texts: What `read_texts` read in one box.

    Returns:
        The number, or None when no text is one.
    """
    return next((int(text.replace(",", "")) for text in texts if text.replace(",", "").isdigit()), None)


def foreign_full_screen(game_hwnd: int) -> bool:
    """Tell whether another program's full-screen window is in front, where moving the cursor fails or lands in that program.

    Args:
        game_hwnd: The game window's handle, from the task's `hwnd` window.

    Returns:
        True when the foreground window is not the game, not this app and not the desktop, and covers its whole monitor.
    """
    front = win32gui.GetForegroundWindow()
    if not front or front == game_hwnd or win32gui.GetClassName(front) in DESKTOP_CLASSES:
        return False
    owner = win32process.GetWindowThreadProcessId(front)[1]
    if owner in (os.getpid(), win32process.GetWindowThreadProcessId(game_hwnd)[1]):
        return False
    left, top, right, bottom = win32gui.GetWindowRect(front)
    m_left, m_top, m_right, m_bottom = win32api.GetMonitorInfo(win32api.MonitorFromWindow(front))["Monitor"]
    return left <= m_left and top <= m_top and right >= m_right and bottom >= m_bottom


def clock(seconds: float) -> str:
    """Format a duration like the header's own clock, "0:14" or "1:02:03".

    Args:
        seconds: The duration, from a run's or a part's start time.

    Returns:
        Minutes and seconds, led by hours when there are any.
    """
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


class BaseBATask(BaseTask):
    """Base class the Blue Archive tasks share: knowing which screen is up, and getting to another one."""

    # True on a task that shows a part's counts as rows of their own, with a Result row, instead of one row named after the part.
    tally_rows = False

    def __init__(self, *args: Any, **kwargs: Any):
        """Start each task not yet sure the login popups are gone.

        Args:
            *args: Passed through to `BaseTask` by the framework.
            **kwargs: Passed through to `BaseTask` by the framework.
        """
        super().__init__(*args, **kwargs)
        # True once the lobby showed with no login popup over it. Until then every wait also looks for `LOGIN` popups.
        self.lobby_seen = False
        # The frame `texts_seen` was read from, and its OCR results by box, so each box is read at most once per frame.
        self.texts_frame = None
        self.texts_seen = {}
        # "<part name>: " while a part runs, and what it has logged behind that, for its Info row.
        self.part_prefix = ""
        self.part_lines: list[str] = []
        # The running part's Info row, "" between parts, and its counts by row label.
        self.part_row = ""
        self.part_tallies: dict[str, Tally] = {}
        # The page or popup last logged, so a screen is named once for as long as it stays.
        self.logged_page: str | None = None
        # When a wait last saw a loading screen, which means the game took the click before it.
        self.loading_at = 0.0

    def log_info(self, message: str, *args: Any, **kwargs: Any):
        """Log as the framework does, and keep the running part's own lines for its Info row.

        Args:
            message: The line. One that starts with the running part's name and a colon goes on its row.
            *args: Passed to the framework.
            **kwargs: Passed to the framework.
        """
        super().log_info(message, *args, **kwargs)
        if self.part_prefix and message.startswith(self.part_prefix):
            self.part_lines.append(message.removeprefix(self.part_prefix))

    def step(self, message: str):
        """Log what the bot is doing now, which the Log row shows, without adding it to the part's row.

        Args:
            message: The line.
        """
        super().log_info(message)

    def click_relative(self, x: float, y: float, *args: Any, **kwargs: Any) -> Any:
        """Click as the framework does, and say where on the Log row.

        Args:
            x: Fraction of frame width.
            y: Fraction of frame height.
            *args: Passed to the framework.
            **kwargs: Passed to the framework.

        Returns:
            What the framework returns.
        """
        self.step(f"Clicking at ({x:.3f}, {y:.3f})")
        return super().click_relative(x, y, *args, **kwargs)

    def send_key(self, key: str, *args: Any, **kwargs: Any) -> Any:
        """Press a key as the framework does, and name it on the Log row.

        Args:
            key: The key.
            *args: Passed to the framework, the first being how long to hold the key.
            **kwargs: Passed to the framework.

        Returns:
            What the framework returns.
        """
        held = kwargs.get("down_time", args[0] if args else 0)
        self.step(f"Holding {key.upper()} for {held}s" if held >= 1 else f"Pressing {key.title()}")
        return super().send_key(key, *args, **kwargs)

    def swipe_relative(self, from_x: float, from_y: float, to_x: float, to_y: float, *args: Any, **kwargs: Any) -> Any:
        """Swipe as the framework does, and say where on the Log row.

        Args:
            from_x: Where the swipe starts, as a fraction of frame width.
            from_y: Where it starts, as a fraction of frame height.
            to_x: Where it ends, as a fraction of frame width.
            to_y: Where it ends, as a fraction of frame height.
            *args: Passed to the framework.
            **kwargs: Passed to the framework.

        Returns:
            What the framework returns.
        """
        self.step(f"Swiping from ({from_x:.2f}, {from_y:.2f}) to ({to_x:.2f}, {to_y:.2f})")
        return super().swipe_relative(from_x, from_y, to_x, to_y, *args, **kwargs)

    def tally(self, label: str, value: Any, phrase: str = ""):
        """Set one of the running part's counts, and show it right away.

        Args:
            label: The count's row on a single part, such as "Tickets used".
            value: The count as that row shows it.
            phrase: The count as words for Daily Run's row. "" leaves it off that row.
        """
        self.part_tallies[label] = Tally(str(value), phrase)
        if not self.part_row:
            return
        if self.tally_rows:
            self.info[label] = str(value)
        else:
            said = self.part_said()
            self.info[self.part_row] = f"{RUNNING}: {said}" if said else RUNNING

    def tally_joined(self, label: str, *items: str) -> str:
        """Add items to a count that lists what was done, without writing it.

        Args:
            label: The count's name, as given to `tally`.
            *items: What to add, from the caller.

        Returns:
            The count's value with the items after it, comma separated, for the caller to pass to `tally`.
        """
        return ", ".join(filter(None, [self.tally_value(label), *items]))

    def tally_value(self, label: str) -> str:
        """Read one of the running part's counts, to add to it.

        Args:
            label: The count's label, as `tally` took it.

        Returns:
            Its value, or "" when it has not been set.
        """
        tally = self.part_tallies.get(label)
        return tally.value if tally else ""

    def part_said(self) -> str:
        """Put what the running part has done into words: its counts, or its own log lines when it counted nothing.

        Returns:
            The words with a capital first letter, or "" when there is nothing to say.
        """
        said = ", ".join(tally.phrase for tally in self.part_tallies.values() if tally.phrase)
        said = said or ". ".join(dict.fromkeys(line.rstrip(".") for line in self.part_lines if line))
        return capitalized(said)

    def run_part(self, part: Any, row: str, from_lobby: bool = False) -> Any:
        """Run a part, showing its progress while it runs, then how it ended, how long it took and what it did.

        Daily Run keeps this in one row per part. A task with `tally_rows` shows it in a Result row, with a row per count.

        Args:
            part: The `Part` to run.
            row: Its Info row, which differs from the part's name when the part is listed more than once.
            from_lobby: True to go to the lobby first even when the part could start where the game is.

        Returns:
            The part's `Result`.

        Raises:
            Exception: Whatever the part raised, once its row says so.
        """
        info_row = RESULT_ROW if self.tally_rows else row
        self.info[info_row] = RUNNING
        self.part_prefix, self.part_lines = f"{part.name}: ", []
        self.part_row, self.part_tallies = row, {}
        self.step(f"{part.name}: starting")
        started = time.monotonic()
        ended, reason = "Stopped", ""
        try:
            if from_lobby or not part.can_start_here(self):
                self.go_lobby()
            result = part.run(self)
            ended = result.value.capitalize()
            return result
        except TaskDisabledException:
            raise
        except Exception as error:
            ended = "Failed"
            reason = str(error.args[0]).removeprefix(self.part_prefix) if error.args else type(error).__name__
            reason = capitalized(reason) + ("" if reason.endswith(".") else ".")
            raise
        finally:
            said = self.part_said()
            line = f"{ended} in {clock(time.monotonic() - started)}" + (f": {said}" if said else "") + (f"\n{reason}" if reason else "")
            self.info[info_row] = line
            self.step(f"{part.name}: {ended.lower()}")
            self.part_prefix, self.part_row = "", ""

    def info_preview(self) -> dict:
        """Give the rows the Info tab shows before the task has any of its own, for `src.fixes.info_table`.

        Returns:
            Row names and values. Empty here, which leaves the tab hidden until the task runs.
        """
        return {}

    def enable(self):
        """Queue the task, forgetting the last run's start so one stopped while still queued adds no time."""
        if not self.enabled:
            self.start_time = 0
            self.logged_page = None
        super().enable()

    def disable(self):
        """Stop the task, leaving the run's time as the top Info row whether it finished, was stopped or crashed.

        Only the first call adds it, since the executor disables a task again once it is off.
        """
        if self.enabled and self.start_time:
            self.info = {ELAPSED_ROW: clock(time.time() - self.start_time), **self.info}
        super().disable()

    def part_config(self) -> dict:
        """Give the config a part's own settings are read from.

        Returns:
            This task's config. A single-part task overrides it to read Daily Run's.
        """
        return self.config

    def later_parts(self) -> list[Any] | None:
        """List the parts still to run after the running one.

        Returns:
            None, as a task running one part has no list. Daily Run overrides it.
        """
        return None

    def retry_after_ap(self, part: Any, waiting: str):
        """Take a part to run once a later one has spent AP. A task running one part has no later one, so this does nothing. Daily Run overrides it.

        Args:
            part: The `Part` that finishes what the running one was refused.
            waiting: What its Info row says until it runs.
        """

    def popups(self) -> set[str]:
        """Name the popups a wait should clear: `POPUPS`, plus `LOGIN` until the lobby has been seen.

        Returns:
            The popup names to look for.
        """
        return set(POPUPS) if self.lobby_seen else set(POPUPS) | set(LOGIN)

    def read_boxes(self, box: tuple[float, float, float, float]) -> list[Any]:
        """OCR one box of the current frame, upscaled first when the frame is under `OCR_HEIGHT`. A box already read on this frame is not read again.

        Args:
            box: `(x, y, to_x, to_y)` in frame fractions, from a `Probe` or a part's own reading box.

        Returns:
            ok-script's text boxes, line by line and left to right, placed in frame pixels.
        """
        if self.texts_frame is not self.frame:
            self.texts_frame, self.texts_seen = self.frame, {}
        if box not in self.texts_seen:
            height, width = self.frame.shape[:2]
            scale = OCR_HEIGHT / height
            found = self.ocr(*box, frame_processor=upscaler(scale) if scale > 1 else None)
            if scale > 1:
                # ok-script places each text by the upscaled crop, so it is scaled back down around the crop's corner.
                left, top = round(box[0] * width), round(box[1] * height)
                for text in found:
                    text.x, text.y = left + round((text.x - left) / scale), top + round((text.y - top) / scale)
                    text.width, text.height = round(text.width / scale), round(text.height / scale)
            self.texts_seen[box] = in_lines(found)
        return self.texts_seen[box]

    def read_texts(self, box: tuple[float, float, float, float]) -> list[str]:
        """OCR one box of the current frame through `read_boxes`.

        Args:
            box: `(x, y, to_x, to_y)` in frame fractions, from a `Probe`.

        Returns:
            Each text OCR found in the box, line by line and left to right.
        """
        return [text.name for text in self.read_boxes(box)]

    def find_probe(self, probe: Probe) -> tuple[float, float] | None:
        """Find where a probe matches on the current frame: its icon as either client draws it, or its title text.

        A title is read without the upscale `read_texts` gives a frame under `OCR_HEIGHT`, since ok-script does not scale the boxes back.

        Args:
            probe: A `Probe` from `pages.py`.

        Returns:
            The centre of the match in frame fractions, or None when the probe does not match.
        """
        if probe.feature:
            matches = (self.find_one(feature) for feature in filter(None, (probe.feature, probe.android_feature)))
        else:
            matches = self.ocr(*probe.box, match=probe.title)
        box = next(filter(None, matches), None)
        return None if box is None else self.box_centre(box)

    def box_centre(self, box: Any) -> tuple[float, float]:
        """Give an OCR or template box's centre in frame fractions, the form `click_relative` takes.

        Args:
            box: A box from `read_boxes`, `ocr` or `find_one`.

        Returns:
            The centre as fractions of frame width and height.
        """
        x, y = box.center()
        return x / self.width, y / self.height

    def hsv_patch(self, x: float, y: float, half: int) -> np.ndarray:
        """Crop the square around a point of the current frame and convert it to HSV.

        Args:
            x: Square centre as a fraction of frame width, from `button_lit` or `badge_shown`.
            y: Square centre as a fraction of frame height.
            half: Half the square's side in pixels, cut short at the frame's edges.

        Returns:
            The HSV pixels of the square.
        """
        height, width = self.frame.shape[:2]
        cx, cy = int(x * width), int(y * height)
        return cv2.cvtColor(self.frame[max(cy - half, 0):cy + half + 1, max(cx - half, 0):cx + half + 1], cv2.COLOR_BGR2HSV)

    def button_lit(self, x: float, y: float) -> bool:
        """Say whether the button at a point is lit (yellow) rather than grey, from its colour saturation.

        Args:
            x: A claim button's centre as a fraction of frame width.
            y: The same centre as a fraction of frame height.

        Returns:
            True when the saturation around the point is above `LIT_SATURATION`.
        """
        return float(self.hsv_patch(x, y, 2)[..., 1].mean()) > LIT_SATURATION

    def colour_share(self, x: float, y: float, half: int, *ranges: tuple[tuple[int, int, int], tuple[int, int, int]]) -> float:
        """Measure how much of the square around a point falls in any of some HSV ranges.

        Args:
            x: Square centre as a fraction of frame width, from the caller's constant.
            y: Square centre as a fraction of frame height.
            half: Half the square's side in pixels.
            ranges: (low, high) HSV bounds, as `cv2.inRange` takes them. Red needs two, since its hue wraps past 180.

        Returns:
            The share of the square's pixels inside any range, 0-1.
        """
        patch = self.hsv_patch(x, y, half)
        mask = np.zeros(patch.shape[:2], np.uint8)
        for low, high in ranges:
            mask |= cv2.inRange(patch, low, high)
        return np.count_nonzero(mask) / mask.size

    def nothing_badged(self, page: str, colours: tuple = BADGE_RED) -> bool:
        """Say whether the lobby is up and shows no badge dot on a page's icon, so the page has nothing to claim.

        Args:
            page: A page name in `BADGES`, from the part asking.
            colours: HSV ranges the dot may be, passed to `badge_shown`.

        Returns:
            True only on the lobby with no dot. Any other screen says False, since its pixels say nothing about the badge.
        """
        return not self.badge_shown(*BADGES[page], colours) and self.current_page({LOBBY}) == LOBBY

    def badge_shown(self, x: float, y: float, colours: tuple = BADGE_RED, share: float = BADGE_SHARE) -> bool:
        """Say whether a badge dot shows at a point.

        Args:
            x: Dot centre as a fraction of frame width, from `BADGES`.
            y: Dot centre as a fraction of frame height, from `BADGES`.
            colours: HSV ranges that count as the dot, `BADGE_RED` unless the icon also shows another.
            share: Least share of the square that counts, raised by a caller whose dot has a like colour behind it.

        Returns:
            True when at least `share` of the square around the point is in `colours`.
        """
        half = int(BADGE_RADIUS * self.frame.shape[1])
        return self.colour_share(x, y, half, *colours) >= share

    def current_page(self, names: Iterable[str] | None = None) -> str | None:
        """Name the page or popup on the current frame.

        Popups are checked first, since one leaves the page under it visible. A title matches any run of a box's OCR pieces joined, since OCR
        splits some titles into words and a box can catch a stray word beside one. So a title read from the same box earlier hides a later
        one even when only the later one is asked for, as "Cash Shop" split in two would otherwise pass for "Shop".

        Args:
            names: Page and popup names to check, from `PAGES` and `POPUPS`. None checks every one.

        Returns:
            The first name whose probe matches, or None when no probe does.
        """
        probes = [*DANGEROUS.values(), *LOGIN.values(), *POPUPS.values(), *DIALOGS.values(), *LOADING.values(), *PAGES.values()]
        wanted = {probe.name for probe in probes} if names is None else set(names)
        # The boxes a wanted title is read from. Each is read once a frame, so checking the other titles in them costs no OCR.
        shared = {probe.box for probe in probes if probe.title and probe.name in wanted}
        # The boxes where a title not asked for already matched, which hides every later title read from them.
        hidden = set()
        for probe in probes:
            if probe.feature:
                if probe.name in wanted and self.find_probe(probe):
                    return probe.name
                continue
            if probe.box not in shared or probe.box in hidden:
                continue
            pieces = self.read_texts(probe.box)
            runs = (" ".join(pieces[start:end]) for start in range(len(pieces)) for end in range(start + 1, len(pieces) + 1))
            if any(probe.title.search(run) for run in runs):
                if probe.name in wanted:
                    return probe.name
                hidden.add(probe.box)
        return None

    def dialog_over(self, name: str, wanted: set[str]) -> str | None:
        """Name a dialog over a page or dialog, since a title reads through a dialog's dim overlay.

        Args:
            name: What `current_page` named, from `PAGES` or `DIALOGS`. `DIALOGS` lists topmost first, so only those before it can cover it.
            wanted: Names the caller accepts, which never count as covering, from `wait_any`'s `names`.

        Returns:
            The dialog on top, or None when nothing covers `name` or it is a popup, which nothing covers.
        """
        order = list(DIALOGS)
        if name in DIALOGS:
            above = order[:order.index(name)]
        elif name in PAGES:
            above = order
        else:
            return None
        return self.current_page(set(above) - wanted)

    def dismiss_popup(self, seen: str | None = None) -> str | None:
        """Clear the known popup on the current frame.

        Args:
            seen: The popup `current_page` already named on this frame, to skip a second look. None looks for one.

        Returns:
            The popup name it handled, or None when no known popup is up.
        """
        if seen is None:
            seen = self.current_page(POPUPS)
        action = POPUP_ACTIONS.get(seen)
        if action == ICON:
            action = self.find_probe((POPUPS | LOGIN)[seen])
        if action is None:
            return None
        self.step(f"Closing the {titled(seen)} popup")
        if isinstance(action, str):
            self.send_key(action)
        else:
            self.click_relative(*action)
        return seen

    def check_display(self):
        """Stop when the emulator is not at `ANDROID_SIZE` and `ANDROID_DPI`. The Steam client has no such setting, so it always passes.

        Raises:
            RuntimeError: The emulator's display differs. The message says what to set and what it is now.
        """
        if not self.is_adb():
            return
        # An "Override" line, when there is one, follows the "Physical" one and is what the game draws at.
        sizes = re.findall(r"(\d+)x(\d+)", self.adb_shell("wm size"))
        # Longest side first, since MuMu reports its size portrait.
        width, height = sorted(map(int, sizes[-1]), reverse=True)
        dpi = int(re.findall(r"\d+", self.adb_shell("wm density"))[-1])
        if (width, height) != ANDROID_SIZE or dpi != ANDROID_DPI:
            raise RuntimeError(f"Set the emulator to {ANDROID_SIZE[0]}x{ANDROID_SIZE[1]} at {ANDROID_DPI} DPI. It is at {width}x{height}, {dpi} DPI.")

    def wait_any(self, names: Iterable[str], timeout: float = PAGE_TIMEOUT, on_miss: Callable[[], None] | None = None, hold: float | None = None, keep: str | None = None) -> str:
        """Wait for one of `names` to show and hold, checking every frame, and clear known popups on the way.

        Once a popup in `names` has shown, `on_miss` is not called again, so a misread frame cannot make it click the popup away.
        A popup that is still up after its click is left alone for `RETRY_AFTER`, so a fading popup is not clicked again. A popup named in
        `names` is returned, not cleared, so the caller's next wait clears it. Time on a `LOADING` screen does not count toward `timeout`.

        Args:
            names: Page or popup names from `PAGES` and `POPUPS` that end the wait. Reaching the lobby sets `lobby_seen`.
            timeout: Seconds before giving up, loading screens not counted.
            on_miss: Called on each frame that shows neither a target, a popup nor a loading screen, such as a tap to skip an animation.
            hold: Seconds a target must keep showing before it counts, and a dialog over it then starts the hold again. None holds for `SETTLE`.
            keep: A popup this wait leaves to `on_miss` instead of clearing, such as the one the caller's own click is moving on.

        Returns:
            The name that showed.

        Raises:
            TimeoutError: None of `names` showed within `timeout`, or the wait passed `LOADING_CAP`.
            DangerousPopup: A popup from `DANGEROUS` showed. Nothing is clicked.
        """
        targets = set(names)
        hold = SETTLE if hold is None else hold
        start = checked = time.time()
        deadline = start + timeout
        handled = None
        handled_at = 0.0
        popup_shown = False
        # What the last probe named, and when that began showing on an unbroken run of frames.
        shown, shown_at = None, 0.0
        while True:
            popups = self.popups() - {keep}
            last = self.current_page(targets | popups | set(DANGEROUS) | set(LOADING))
            now = time.time()
            if last != shown:
                shown, shown_at = last, now
            if last and last != self.logged_page:
                self.step(f"Seeing {titled(last)}")
                self.logged_page = last
            if last in DANGEROUS:
                raise DangerousPopup(f"stopped on {last}")
            popup_shown = popup_shown or (last in targets and last in POPUPS)
            if last in targets and now - shown_at >= hold:
                # Checked once the hold is up, not on every frame. A covered target starts its hold again once the dialog closes.
                cover = self.dialog_over(last, targets)
                if cover is None:
                    self.lobby_seen = self.lobby_seen or last == LOBBY
                    return last
                shown = last = cover
            if last not in targets:
                if last in LOADING:
                    self.loading_at = now
                    deadline += now - checked
                elif last in popups:
                    if last != handled or now - handled_at > RETRY_AFTER:
                        handled, handled_at = self.dismiss_popup(last), now
                elif on_miss and not popup_shown:
                    on_miss()
                if now > deadline or now - start > LOADING_CAP:
                    raise TimeoutError(f"waited {now - start:.0f}s for {sorted(targets)}, last saw {last}")
            checked = now
            self.next_frame()

    def click_through(self, point: tuple[float, float], source: str, targets: Iterable[str], timeout: float = PAGE_TIMEOUT, hold: float | None = None, retry_after: float = RETRY_AFTER) -> str:
        """Click, then wait for one of `targets`, clicking again only if `source` held the whole `retry_after` without moving.

        A loading screen starts the `retry_after` over, since a second click could land on the page that is opening.

        Args:
            point: Where to click, in frame fractions.
            source: The page the click leaves, from `PAGES`.
            targets: The pages or popups the click can open, from `PAGES` and `POPUPS`.
            timeout: Seconds before giving up.
            hold: Seconds a target must hold, as `wait_any` takes it.
            retry_after: Seconds `source` must hold before the click is sent again, longer for a dialog that leaves `source` showing under it.

        Returns:
            The name that showed.

        Raises:
            TimeoutError: None of `targets` showed within `timeout`.
        """
        self.click_relative(*point)
        held_since = time.time()

        def retry_if_dropped():
            """Click again once `source` has held for `retry_after` since the last click."""
            nonlocal held_since
            if self.current_page({source}) != source:
                held_since = None
                return
            held_since = max(held_since or time.time(), self.loading_at)
            if time.time() - held_since > retry_after:
                self.click_relative(*point)
                held_since = time.time()

        # A popup `source` is left to the retry, since its own clear lands elsewhere, such as between a reward's Go to Lobby and Confirm.
        return self.wait_any(targets, timeout, on_miss=retry_if_dropped, hold=hold, keep=source)

    def scroll_list(self, start: tuple[float, float], end: tuple[float, float]):
        """Scroll a list by dragging across it: a slow swipe on the emulator, a real-cursor drag on Steam, which ignores posted drags.

        Args:
            start: Where the drag begins, in frame fractions.
            end: Where it ends, in frame fractions.

        Raises:
            RuntimeError: Another program's full-screen window is in front, or the drag did not reach the game.
        """
        if self.is_adb():
            self.swipe_relative(*start, *end, duration=SWIPE_TIME, settle_time=0)
            return
        if foreign_full_screen(self.hwnd.hwnd):
            raise RuntimeError("another program's full-screen window is in front, so the list cannot be scrolled")
        self.step(f"Dragging the list from ({start[0]:.2f}, {start[1]:.2f}) to ({end[0]:.2f}, {end[1]:.2f})")
        hands = self.executor.interaction
        points = [(round((start[0] + (end[0] - start[0]) * step / DRAG_STEPS) * self.width),
                   round((start[1] + (end[1] - start[1]) * step / DRAG_STEPS) * self.height)) for step in range(DRAG_STEPS + 1)]

        stopped = []

        def drag() -> bool:
            """Press at the first point, move through the rest one frame apart, and release at the last, even when a Stop cuts it short.

            Returns:
                True once the button is released.
            """
            hands.do_mouse_down(*points[0])
            try:
                for point in points[1:]:
                    self.next_frame()
                    hands.post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, hands.make_mouse_position(*point))
            except Exception as error:
                # `operate` would swallow this, so it is carried out and raised again below.
                stopped.append(error)
            finally:
                hands.do_mouse_up(*points[-1])
            return not stopped

        done = hands.operate(drag)
        if stopped:
            raise stopped[0]
        if not done:
            raise RuntimeError("the list drag did not reach the game - see the app log")

    def turn_wheel(self, count: int) -> bool:
        """Turn the mouse wheel over the Steam client, which may be in the background. The game's lists ignore it, but the Cafe zooms.

        The game drops a wheel message unless it is told it is the active window first, which Genshin's `operate` does.

        Args:
            count: Wheel notches. Positive scrolls up, negative scrolls down.

        Returns:
            True once every notch was posted. False when `operate` failed, which it logs.
        """
        hands = self.executor.interaction

        def notches() -> bool:
            """Post each notch with a gap so the game counts them all.

            Returns:
                True once every notch was posted.
            """
            for _ in range(abs(count)):
                hands.do_post_scroll(-1, -1, 1 if count > 0 else -1)
                self.sleep(WHEEL_GAP)
            return True

        return bool(hands.operate(notches))

    def go_lobby(self):
        """Return to the lobby: Home from a sub-page, Esc from a screen no probe knows, then Home if that lands on a sub-page.

        A story playing is skipped first, since its Menu button sits where Home does.

        Raises:
            RuntimeError: A story was playing and its menu did not open.
            TimeoutError: The lobby did not show within the default wait, or a story did not skip.
            DangerousPopup: A popup from `DANGEROUS` is up. Nothing is clicked.
        """
        page = self.current_page([*DANGEROUS, *self.popups(), *PAGES])
        if page == LOBBY:
            self.lobby_seen = True
            return
        self.step("Going to the Lobby")
        if page not in PAGES:
            if page is None:
                self.send_key("esc")
            # Closing a popup or an unknown screen can leave the sub-page under it.
            page = self.wait_any(set(PAGES))
        if page == STORY:
            # Imported here, since `battle` imports this module by way of `sweep`.
            from src.tasks.battle import skip_story
            page = skip_story(self, set(PAGES) - {STORY})
        if page != LOBBY:
            self.click_through(HOME, page, {LOBBY})

    def go(self, page: str, timeout: float = PAGE_TIMEOUT, hold: float | None = None):
        """Open `page` from wherever the game is, by way of the lobby. A page under Campaign reaches Campaign with Back instead.

        Args:
            page: A page name with an `ENTRY` click, such as `tasks`.
            timeout: Seconds to wait for the page after its click.
            hold: Seconds the page must hold, as `wait_any` takes it. 0 returns on its first frame, for a tap that cannot wait.

        Raises:
            TimeoutError: The page did not show within `timeout`.
        """
        if self.current_page({page}) == page:
            return
        self.step(f"Opening {titled(page)}")
        if page == CAMPAIGN:
            here = self.current_page([*DANGEROUS, *self.popups(), *PAGES])
            if here in CAMPAIGN_PAGES:
                # After a battle the game's Back goes straight to the Lobby.
                while here not in (CAMPAIGN, LOBBY):
                    # No hold, since a dropped Back is sent again. The page it ends on gets its own hold below.
                    here = self.click_through(BACK, here, CAMPAIGN_PAGES - {here} | {LOBBY}, timeout, hold=0)
                if self.wait_any({CAMPAIGN, LOBBY}, timeout, hold=hold if here == CAMPAIGN else None) == CAMPAIGN:
                    return
        self.go_lobby()
        self.click_through(ENTRY[page], LOBBY, {page}, timeout, hold)
