"""Fight a stage from its Mission Info: Quick Formation's Auto team, the fastest speed, AUTO on, then the screens back to the stage list.

The user's rules for every battle the bot plays. Speed and AUTO are read by colour, never counted, since the game remembers the last battle's
setting. The after-battle screens are pressed by what each one shows, so a battle without the event bonus panel still gets home, and a story
played before or after the fight is skipped.
"""

import time
from typing import Any

from src.tasks.pages import BATTLE
from src.tasks.pages import BATTLE_DONE
from src.tasks.pages import EVENT_BONUS
from src.tasks.pages import FORMATION
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import MISSION_RESULT
from src.tasks.pages import QUICK_FORMATION
from src.tasks.pages import REWARD
from src.tasks.pages import REWARD_SKIP
from src.tasks.pages import STORY
from src.tasks.pages import STORY_SKIP
from src.tasks.pages import VIDEO_SKIP
from src.tasks.sweep import STAR_YELLOW
from src.tasks.sweep import press_until
from src.tasks.sweep import press_until_changed

# Mission Info's Start Mission, which opens Formation.
START_MISSION = (0.73, 0.75)
# Formation's Quick Formation button, and that dialog's Auto and Confirm.
QUICK = (0.938, 0.25)
QUICK_AUTO = (0.485, 0.824)
QUICK_CONFIRM = (0.913, 0.824)
# The toast Auto shows: "The unit was automatically formed."
TOAST_BOX = (0.30, 0.46, 0.70, 0.54)
# The dark ink of Quick Formation's icon, and the share of the button it must fill. A lit button reads 0.25-0.49, one greyed out on a preset team 0.
QUICK_INK = ((0, 0, 0), (180, 255, 150))
QUICK_LIT = 0.10
# Seconds to give the button to show lit, since Formation's title reads while its buttons are still fading in.
QUICK_FADE = 2
# Formation's Mobilize, which starts the battle.
MOBILIZE = (0.92, 0.915)
# The battle's speed and AUTO buttons, bottom right.
SPEED = (0.955, 0.865)
AUTO = (0.955, 0.94)
# Half the square read around each button, as a share of the frame width.
BUTTON_HALF = 0.012
# The share of that square a colour must fill. Frames 16-21 read 0.77-1.0 for the colour shown and 0.0-0.01 for the others.
BUTTON_SHARE = 0.5
# x1 is white (median saturation 1-4, value 210), x2 blue (hue 93), x3 yellow. AUTO is the same white when off and yellow when on.
WHITE = ((0, 0, 180), (180, 40, 255))
BLUE = ((85, 80, 150), (110, 255, 255))
# The speed button's white at x1, value 210-224. The flash after a tap is 255.
SPEED_WHITE = ((0, 0, 180), (180, 40, 240))
# Each speed level by its button colour, fastest first.
SPEED_COLOURS = [(3, STAR_YELLOW), (2, BLUE), (1, SPEED_WHITE)]
# Seconds a speed must hold before it counts. A tap flashes the button white or pale blue for about a second, whatever the new speed is.
SPEED_HOLD = 0.6
# Seconds to wait for the speed to hold, such as through an EX cutscene.
SPEED_TIMEOUT = 5
# The fastest speed.
TOP_SPEED = 3
# Speed presses before giving up. One more than a full cycle, so a dropped read cannot stop it short.
SPEED_PRESSES = 4
# Mobilize to the battle, loading screens not counted.
MOBILIZE_TIMEOUT = 30
# The battle itself, in seconds. A stage's own timer is 3:00, so a battle past this is lost or stuck.
BATTLE_TIMEOUT = 300
# The after-battle screens in the order they show, and the button that moves each on: Battle Complete's Confirm, the event bonus panel's
# Confirm, the rewards animation's Skip, MISSION RESULT's Confirm, then REWARD ACQUIRED's Confirm. The last two share a spot and are pressed
# here, since the REWARD popup's own click lands beside Go to Lobby. The later screens are drawn over a dimmed "Battle Complete", so each wait looks only for the screens after it.
DONE_CONFIRM = (0.913, 0.925)
BONUS_CONFIRM = (0.50, 0.93)
SKIP = (0.93, 0.068)
REWARD_CONFIRM = (0.60, 0.915)
CHAIN = {BATTLE_DONE: DONE_CONFIRM, EVENT_BONUS: BONUS_CONFIRM, REWARD_SKIP: SKIP, MISSION_RESULT: REWARD_CONFIRM, REWARD: REWARD_CONFIRM}
# The story player's Menu, the Skip at the end of the icon row it opens, and the "Skip this story?" dialog's Confirm, where a video's "Skip?" has its own too.
MENU = (0.94, 0.055)
MENU_SKIP = (0.943, 0.165)
SKIP_CONFIRM = (0.598, 0.725)
# Left of the Menu label, white while the menu is shut. An open Menu goes dark (value 77-85 against 246), whatever the scene behind it.
MENU_SWATCH = (0.91, 0.055)
# Times the story skip opens Menu and presses Skip, and the seconds each waits for the skip question.
SKIP_TRIES = 3
SKIP_WAIT = 4
# Seconds a skipped story gets to leave, loading screens not counted, before what follows is taken for a full-screen video.
VIDEO_AFTER = 10
# Where a tap brings up a video's "Skip?" Notice.
VIDEO_TAP = (0.50, 0.50)


def button_colour(task: Any, point: tuple[float, float], colour: tuple[tuple[int, int, int], tuple[int, int, int]]) -> bool:
    """Say whether a battle button is filled with `colour`.

    Args:
        task: The running `BaseBATask`, in a battle.
        point: The button, `SPEED` or `AUTO`.
        colour: The HSV range, from the constants above.

    Returns:
        True when at least `BUTTON_SHARE` of the square around the button is that colour.
    """
    return task.colour_share(*point, int(BUTTON_HALF * task.frame.shape[1]), colour) >= BUTTON_SHARE


def speed_level(task: Any) -> int | None:
    """Read the battle speed from the speed button's colour.

    Args:
        task: The running `BaseBATask`, in a battle.

    Returns:
        1 for white, 2 for blue, 3 for yellow. None when the button is hidden, such as under an EX cutscene.
    """
    for level, colour in SPEED_COLOURS:
        if button_colour(task, SPEED, colour):
            return level
    return None


def settled_speed(task: Any) -> int | None:
    """Read the battle speed once it has held for `SPEED_HOLD`, past the flash a tap leaves on the button.

    Args:
        task: The running `BaseBATask`, in a battle.

    Returns:
        The speed, as `speed_level` gives it. None when none held within `SPEED_TIMEOUT`.
    """
    start = held_since = time.time()
    level = speed_level(task)
    while time.time() - start < SPEED_TIMEOUT:
        task.next_frame()
        latest = speed_level(task)
        if latest != level:
            level, held_since = latest, time.time()
        elif level is not None and time.time() - held_since >= SPEED_HOLD:
            return level
    return None


def auto_on(task: Any) -> bool:
    """Say whether AUTO is on.

    Args:
        task: The running `BaseBATask`, in a battle.

    Returns:
        True when the AUTO button is yellow.
    """
    return button_colour(task, AUTO, STAR_YELLOW)


def set_battle(task: Any):
    """Put the battle at the fastest speed with AUTO on, pressing only what is not set.

    Args:
        task: The running `BaseBATask`, in a battle.

    Raises:
        RuntimeError: The speed did not reach `TOP_SPEED`, or AUTO did not turn on.
    """
    level = settled_speed(task)
    for _ in range(SPEED_PRESSES):
        if level == TOP_SPEED:
            break
        level = press_until_changed(task, SPEED, lambda: settled_speed(task), BATTLE)
    if level != TOP_SPEED:
        raise RuntimeError("battle speed stuck")
    if not auto_on(task) and not press_until(task, AUTO, lambda: auto_on(task), BATTLE):
        raise RuntimeError("AUTO did not turn on")


def keep_speed(task: Any):
    """Tap the speed button when the battle has dropped below `TOP_SPEED`. `fight` calls it on each frame of the battle.

    Args:
        task: The running `BaseBATask`, in a battle.
    """
    if speed_level(task) in (None, TOP_SPEED) or task.current_page({BATTLE}) != BATTLE:
        return
    if settled_speed(task) not in (None, TOP_SPEED):
        task.click_relative(*SPEED)


def menu_open(task: Any) -> bool:
    """Say whether the story player's menu row is open, which Menu would shut again.

    Args:
        task: The running `BaseBATask`, on the story player.

    Returns:
        True when the Menu button is not white.
    """
    return not button_colour(task, MENU_SWATCH, WHITE)


def skip_video(task: Any, targets: set[str]) -> str:
    """Skip a full-screen video, which shows no button until it is tapped.

    Args:
        task: The running `BaseBATask`, on a screen no probe knows.
        targets: The pages that can show once the video is gone, from `skip_story`.

    Returns:
        The one of `targets` that showed.

    Raises:
        TimeoutError: Neither the "Skip?" Notice nor any of `targets` showed in `SKIP_TRIES` taps.
    """
    task.step("Skipping a video")
    for attempt in range(1, SKIP_TRIES + 1):
        task.click_relative(*VIDEO_TAP)
        try:
            shown = task.wait_any(targets | {VIDEO_SKIP}, SKIP_WAIT)
            break
        except TimeoutError:
            if attempt == SKIP_TRIES:
                raise
    return task.click_through(SKIP_CONFIRM, VIDEO_SKIP, targets, MOBILIZE_TIMEOUT) if shown == VIDEO_SKIP else shown


def skip_story(task: Any, targets: set[str]) -> str:
    """Skip the story playing, through Menu, its Skip and the "Skip this story?" Confirm.

    A scene fading in drops the Menu tap and turns the button dark, which reads as an open menu. So Menu is checked again on each try.

    Args:
        task: The running `BaseBATask`, on the story player.
        targets: The pages that can show once the story is gone, from the caller.

    Returns:
        The one of `targets` that showed.

    Raises:
        RuntimeError: The menu did not open.
        TimeoutError: The skip question did not show in `SKIP_TRIES` tries, or none of `targets` did after it.
    """
    task.step("Skipping the story")
    for attempt in range(1, SKIP_TRIES + 1):
        if not menu_open(task) and not press_until(task, MENU, lambda: menu_open(task), STORY):
            raise RuntimeError("story menu did not open")
        try:
            task.click_through(MENU_SKIP, STORY, {STORY_SKIP}, SKIP_WAIT)
            break
        except TimeoutError:
            if attempt == SKIP_TRIES:
                raise
    try:
        return task.click_through(SKIP_CONFIRM, STORY_SKIP, targets, VIDEO_AFTER)
    except TimeoutError:
        return skip_video(task, targets)


def quick_lit(task: Any) -> bool:
    """Say whether Quick Formation can be pressed, giving it `QUICK_FADE` to fade in.

    Args:
        task: The running `BaseBATask`, on Formation.

    Returns:
        True once the button's icon is dark, False when it stayed greyed out.
    """
    start = time.time()
    while task.colour_share(*QUICK, int(BUTTON_HALF * task.frame.shape[1]), QUICK_INK) < QUICK_LIT:
        if time.time() - start > QUICK_FADE:
            return False
        task.next_frame()
    return True


def auto_form(task: Any, preset_ok: bool):
    """Fill the team with Quick Formation's Auto, or leave a preset team as it is.

    Args:
        task: The running `BaseBATask`, on Formation.
        preset_ok: True where the game may preset the team, from `fight`. Quick Formation is greyed out then.

    Raises:
        TimeoutError: Quick Formation did not open.
        RuntimeError: Quick Formation is greyed out and no preset team is allowed, or Auto formed no team.
    """
    if not quick_lit(task):
        if not preset_ok:
            raise RuntimeError("Quick Formation is greyed out")
        task.log_info("Battle: preset team")
        return
    task.click_through(QUICK, FORMATION, {QUICK_FORMATION})
    if not press_until(task, QUICK_AUTO, lambda: any("automatically formed" in text for text in task.read_texts(TOAST_BOX)), QUICK_FORMATION):
        raise RuntimeError("Quick Formation's Auto formed no team")
    task.click_through(QUICK_CONFIRM, QUICK_FORMATION, {FORMATION})


def fight(task: Any, back_to: str, preset_ok: bool = False):
    """Fight the stage open on Mission Info with Quick Formation's Auto team, then press through the after-battle screens, skipping any story.

    Args:
        task: The running `BaseBATask`, on Mission Info.
        back_to: The page the game returns to after the battle, such as the Event page.
        preset_ok: True for an Event Story battle, where the game may preset the team.

    Raises:
        RuntimeError: Auto formed no team, speed or AUTO would not set, or the battle did not finish within `BATTLE_TIMEOUT`.
    """
    if task.click_through(START_MISSION, MISSION_INFO, {FORMATION, STORY}) == STORY:
        skip_story(task, {FORMATION})
    task.step("Battle: forming a team")
    auto_form(task, preset_ok)
    task.click_through(MOBILIZE, FORMATION, {BATTLE}, MOBILIZE_TIMEOUT)
    set_battle(task)
    task.step("Battle: fighting")
    try:
        shown = task.wait_any({BATTLE_DONE}, BATTLE_TIMEOUT, on_miss=lambda: keep_speed(task))
    except TimeoutError as err:
        raise RuntimeError("battle did not finish") from err
    task.step("Battle: finished")
    steps = list(CHAIN)
    while shown != back_to:
        later = {*steps[steps.index(shown) + 1:], back_to}
        shown = task.click_through(CHAIN[shown], shown, later | {STORY})
        if shown == STORY:
            shown = skip_story(task, later)
