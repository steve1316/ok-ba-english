"""The Mission part: sweep the player's Multi-Sweep list, then the Normal and Hard stages they name, with AP.

The bot never edits a Multi-Sweep list, it only picks the tab and the rounds. A named stage is picked from a list, such as "24-3" or
"Hard 24-3", with its own runs. Areas and stages are found by reading what is shown, never by trusting the scroll.
"""

import re
from typing import Any
from typing import NamedTuple

from src.tasks.BaseBATask import number
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import MISSION_AREA
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import MULTI_SWEEP
from src.tasks.pages import SWEEP_CONTENT
from src.tasks.pages import SWEEP_DONE
from src.tasks.parts import OFF
from src.tasks.parts import CampaignPart
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.sweep import AP_BOX
from src.tasks.sweep import SUMMARY_CONFIRM
from src.tasks.sweep import close_info
from src.tasks.sweep import info_layout
from src.tasks.sweep import owned
from src.tasks.sweep import press_until
from src.tasks.sweep import press_until_changed
from src.tasks.sweep import skip_to_summary
from src.tasks.sweep import sweep

# A stage entry: an optional "Hard" or "H", the area, a dash, the stage 1-5 or A, and an optional "x" with the runs. "x0" is refused, not Max.
STAGE_ENTRY = re.compile(r"^(?:(hard|h)\s*)?(\d+)\s*-\s*([1-5a])\s*(?:x\s*([1-9]\d*))?$", re.IGNORECASE)
# The newest area the game has. A new area needs this raised, since the stage list is built from it.
LATEST_AREA = 30
# Normal areas with a stage A: every third one. Normal has stages 1-5, Hard 1-3.
A_STAGE_EVERY = 3
# The hidden setting holding each picked stage's runs, in the same order. 0 sweeps as many times as AP or Hard tries allow.
STAGE_RUNS = "_mission_stage_runs"
# The runs a stage starts with when it is added to the list.
DEFAULT_RUNS = 1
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
# Left of each tab's word, clear of its icon. The open Normal tab is filled dark blue there, HSV ~(105, 115, 95), the open Hard tab red,
# ~(0, 171, 198). A closed tab is white.
NORMAL_FILL = (0.58, 0.217)
HARD_FILL = (0.78, 0.217)
HARD_RED = (((0, 120, 150), (8, 255, 255)), ((170, 120, 150), (180, 255, 255)))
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
# The area page's Multi-Sweep button, bottom left.
MULTI_SWEEP_BUTTON = (0.42, 0.82)
# Multi-Sweep's list tabs 1-7: the first one's digit, and the step to the next.
TAB_X = 0.097
TAB_STEP = 0.124
TAB_Y = 0.224
# The active tab is filled dark blue, HSV ~(107, 152, 114), the others white. The fill is read this far left of the digit, clear of the glyph.
TAB_SWATCH_LEFT = 0.03
# Half the swatch's side, as a fraction of frame width.
TAB_HALF = 0.005
# Share of the swatch that must be the active blue.
TAB_SHARE = 0.5
# HSV bounds of the active tab's blue, which the area page's open Normal tab shares.
TAB_BLUE = ((95, 100, 60), (120, 255, 180))
# Multi-Sweep's round buttons, all at y 0.821. The count between them is a thin digit OCR misses or reads as 7, so presses are
# checked on the AP preview instead.
LIST_MIN = (0.415, 0.821)
LIST_PLUS = (0.587, 0.821)
LIST_MAX = (0.640, 0.821)
# The AP preview over the Multi-Sweep button, "150 -> 50" for the rounds set. The arrow often drops out, fusing it to "15050".
PREVIEW_BOX = (0.84, 0.74, 0.99, 0.785)
# Multi-Sweep's own Multi-Sweep button, which opens Sweep Content.
LIST_SWEEP = (0.87, 0.83)
# Multi-Sweep's X, top right.
LIST_CLOSE = (0.955, 0.14)
# Sweep Content's body, "Use 10 AP to sweep the stages below."
CONTENT_BODY_BOX = (0.25, 0.22, 0.75, 0.29)
CONTENT_BODY = re.compile(r"Use (\d+) AP to sweep")
# Sweep Content's rows, one per ticked stage, each with "Sweep Count N".
CONTENT_ROWS_BOX = (0.03, 0.33, 0.97, 0.78)
SWEEP_COUNT = re.compile(r"Sweep Count (\d+)")
CONTENT_CANCEL = (0.40, 0.809)
CONTENT_CONFIRM = (0.60, 0.807)


def stage_options() -> list[str]:
    """List every stage the player can pick: Normal 1-5 (and A on every third area), then Hard 1-3, area by area.

    Returns:
        The labels, such as "24-3", "24-A" and "Hard 24-3".
    """
    areas = range(1, LATEST_AREA + 1)
    normal = [f"{area}-{stage}" for area in areas for stage in [*"12345", *("A" if area % A_STAGE_EVERY == 0 else "")]]
    return normal + [f"Hard {area}-{stage}" for area in areas for stage in "123"]


# What the "Mission Stages" list offers.
STAGE_OPTIONS = stage_options()
# The Mission Stages row's help on top of its Edit List dialog, and its titles for the options panel, its caption and the chosen list.
STAGES_HELP = ("Click a stage to add it to the end. A stage starts at 1 run, and the same stage can be added more than once.\n"
               "Drag a stage, or use Move Up and Move Down, to change when it runs. Adjust Runs sets how many times the selected stage sweeps.\n"
               "0 runs sweeps as many times as your AP allows, so every stage after it in the list has none left.")
STAGES_HEADINGS = ("Stages", "Click a stage to add it to the end.", "Sweeps: top runs first")


class StageEntry(NamedTuple):
    """One picked stage and its runs."""

    # True for a Hard stage, which has 3 tries a day.
    hard: bool
    # The area number, such as 24.
    area: int
    # The stage within the area, "1"-"5", or "A" on Normal only.
    stage: str
    # The most sweeps to run. 0 sweeps as many as Max allows.
    runs: int


def parse_stage(text: str) -> StageEntry:
    """Read one stage entry, such as "24-3 x5", "Hard 24-3 x3" or "24-3".

    Args:
        text: A stage label from the "Mission Stages" list, with " x<runs>" after it when it has a count.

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
    """Click the Normal or Hard tab and wait until it is filled and the rows show it, Hard rows being the ones with "Remaining".

    Args:
        task: The running `BaseBATask`, on the Mission area page.
        hard: True for the Hard tab, from a stage entry.

    Raises:
        RuntimeError: The tab or the rows still showed the other tab after two clicks.
    """
    # The fill is the proof for Normal, since a Normal row is only told apart by a "Remaining" that OCR did not read.
    fill, ranges = (HARD_FILL, HARD_RED) if hard else (NORMAL_FILL, (TAB_BLUE,))
    filled = lambda: task.colour_share(*fill, int(TAB_HALF * task.frame.shape[1]), *ranges) >= TAB_SHARE
    shows_hard = lambda: any("Remaining" in text for text in task.read_texts(REMAINING_BOX))
    if not press_until(task, HARD_TAB if hard else NORMAL_TAB, lambda: filled() and shows_hard() == hard, MISSION_AREA):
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


def tally_sweeps(task: Any, count: int, what: str):
    """Add one sweep to the Sweeps count.

    Args:
        task: The running `BaseBATask`.
        count: How many times it was swept.
        what: The stage or list swept, such as "24-3".
    """
    swept = task.tally_joined("Sweeps", f"{count} on {what}")
    task.tally("Sweeps", swept, f"swept {swept}")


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
    task.step(f"Mission: opening {name}")
    try:
        go_area(task, entry.area)
        open_tab(task, entry.hard)
        open_stage(task, entry.area, entry.stage)
        count = sweep(task, "AP", entry.runs, any_amount=True, closes_to=MISSION_AREA)
    except RuntimeError as err:
        raise RuntimeError(f"{name}: {err}") from err
    if count:
        tally_sweeps(task, count, name)
        task.step(f"Mission: swept {name} {count} time(s)")
    else:
        task.log_info(f"Mission: {name}: nothing to sweep")
    return count


def tab_point(n: int) -> tuple[float, float]:
    """Give a Multi-Sweep list tab's centre.

    Args:
        n: The list, 1-7, from the "Mission Multi-Sweep List" setting.

    Returns:
        The tab's digit in frame fractions.
    """
    return TAB_X + TAB_STEP * (n - 1), TAB_Y


def tab_filled(task: Any, x: float, y: float) -> bool:
    """Say whether a tab is the open one, from the dark blue fill an open tab has beside its label.

    Args:
        task: The running `BaseBATask`.
        x: The tab label's centre as a fraction of frame width, such as from `tab_point`.
        y: The label's centre as a fraction of frame height.

    Returns:
        True when the swatch `TAB_SWATCH_LEFT` left of the label is `TAB_BLUE`.
    """
    return task.colour_share(x - TAB_SWATCH_LEFT, y, int(TAB_HALF * task.frame.shape[1]), TAB_BLUE) >= TAB_SHARE


def tab_active(task: Any, n: int) -> bool:
    """Say whether a Multi-Sweep list tab is the open one, from its blue fill.

    Args:
        task: The running `BaseBATask`, on Multi-Sweep.
        n: The list, 1-7.

    Returns:
        True when the swatch beside the tab's digit is `TAB_BLUE`.
    """
    return tab_filled(task, *tab_point(n))


def preview(task: Any, now: int | None, box: tuple[float, float, float, float] = PREVIEW_BOX) -> tuple[int, int] | None:
    """Read Multi-Sweep's AP preview, the AP now and after the rounds set.

    Args:
        task: The running `BaseBATask`, on Multi-Sweep.
        now: The AP now, read once off the top bar by `set_rounds`. It is cut off the front of the preview, so a preview whose arrow
            dropped out still splits.
        box: Where the preview reads, `PREVIEW_BOX` or another "now -> after" AP tag such as the Event's.

    Returns:
        The two amounts, or None when they did not read.
    """
    digits = re.sub(r"\D", "", " ".join(task.read_texts(box)))
    if now is None or not digits.startswith(str(now)) or len(digits) == len(str(now)):
        return None
    return now, int(digits[len(str(now)):])


def set_rounds(task: Any, runs: int) -> tuple[int, int] | None:
    """Set Multi-Sweep's rounds, checking each press on the AP preview: MAX for 0, else MIN then plus until `runs` or the cap.

    Args:
        task: The running `BaseBATask`, on Multi-Sweep with the list open.
        runs: The rounds, from the "Mission Multi-Sweep Runs" setting. 0 sets as many as MAX allows.

    Returns:
        The preview after the presses, or None when it did not read.
    """
    now = owned(task, AP_BOX)
    task.step(f"Mission: read {now} AP")
    read = lambda: preview(task, now)
    if not runs:
        return press_until_changed(task, LIST_MAX, read, MULTI_SWEEP)
    shown = press_until_changed(task, LIST_MIN, read, MULTI_SWEEP)
    for _ in range(runs - 1):
        # A plus that does not move the preview has hit the cap of AP or Hard tries.
        moved = press_until_changed(task, LIST_PLUS, read, MULTI_SWEEP)
        if moved in (None, shown):
            break
        shown = moved
    return shown


def content_rounds(task: Any, cost: int, runs: int) -> int | None:
    """Read Sweep Content and say how many rounds it would sweep, when that is safe to confirm.

    Args:
        task: The running `BaseBATask`, on Sweep Content.
        cost: The AP the preview said the rounds would take.
        runs: The rounds asked for, 0 meaning as many as MAX allows.

    Returns:
        The rounds, when the body spends `cost` AP and every row's "Sweep Count" is that same number, at most `runs`. Else None.
    """
    body = CONTENT_BODY.search(" ".join(task.read_texts(CONTENT_BODY_BOX)))
    rows = {int(found) for found in SWEEP_COUNT.findall(" ".join(task.read_texts(CONTENT_ROWS_BOX)))}
    if not body or int(body.group(1)) != cost or len(rows) != 1:
        return None
    rounds = rows.pop()
    return rounds if rounds and (not runs or rounds <= runs) else None


def sweep_list(task: Any, n: int, runs: int) -> int:
    """Sweep a Multi-Sweep list the player built in game, `runs` rounds or as many as MAX allows, then close Multi-Sweep.

    Args:
        task: The running `BaseBATask`, on the Mission area page.
        n: The list, 1-7, from the "Mission Multi-Sweep List" setting.
        runs: The rounds, from the "Mission Multi-Sweep Runs" setting. 0 sweeps as many as MAX allows.

    Returns:
        The rounds swept. 0 when the preview said there was nothing to sweep.

    Raises:
        RuntimeError: The tab did not open, or Sweep Content did not match the preview and the rounds asked. Multi-Sweep is closed first.
    """
    task.step(f"Mission: opening Multi-Sweep list {n}")
    task.click_through(MULTI_SWEEP_BUTTON, MISSION_AREA, {MULTI_SWEEP})
    try:
        if not press_until(task, tab_point(n), lambda: tab_active(task, n), MULTI_SWEEP):
            raise RuntimeError(f"Multi-Sweep list {n} did not open")
        shown = set_rounds(task, runs)
        # An unchanged preview means no AP for a round, every Hard try spent, or nothing ticked.
        if not shown or shown[0] == shown[1]:
            task.log_info(f"Mission: Multi-Sweep list {n}: nothing to sweep")
            return 0
        task.click_through(LIST_SWEEP, MULTI_SWEEP, {SWEEP_CONTENT})
        rounds = content_rounds(task, shown[0] - shown[1], runs)
        if not rounds:
            texts = task.read_texts(CONTENT_BODY_BOX) + task.read_texts(CONTENT_ROWS_BOX)
            task.click_through(CONTENT_CANCEL, SWEEP_CONTENT, {MULTI_SWEEP})
            raise RuntimeError(f"Sweep Content read {texts}, not {shown[0] - shown[1]} AP for up to {runs or 'Max'} rounds")
        task.click_through(CONTENT_CONFIRM, SWEEP_CONTENT, {SWEEP_DONE})
        skip_to_summary(task)
        task.click_through(SUMMARY_CONFIRM, SWEEP_DONE, {MULTI_SWEEP})
    finally:
        task.click_through(LIST_CLOSE, MULTI_SWEEP, {MISSION_AREA})
    tally_sweeps(task, rounds, f"list {n}")
    task.step(f"Mission: swept Multi-Sweep list {n} {rounds} time(s)")
    return rounds


def picked_stages(labels: list[str], runs: list[int]) -> list[StageEntry]:
    """Pair each picked stage with its runs.

    Args:
        labels: The "Mission Stages" list, from `STAGE_OPTIONS`.
        runs: The hidden runs for each position. A position it does not reach reads as `DEFAULT_RUNS`.

    Returns:
        The entries, in list order.

    Raises:
        ValueError: A label is not a stage, which only a hand-edited config can cause.
    """
    return [parse_stage(label)._replace(runs=count) for label, count in zip(labels, [*runs, *[DEFAULT_RUNS] * len(labels)])]


class MissionPart(CampaignPart):
    """Sweep the player's Multi-Sweep list, then each Mission stage they named, with AP."""

    name = "Mission"
    counts = ("Sweeps",)
    description = "Sweeps your Multi-Sweep list and the Mission stages you name with AP."
    info = "Only a 3-starred stage can be swept. Each Hard stage has 3 tries a day."
    settings = (
        Setting("Mission Multi-Sweep List", OFF, "Which Multi-Sweep list to sweep.", "Set the list up in game. The bot never changes it.",
                {"type": "drop_down", "options": [OFF, "1", "2", "3", "4", "5", "6", "7"]}),
        Setting("Mission Multi-Sweep Runs", 0, "How many rounds to sweep the list. 0 will sweep as many as your AP allows.",
                "Each round sweeps every ticked stage once.", {"min": 0, "max": 99}, needs="Mission Multi-Sweep List"),
        Setting("Mission Stages", [], "Stages to sweep after the list, each with its own runs.",
                "A stage starts at 1 run. 0 runs sweeps as many times as your AP or the Hard tries allow, so any stage after it has none left.",
                {"options_available": STAGE_OPTIONS, "allow_duplication": True, "list_help": STAGES_HELP, "list_headings": STAGES_HEADINGS,
                 "list_runs": STAGE_RUNS}),
    )
    hidden_settings = {STAGE_RUNS: []}

    def spends_ap(self, config: dict) -> bool:
        """Say whether anything is set to run.

        Args:
            config: The settings, from `task.part_config()`.

        Returns:
            True when the part has AP to spend.
        """
        return config["Mission Multi-Sweep List"] != OFF or bool(config["Mission Stages"])

    def run(self, task) -> Result:
        """Open the latest Mission area, sweep the list, then each named stage in order. The part ends on the area page.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when anything was swept. SKIPPED when nothing was set, or nothing set had anything to sweep.

        Raises:
            RuntimeError: An entry is not a stage, checked before anything is clicked, or a list or stage failed. Later entries do not run.
        """
        config = task.part_config()
        try:
            entries = picked_stages(config["Mission Stages"], config.get(STAGE_RUNS) or [])
        except ValueError as err:
            raise RuntimeError(str(err)) from err
        first_all = next((position for position, entry in enumerate(entries) if entry.runs == 0), len(entries) - 1)
        starved = len(entries) - 1 - first_all
        if starved:
            task.log_info(f"Mission: a stage with 0 runs sweeps all the AP, so the {starved} stage(s) after it may have none left")
        multi_sweep = config["Mission Multi-Sweep List"]
        if multi_sweep == OFF and not entries:
            task.log_info("Mission: nothing set")
            return Result.SKIPPED
        task.go(CAMPAIGN)
        task.click_through(MISSION_TILE, CAMPAIGN, {MISSION_AREA})
        swept = sweep_list(task, int(multi_sweep), config["Mission Multi-Sweep Runs"]) if multi_sweep != OFF else 0
        for entry in entries:
            swept += sweep_stage(task, entry)
        return Result.DONE if swept else Result.SKIPPED
