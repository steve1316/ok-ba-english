"""The Event part: play the running events' Story, then spend AP on the player's pick of a Quest stage, sweeping it once it has 3 stars.

Campaign's top-left banner cycles through the running events, and only some have a Quest tab, so the bot opens each in turn and tells
them apart by their schedule line. A stage not yet cleared is fought once with `fight`, and so is each one before it that blocks the way.
"""

import re
import time
from typing import Any
from typing import Callable
from typing import NamedTuple

from src.tasks.BaseBATask import capitalized
from src.tasks.battle import fight
from src.tasks.battle import skip_story
from src.tasks.mission import preview
from src.tasks.mission import tab_filled
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import EPISODE_INFO
from src.tasks.pages import EVENT
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import REWARD
from src.tasks.pages import STORY
from src.tasks.parts import OFF
from src.tasks.parts import CampaignPart
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.sweep import AP_BOX
from src.tasks.sweep import ROW_STAR_HALF
from src.tasks.sweep import ROW_STAR_SHARE
from src.tasks.sweep import SHORT
from src.tasks.sweep import close_info
from src.tasks.sweep import owned
from src.tasks.sweep import press_until
from src.tasks.sweep import press_until_changed
from src.tasks.sweep import star_lit
from src.tasks.sweep import stars_earned
from src.tasks.sweep import sweep

# Campaign's event banner, top left, which opens the Event page.
BANNER = (0.08, 0.235)
# Half the banner square compared to see the banner change, as a share of frame width.
BANNER_HALF = 0.03
# Mean difference per HSV channel, 0-255, that counts as a new banner. A different event's art moves it far more than this.
BANNER_DIFF = 25
# Seconds to wait for the banner to turn to an event not opened yet. It turns every 3 s, so this covers a full round of `MOST_EVENTS`.
BANNER_WAIT = 18
# Seconds without a turn that mean only one event is on the banner. The first turn after Campaign opens takes up to 4 s.
BANNER_STILL = 5
# Events tried before giving up, so a schedule that never reads cannot cycle forever.
MOST_EVENTS = 5
# Above the banner, "3 day(s) remaining", shown only while an event runs.
REMAINING_BOX = (0.02, 0.13, 0.15, 0.17)
# The Event page's "Schedule: 11/23/2026 19:00 - 12/07/2026 18:59" line, which tells events apart.
SCHEDULE_BOX = (0.08, 0.79, 0.47, 0.83)
# The Event page's Quest tab, on an event with a Challenge tab after it and on one with wider Story and Quest tabs alone.
QUEST_TAB = (0.74, 0.152)
QUEST_TAB_WIDE = (0.84, 0.152)
# The box the tab's label reads in, wherever it sits. An event without Quest stages has no such tab.
QUEST_LABEL_BOX = (0.68, 0.13, 0.945, 0.18)
# "Event Period concluded." where an ended event's stages were. Its banner still counts down the days left to spend its rewards.
CONCLUDED_BOX = (0.60, 0.53, 0.88, 0.61)
# Every event has this many Quest stages.
QUESTS = 12
# The Quest tab's column of stage numbers, "08" to "12" as it opens scrolled to the bottom.
QUEST_NUMBER_BOX = (0.53, 0.18, 0.61, 0.93)
# The AP one run takes: `CHEAP_COST` up to Quest `CHEAP_QUESTS`, `DEAR_COST` above it.
CHEAP_QUESTS = 4
CHEAP_COST = 10
DEAR_COST = 20
QUEST_NUMBER = re.compile(r"\d{1,2}")
# A row's Enter button: its x, and how far below the row's number it sits.
QUEST_ENTER_X = 0.882
QUEST_ENTER_BELOW = 0.016
# A Quest row's first star, yellow once the stage is cleared: its x, and how far below the row's number it sits.
QUEST_STAR_X = 0.557
QUEST_STAR_BELOW = 0.039
# The "Story" and "Quests cleared" rows once every entry or stage is cleared.
ALL_CLEARED = "All cleared"
# The Enter buttons' column, and how near a row's button spot its "Enter" must read. A locked row shows a padlock, so none reads.
QUEST_ENTER_BOX = (0.84, 0.18, 0.93, 0.93)
QUEST_ENTER_NEAR = 0.04
# The stage number of Mission Info's "01 | Street in Front of ..." title, read on its own. Read with the name, "11" comes out as "1" or garbage.
INFO_NUMBER_BOX = (0.105, 0.27, 0.15, 0.33)
INFO_NUMBER = re.compile(r"^(\d{1,2})\s*(?:\||$)")
# Mission Info's arrows, to the stage before and after. Quest 12 has no right arrow.
INFO_LEFT = (0.068, 0.50)
INFO_RIGHT = (0.93, 0.50)
# The "182 -> 172" tag above Start Mission: the AP now and after one fight.
TAG_BOX = (0.77, 0.66, 0.88, 0.71)
# Episode Info's "193 -> 183" tag above Enter Episode, right of its AP bolt, which OCR reads as a 4.
EPISODE_TAG_BOX = (0.518, 0.63, 0.62, 0.68)
# The Event page's Story tab, on an event with Story / Quest / Challenge tabs. An event with only a Story has no tabs.
STORY_TAB = (0.60, 0.152)
# The Story list: row numbers, names, "Story" tags and Enter buttons. Below the panel's own "Story" title and right of the bottom bar's.
STORY_LIST_BOX = (0.53, 0.18, 0.93, 0.97)
# The tag a row keeps until it is played, read as "Story", "Storv" or "- Story", left of x 0.70. Row numbers sit left of x 0.62, Enter right of x 0.84.
STORY_TAG = re.compile(r"\W*[Ss]tor\w?")
TAG_RIGHT = 0.70
NUMBER_RIGHT = 0.62
ENTER_LEFT = 0.84
# How far above its tag a row's number and Enter read, as a share of frame height. Measured 0.04 and 0.023 on every row.
NUMBER_ABOVE = (0.01, 0.07)
ENTER_ABOVE = (-0.01, 0.06)
# Seconds a locked next row gets to open. The row a Story or Quest battle unlocks keeps its padlock for 2-3 s after the list comes back.
UNLOCK_WAIT = 5
# Episode Info's Enter Episode and close X.
ENTER_EPISODE = (0.50, 0.72)
EPISODE_CLOSE = (0.715, 0.225)
# Enter Episode, or a new event's banner, to the story player, past a loading card and the episode's title card.
EPISODE_TIMEOUT = 30
# Rows played on one event before giving up, so a list that never runs out cannot loop forever.
MOST_ROWS = 40


class StoryRow(NamedTuple):
    """The next row to play on an Event Story list."""

    # The row's number as OCR reads it, such as "03", or "" when it did not read. Names are cut short and split unevenly, so they are not used.
    number: str
    # The centre of the row's Enter button in frame fractions, or None when the row is locked and shows a padlock there.
    enter: tuple[float, float] | None


def schedule(task: Any) -> str | None:
    """Read the Event page's schedule line.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Returns:
        The line, or None when it does not read.
    """
    return next((text for text in task.read_texts(SCHEDULE_BOX) if "Schedule" in text), None)


def quest_tab(task: Any) -> tuple[float, float] | None:
    """Find the open event's Quest tab.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Returns:
        `QUEST_TAB` or `QUEST_TAB_WIDE`, whichever is nearest where "Quest" reads. None when the event has no Quest tab.
    """
    label = next((task.box_centre(box)[0] for box in task.read_boxes(QUEST_LABEL_BOX) if "Quest" in box.name), None)
    return None if label is None else min(QUEST_TAB, QUEST_TAB_WIDE, key=lambda tab: abs(tab[0] - label))


def banner_patch(task: Any) -> Any:
    """Take the HSV patch of Campaign's banner, which tells apart the events it cycles through.

    Args:
        task: The running `BaseBATask`, on Campaign.

    Returns:
        The patch from `hsv_patch`, as ints so two patches subtract without wrapping.
    """
    return task.hsv_patch(*BANNER, int(BANNER_HALF * task.frame.shape[1])).astype(int)


def new_banner(task: Any, opened: list[Any]) -> bool:
    """Wait on Campaign for its banner to turn to an event not opened yet, and add that banner to `opened`.

    A banner already showing may turn before the tap lands, which opens a different event. So only one that has just turned counts.

    Args:
        task: The running `BaseBATask`, on Campaign.
        opened: The patch of each banner opened so far, from `banner_patch`. The new one is added.

    Returns:
        True when the banner shows a new event and should be tapped at once. False once it went full circle, or none came up within `BANNER_WAIT`.
    """

    def differs(one: Any, other: Any) -> bool:
        """Say whether two patches show different banners.

        Args:
            one: A patch from `banner_patch`.
            other: The patch to compare it with.

        Returns:
            True when they differ by `BANNER_DIFF`.
        """
        return abs(one - other).mean() >= BANNER_DIFF

    start = time.time()
    last = banner_patch(task)
    # Whether the banner ever turned, and whether it has just turned and not been looked at since.
    turned = fresh = False
    # The first opened banner it turned to. Seeing it again means the banner went full circle.
    first = None
    while time.time() - start < BANNER_WAIT:
        task.next_frame()
        patch = banner_patch(task)
        if differs(patch, last):
            # Two alike frames are needed after this, since a frame taken mid-turn matches no banner.
            turned = fresh = True
        elif fresh or (not turned and time.time() - start >= BANNER_STILL):
            if all(differs(patch, before) for before in opened):
                opened.append(patch)
                return True
            if not turned or (first is not None and not differs(patch, first)):
                return False
            first = patch if first is None else first
            fresh = False
        last = patch
    return False


def visit_events(task: Any, visit: Callable[[Any], bool]) -> bool | None:
    """Open each running event the banner cycles through and hand its page to `visit`, until one is kept or the events run out.

    An event whose period has concluded is never handed over.

    Args:
        task: The running `BaseBATask`, on Campaign.
        visit: Called on each event's page. True keeps the bot there, False goes back to Campaign for the next event.

    Returns:
        True on the page `visit` kept. False on Campaign when every event was passed back, None there when no event runs.
    """
    if not any("remaining" in text for text in task.read_texts(REMAINING_BOX)):
        task.log_info("Event: no event")
        return None
    seen = set()
    opened = []
    for _ in range(MOST_EVENTS):
        task.step("Looking for another event" if opened else "Looking for an event")
        if not new_banner(task, opened):
            break
        # The first visit to an event plays its intro story before the Event page.
        if task.click_through(BANNER, CAMPAIGN, {EVENT, STORY}, EPISODE_TIMEOUT) == STORY:
            skip_story(task, {EVENT})
        line = schedule(task)
        # An unread schedule never matches, so a misread costs a try but cannot end the search early.
        repeat = line is not None and line in seen
        concluded = any("concluded" in text for text in task.read_texts(CONCLUDED_BOX))
        if not repeat and not concluded and visit(task):
            return True
        seen.add(line)
        task.go(CAMPAIGN)
        if repeat:
            break
    return False


def open_quest_tab(task: Any) -> bool:
    """Open the Quest tab on the event shown, when it has one.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Returns:
        True with the Quest tab open. False when the event has no Quest tab.

    Raises:
        RuntimeError: The Quest tab did not open.
    """
    tab = quest_tab(task)
    if tab is None:
        return False
    if not tab_filled(task, *tab) and not press_until(task, tab, lambda: tab_filled(task, *tab), EVENT):
        raise RuntimeError("the Quest tab did not open")
    return True


def open_quest_event(task: Any) -> bool:
    """Open the running event that has a Quest tab, on that tab, trying each event the banner cycles through.

    Args:
        task: The running `BaseBATask`, on Campaign.

    Returns:
        True on the Event page with the Quest tab open. False on Campaign when no event runs or none has a Quest tab.

    Raises:
        RuntimeError: The Quest tab did not open.
    """
    kept = visit_events(task, open_quest_tab)
    if kept is False:
        task.log_info("Event: no event with a Quest tab")
    return bool(kept)


def quest_shown(task: Any) -> int | None:
    """Read which Quest stage Mission Info is open on.

    Args:
        task: The running `BaseBATask`, on Mission Info.

    Returns:
        The stage number, 1 to `QUESTS`, or None when it did not read.
    """
    found = (INFO_NUMBER.match(text) for text in task.read_texts(INFO_NUMBER_BOX))
    return next((int(match.group(1)) for match in found if match and 1 <= int(match.group(1)) <= QUESTS), None)


def open_quest_rows(task: Any) -> dict[int, float]:
    """Read the Quest rows that can be entered.

    Args:
        task: The running `BaseBATask`, on the Event page's Quest tab.

    Returns:
        Each open stage's number and its height on the frame. Locked rows are left out.
    """
    enters = [task.box_centre(box)[1] for box in task.read_boxes(QUEST_ENTER_BOX) if box.name == "Enter"]
    numbers = {int(box.name): task.box_centre(box)[1] for box in task.read_boxes(QUEST_NUMBER_BOX) if QUEST_NUMBER.fullmatch(box.name)}
    return {n: y for n, y in numbers.items() if any(abs(y + QUEST_ENTER_BELOW - enter) < QUEST_ENTER_NEAR for enter in enters)}


def tally_cleared(task: Any, stage: int):
    """Show how far the Quest stages are cleared, from a stage seen to be cleared. A lower stage than one already shown changes nothing.

    Args:
        task: The running `BaseBATask`.
        stage: A cleared stage's number, which means every stage before it is cleared too. 0 when none was seen.
    """
    shown = task.tally_value("Quests cleared")
    best = QUESTS if shown == ALL_CLEARED else int(shown.rsplit(" ", 1)[-1] or 0)
    if stage <= best:
        return
    if stage == QUESTS:
        task.tally("Quests cleared", ALL_CLEARED, "all quests cleared")
    else:
        task.tally("Quests cleared", f"Up to {stage:02d}", f"quests cleared up to {stage:02d}")


def open_toward(task: Any, pick: int) -> int:
    """Open Mission Info on the Quest stage `pick`, or as near as the arrows go, from the open row nearest below it.

    Args:
        task: The running `BaseBATask`, on the Event page's Quest tab.
        pick: The stage wanted, from the "Event Quest Stage" setting.

    Returns:
        The stage Mission Info is open on. Less than `pick` when that stage is uncleared or the right arrow would not pass it.

    Raises:
        RuntimeError: No open row read, Mission Info did not open, or its title did not read.
    """
    # After a first clear the list scrolls to the next stage, which can then be the only row to open and keeps its padlock for a moment.
    # Clearing the last stage moves the game to the Challenge tab, whose rows must not be read as Quest rows.
    began = time.time()
    while True:
        open_quest_tab(task)
        rows = open_quest_rows(task)
        if rows or time.time() - began >= UNLOCK_WAIT:
            break
        task.next_frame()
    if not rows:
        raise RuntimeError("no open Quest row")
    # An open row means every stage before it is cleared, and its own lit star that it is too.
    tally_cleared(task, max(n if star_lit(task, QUEST_STAR_X, y + QUEST_STAR_BELOW, ROW_STAR_HALF, ROW_STAR_SHARE) else n - 1 for n, y in rows.items()))
    start = max((n for n in rows if n <= pick), default=min(rows))
    try:
        task.click_through((QUEST_ENTER_X, rows[start] + QUEST_ENTER_BELOW), EVENT, {MISSION_INFO})
    except TimeoutError as err:
        raise RuntimeError("no open Quest row") from err
    shown = quest_shown(task)
    for _ in range(QUESTS):
        if shown is None:
            raise RuntimeError("could not read the Quest number")
        # An uncleared stage keeps the next one locked, and then there are no arrows: a right click there closes Mission Info.
        if shown == pick or (pick > shown and not stars_earned(task, SHORT)):
            break
        stepped = press_until_changed(task, INFO_RIGHT if pick > shown else INFO_LEFT, lambda: quest_shown(task), MISSION_INFO)
        if stepped in (None, shown):
            break
        shown = stepped
    return shown


def ap_tag(task: Any, now: int | None, box: tuple[float, float, float, float] = TAG_BOX) -> tuple[int, int] | None:
    """Read the AP tag above Start Mission, or above Enter Episode.

    Args:
        task: The running `BaseBATask`, on Mission Info or Episode Info.
        now: The AP the top bar shows, from `owned`. It splits a tag whose arrow OCR dropped.
        box: Where the tag reads, `TAG_BOX` or `EPISODE_TAG_BOX`.

    Returns:
        The AP now and after one fight, or None when the tag did not read.
    """
    numbers = re.findall(r"-?\d+", " ".join(task.read_texts(box)))
    if len(numbers) == 2:
        return int(numbers[0]), int(numbers[1])
    # OCR often drops the arrow, "182167", which Multi-Sweep's preview splits the same way.
    return preview(task, now, box)


def affordable(task: Any, box: tuple[float, float, float, float] = TAG_BOX) -> bool:
    """Say whether the AP shown covers one run of the open stage or episode, so starting it cannot open an AP refill prompt.

    Args:
        task: The running `BaseBATask`, on Mission Info or Episode Info.
        box: Where the AP tag reads, `TAG_BOX` or `EPISODE_TAG_BOX`.

    Returns:
        True when the tag reads, the AP after is not below 0, and the cost is no more than the AP the top bar shows.
    """
    now = owned(task, AP_BOX)
    tag = ap_tag(task, now, box)
    task.step(f"Read {now} AP, and this run costs {tag[0] - tag[1] if tag else None}")
    return tag is not None and now is not None and tag[1] >= 0 and 0 < tag[0] - tag[1] <= now


def story_tab(task: Any):
    """Open the Story tab on an event with tabs. An event without a Quest tab shows only its Story list, so nothing is pressed there.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Raises:
        RuntimeError: The Story tab did not open.
    """
    filled = lambda: tab_filled(task, *STORY_TAB)
    if quest_tab(task) and not filled() and not press_until(task, STORY_TAB, filled, EVENT):
        raise RuntimeError("the Story tab did not open")


def next_row(task: Any) -> StoryRow | None:
    """Find the next row to play on the Story list: the topmost row still showing its "Story" tag, since a played row loses it.

    Args:
        task: The running `BaseBATask`, on the Event page's Story list.

    Returns:
        That row, with no Enter when it is locked, or None when no row on screen has a tag.
    """
    boxes = [(box.name, *task.box_centre(box)) for box in task.read_boxes(STORY_LIST_BOX)]
    tags = sorted(y for text, x, y in boxes if x < TAG_RIGHT and STORY_TAG.fullmatch(text.strip()))
    if not tags:
        return None
    top = tags[0]
    near = lambda y, above: above[0] <= top - y <= above[1]
    numbers = [text for text, x, y in boxes if x < NUMBER_RIGHT and QUEST_NUMBER.fullmatch(text) and near(y, NUMBER_ABOVE)]
    enters = [(x, y) for text, x, y in boxes if x > ENTER_LEFT and text == "Enter" and near(y, ENTER_ABOVE)]
    return StoryRow(numbers[0] if numbers else "", enters[0] if enters else None)


def open_row(task: Any) -> StoryRow | None:
    """Read the next row with `next_row`, giving a locked one `UNLOCK_WAIT` to open before it counts as locked.

    Args:
        task: The running `BaseBATask`, on the Event page's Story list.

    Returns:
        The row as last read, or None when every row is played.
    """
    row, start = next_row(task), time.time()
    while row and row.enter is None and time.time() - start < UNLOCK_WAIT:
        task.next_frame()
        row = next_row(task)
    return row


def play_row(task: Any, enter: tuple[float, float]) -> bool:
    """Play one Story row: skip an episode's story, or fight a battle with `fight`.

    Args:
        task: The running `BaseBATask`, on the Event page's Story list.
        enter: The row's Enter button, from `next_row`.

    Returns:
        True once played and back on the Event page. False, back there, when the AP does not cover it.
    """
    if task.click_through(enter, EVENT, {EPISODE_INFO, MISSION_INFO}) == MISSION_INFO:
        if not affordable(task):
            close_info(task, SHORT, EVENT)
            return False
        fight(task, EVENT, preset_ok=True)
        return True
    if not affordable(task, EPISODE_TAG_BOX):
        task.click_through(EPISODE_CLOSE, EPISODE_INFO, {EVENT})
        return False
    task.click_through(ENTER_EPISODE, EPISODE_INFO, {STORY}, EPISODE_TIMEOUT)
    # The rewards are waited for by name, since the list under them reads as the Event page while they animate in.
    skip_story(task, {REWARD})
    # The wait taps the rewards away until they are gone, since a tap while they animate in is ignored.
    task.wait_any({EVENT})
    return True


def tally_story(task: Any, cleared: int, why: str = ""):
    """Show how far the Story is cleared, and why it stopped there.

    Args:
        task: The running `BaseBATask`.
        cleared: The last cleared entry's number, 0 when none is.
        why: What stopped it, such as "06 is locked". "" while entries are still being played.
    """
    said = f"up to {cleared:02d}" if cleared else "none cleared"
    if why:
        said = f"{said}, {why}"
    task.tally("Story", capitalized(said), f"Story {said}")


def clear_event_story(task: Any) -> int:
    """Play the open event's Story rows in order until all are played, the next is locked, or the AP runs short.

    Args:
        task: The running `BaseBATask`, on the Event page.

    Returns:
        How many rows were played.

    Raises:
        RuntimeError: A row was still next after it was played.
    """
    story_tab(task)
    played, last = 0, None
    for _ in range(MOST_ROWS):
        row = open_row(task)
        if row is None:
            task.tally("Story", ALL_CLEARED, "Story all cleared")
            task.log_info("Event: Story all cleared")
            break
        if row.enter is None:
            if row.number:
                tally_story(task, int(row.number) - 1, f"{row.number} is locked")
            task.log_info("Event: next Story entry is locked")
            break
        # Without its number a replayed row cannot be told apart, and playing it again could spend AP on it.
        if not row.number:
            task.tally("Story", "Next entry did not read", "next Story entry did not read")
            task.log_info("Event: could not read the next Story row")
            break
        if row.number == last:
            raise RuntimeError(f"Story {row.number} did not clear")
        task.step(f"Event: playing Story {row.number}")
        if not play_row(task, row.enter):
            tally_story(task, int(row.number) - 1, "not enough AP")
            task.log_info("Event: not enough AP for the Story")
            break
        played, last = played + 1, row.number
        tally_story(task, int(row.number))
    return played


def give_up(task: Any, message: str):
    """Close Mission Info back to the Event page, then fail the part.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        message: The error to raise, naming the Quest stage.

    Raises:
        RuntimeError: Always, with `message`.
    """
    close_info(task, SHORT, EVENT)
    raise RuntimeError(message)


class EventPart(CampaignPart):
    """Play the running event's Story, then run the player's pick of a Quest stage with AP, fighting it and any uncleared stage before it first."""

    name = "Event"
    counts = ("Story", "Quests cleared", "Sweeps")
    ap_settings = ("Event Story", "Event Quest Stage")
    description = "Plays the running event's Story and runs the Quest stage you pick with AP."
    info = "A stage with 3 stars is swept. With Event Quest Clearing on, one not cleared yet is fought with Quick Formation's Auto team, and so is each one before it."
    settings = (
        Setting("Event Story", True, "Plays the Story you haven't cleared yet to unlock it all. Cleared entries are never replayed.",
                "Skips each episode and fights each battle. Runs before the Quest runs, since the Story unlocks Quest stages. Each entry costs AP like a stage."),
        Setting("Event Quest Stage", OFF, "Which Quest stage to run on the event.", "Only an event with a Quest tab is used.",
                {"type": "drop_down", "options": [OFF, *map(str, range(1, QUESTS + 1))]}),
        Setting("Event Quest Clearing", True, "Fights every Quest stage not cleared yet, up to the one you pick.",
                "Off only sweeps, so Event fails when the picked stage is locked or not cleared yet.", needs="Event Quest Stage"),
        Setting("Event Quest Runs", 0, "How many times to run it. 0 will run as many as your AP allows.",
                "Stages fought to reach it do not count. If it is not cleared yet and gets fought, its first clear is one of the runs.", {"min": 0, "max": 99}, needs="Event Quest Stage"),
    )

    def run(self, task) -> Result:
        """Play the running event's Story when set, then the Quest pick when set. The part ends on Campaign or the Event page.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when anything was played, fought or swept. SKIPPED when nothing was set or nothing could run.

        Raises:
            RuntimeError: A Story row did not clear, or the Quest pick is locked, out of reach or has 1-2 stars, or a fight or sweep failed.
        """
        config = task.part_config()
        if not config["Event Story"] and config["Event Quest Stage"] == OFF:
            task.log_info("Event: nothing set")
            return Result.SKIPPED
        task.go(CAMPAIGN)
        stage, runs, clearing = config["Event Quest Stage"], config["Event Quest Runs"], config["Event Quest Clearing"]
        played, quest = 0, None
        if config["Event Story"]:

            def clear(event_task) -> bool:
                """Play one event's Story and run the Quest pick while still on that event.

                Args:
                    event_task: The running task, on that event's page, from `visit_events`.

                Returns:
                    True to stop there. False only when a Quest pick is set and this event has no Quest tab, so the next one is tried.
                """
                nonlocal played, quest
                played += clear_event_story(event_task)
                if stage != OFF and quest is None and open_quest_tab(event_task):
                    quest = self.run_quest(event_task, int(stage), runs, clearing)
                return stage == OFF or quest is not None

            if visit_events(task, clear) is False and stage != OFF and quest is None:
                task.log_info("Event: no event with a Quest tab")
        elif open_quest_event(task):
            quest = self.run_quest(task, int(stage), runs, clearing)
        return Result.DONE if played or quest == Result.DONE else Result.SKIPPED

    def run_quest(self, task, pick: int, runs: int, clearing: bool) -> Result:
        """Fight each uncleared stage up to the pick when clearing is on, then sweep the pick. It starts and ends on the Event page.

        Args:
            task: The running `DailyRunTask`, on the event's Quest tab.
            pick: The stage, from the "Event Quest Stage" setting.
            runs: The runs wanted, from the "Event Quest Runs" setting. 0 runs as many as the AP allows.
            clearing: The "Event Quest Clearing" setting. Off never fights, only sweeps.

        Returns:
            DONE when anything was fought or swept. SKIPPED when the AP covered nothing.

        Raises:
            RuntimeError: The pick is locked, out of reach, has 1-2 stars or needs a clear with clearing off, with Mission Info closed first,
                or a fight or sweep failed.
        """
        fought = False
        # One pass per stage fought, plus the pick's sweep.
        for _ in range(QUESTS + 1):
            task.step(f"Event: opening Quest {pick}")
            shown = open_toward(task, pick)
            stars = stars_earned(task, SHORT)
            if stars:
                tally_cleared(task, shown)
            # The walk only ends above the pick when an arrow was dropped or misread, and running that stage would spend AP on the wrong one.
            if shown > pick:
                give_up(task, f"could not reach Quest {pick}")
            if shown < pick and stars:
                give_up(task, f"Quest {pick} is locked. Play more of the Event Story.")
            if not stars:
                if not clearing:
                    give_up(task, f"Quest {pick} is not cleared yet" if shown == pick else f"Quest {pick} is locked. Quest {shown} is not cleared yet.")
                if not affordable(task):
                    close_info(task, SHORT, EVENT)
                    task.log_info(f"Event: not enough AP for Quest {shown}")
                    return Result.DONE if fought else Result.SKIPPED
                task.step(f"Event: fighting Quest {shown}")
                fight(task, EVENT)
                fought = True
                tally_cleared(task, shown)
                if shown == pick:
                    if runs == 1:
                        return Result.DONE
                    runs = max(runs - 1, 0)
                continue
            if stars < 3:
                give_up(task, f"Quest {pick} needs 3 stars to sweep")
            swept = sweep(task, "AP", runs, any_amount=True, closes_to=EVENT, cost=CHEAP_COST if pick <= CHEAP_QUESTS else DEAR_COST)
            if swept:
                task.tally("Sweeps", f"{swept} on Quest {pick}", f"{swept} sweep(s)")
                task.step(f"Event: swept Quest {pick} {swept} time(s)")
            return Result.DONE if swept or fought else Result.SKIPPED
        raise RuntimeError(f"Quest {pick} was not reached")
