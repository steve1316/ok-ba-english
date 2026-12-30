"""The Tactical Challenge part: take the Time and Daily Rewards, then spend the player's tickets on the weakest opponent.

Campaign's tile opens the page. Each claim is pressed once when lit, since the Time Reward lights again within a minute. A fight waits
out the Standby cooldown first, because the opponent dialog opens during it anyway. Either result, WIN or LOSE, counts for the daily task.
"""

import re
import time
from typing import Any

from src.tasks.battle import MOBILIZE
from src.tasks.battle import MOBILIZE_TIMEOUT
from src.tasks.claims import press_lit
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import TACTICAL
from src.tasks.pages import TC_FORMATION
from src.tasks.pages import TC_OPPONENT
from src.tasks.pages import TC_RANK_CHANGED
from src.tasks.pages import TC_RESULT
from src.tasks.pages import Probe
from src.tasks.parts import CampaignPart
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.sweep import owned
from src.tasks.sweep import press_until

# Campaign's Tactical Challenge tile, above its label.
TC_TILE = (0.68, 0.80)
# The tile's dot, shown while there are rewards to claim or tickets to spend.
TC_BADGE = (0.7275, 0.8435)
# The claim buttons on the page's left panel. OCR reads "Claim" lit or grey, so `button_lit` tells them apart.
TIME_CLAIM = (0.276, 0.537)
DAILY_CLAIM = (0.276, 0.647)
CLAIMS = (TIME_CLAIM, DAILY_CLAIM)
# What the Info tab says of rewards the game refused. Its Notice blames the inventory, but it shows with the AP at its limit.
AP_FULL = "Not claimed, AP is full"
# "Tickets Owned 5/5", read as one box or two.
TICKETS_BOX = (0.04, 0.65, 0.22, 0.70)
# "Standby Time 00:23" while the cooldown after a fight runs, about 30 s. When it ends no mm:ss reads there.
STANDBY_BOX = (0.04, 0.70, 0.22, 0.76)
STANDBY_COUNT = re.compile(r"\d+:\d+")
# Seconds to wait for Standby to end.
STANDBY_TIMEOUT = 40
# The opponent list's bottom row. The list is sorted strongest first, so this is the weakest opponent whatever list is up.
BOTTOM_ROW = (0.50, 0.79)
# The Battle Opponent dialog's Attack Formation button.
ATTACK = (0.50, 0.795)
# The Skip Battle tick box on the Attack Formation page. Steam draws it further right than MuMu, and this spot is inside both.
SKIP_BATTLE = (0.879, 0.836)
# The ticked box's bright blue, measured hue 93-94, sat 150-170, value ~250. The unticked box around it is duller, sat ~105, value ~190.
TICK_BLUE = ((88, 140, 235), (98, 255, 255))
# Half the tick patch's side, as a fraction of frame width.
TICK_HALF = 0.006
# The share of the patch that must be tick blue.
TICK_SHARE = 0.15
# The Confirm of the Notice that the opponent's rank has changed.
RANK_CHANGED_CONFIRM = (0.50, 0.70)
# Opponents picked for one fight before giving up, since each may move rank before Mobilize.
PICK_TRIES = 3
# Battle Result's Confirm sits at y 0.735 on a WIN and 0.645 on a LOSE, so it is found by OCR. `^` lets the Steam client's key hint follow.
RESULT_CONFIRM = Probe(TC_RESULT, title=re.compile(r"^Confirm"), box=(0.40, 0.60, 0.60, 0.78))


def standby_over(task: Any) -> bool:
    """Say whether the cooldown after a fight has ended.

    Args:
        task: The running `BaseBATask`, on the Tactical Challenge page.

    Returns:
        True when no mm:ss reads in `STANDBY_BOX`.
    """
    return not any(STANDBY_COUNT.search(text) for text in task.read_texts(STANDBY_BOX))


def wait_standby(task: Any):
    """Wait until Standby has ended.

    Args:
        task: The running `BaseBATask`, on the Tactical Challenge page.

    Raises:
        TimeoutError: Standby still counted after `STANDBY_TIMEOUT`.
    """
    start = time.time()
    while not standby_over(task):
        if time.time() - start > STANDBY_TIMEOUT:
            raise TimeoutError("Standby did not end")
        task.next_frame()


def skip_ticked(task: Any) -> bool:
    """Say whether Skip Battle is ticked on the Attack Formation page.

    Args:
        task: The running `BaseBATask`, on the Attack Formation page.

    Returns:
        True when enough of the patch at `SKIP_BATTLE` is `TICK_BLUE`.
    """
    return task.colour_share(*SKIP_BATTLE, int(TICK_HALF * task.frame.shape[1]), TICK_BLUE) >= TICK_SHARE


def fight_bottom(task: Any):
    """Fight the bottom opponent once with Skip Battle ticked, and come back to the page. A WIN and a LOSE both count.

    Args:
        task: The running `BaseBATask`, on the Tactical Challenge page.

    Raises:
        RuntimeError: Skip Battle would not tick, the opponent's rank changed `PICK_TRIES` times, or the Battle Result's Confirm did not read.
        TimeoutError: Standby did not end, or a click did not open its next screen.
    """
    for _ in range(PICK_TRIES):
        wait_standby(task)
        task.click_through(BOTTOM_ROW, TACTICAL, {TC_OPPONENT})
        task.click_through(ATTACK, TC_OPPONENT, {TC_FORMATION})
        # The tick takes a moment to draw. It is a toggle, so it is never pressed a second time.
        if not skip_ticked(task) and not press_until(task, SKIP_BATTLE, lambda: skip_ticked(task), TC_FORMATION, retry_if=lambda: False):
            raise RuntimeError("could not tick Skip Battle")
        if task.click_through(MOBILIZE, TC_FORMATION, {TC_RESULT, TC_RANK_CHANGED}, MOBILIZE_TIMEOUT) == TC_RESULT:
            break
        task.step("Tactical Challenge: the opponent's rank changed, picking again")
        task.click_through(RANK_CHANGED_CONFIRM, TC_RANK_CHANGED, {TACTICAL})
    else:
        raise RuntimeError("the opponent's rank kept changing")
    confirm = task.find_probe(RESULT_CONFIRM)
    if confirm is None:
        raise RuntimeError("Battle Result's Confirm did not read")
    task.click_through(confirm, TC_RESULT, {TACTICAL})


def open_tactical(task: Any, part: CampaignPart) -> bool:
    """Open the Tactical Challenge page from Campaign, unless its tile has no dot.

    Args:
        task: The running `BaseBATask`.
        part: The calling part, whose `badge` is `TC_BADGE`.

    Returns:
        True on the page. False on Campaign, with nothing to claim or spend.
    """
    task.go(CAMPAIGN)
    if part.nothing_on_tile(task):
        return False
    task.click_through(TC_TILE, CAMPAIGN, {TACTICAL})
    return True


def claim_rewards(task: Any, name: str) -> bool:
    """Claim the lit rewards. A reward refused for full AP is left to `TacticalRewardsPart`, once a later part has spent some.

    Args:
        task: The running `BaseBATask`, on the Tactical Challenge page.
        name: The calling part's name, for its log lines.

    Returns:
        True when a reward was claimed.
    """
    claimed, refused = press_lit(task, TACTICAL, CLAIMS, name)
    if claimed:
        task.tally("Rewards", "Claimed", "claimed the rewards")
    elif refused:
        task.tally("Rewards", AP_FULL)
    if refused:
        task.retry_after_ap(TacticalRewardsPart(), AP_FULL)
    return claimed


class TacticalRewardsPart(CampaignPart):
    """Claim the rewards that were refused earlier in the run. Daily Run adds it itself, so it is not in `PARTS`."""

    name = "Tactical Challenge Rewards"
    badge = TC_BADGE

    def run(self, task) -> Result:
        """Open Tactical Challenge and claim what is lit, without fighting. Ends on its page.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when a reward was claimed, else SKIPPED, as when the AP is still full.
        """
        return Result.DONE if open_tactical(task, self) and claim_rewards(task, self.name) else Result.SKIPPED


class TacticalPart(CampaignPart):
    """Claim the Tactical Challenge rewards, then fight the weakest opponent with the tickets the player set."""

    name = "Tactical Challenge"
    counts = ("Rewards", "Fights")
    badge = TC_BADGE
    description = "Claims the Time and Daily Rewards, then spends tickets on the weakest opponent."
    info = "Each fight skips the battle. A fight also counts for the daily task."
    settings = (
        Setting("Tactical Challenge Tickets", 5, "How many tickets to spend on the weakest opponent. 0 will only claim the rewards.",
                "At the AP limit the rewards are refused, so Daily Run claims them after a later part spends AP. A loss still counts for the daily task.",
                {"min": 0, "max": 5}),
    )

    def run(self, task) -> Result:
        """Open Tactical Challenge, claim what is lit, and fight as many times as the setting and the tickets owned allow. Ends on its page.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when a reward was claimed or a fight was fought, else SKIPPED, as when the tile has no dot.

        Raises:
            RuntimeError: The tickets did not read, or a fight failed.
        """
        if not open_tactical(task, self):
            return Result.SKIPPED
        claimed = claim_rewards(task, self.name)
        tickets = owned(task, TICKETS_BOX)
        task.step(f"{self.name}: read {tickets} ticket(s)")
        if tickets is None:
            raise RuntimeError("could not read Tactical Challenge tickets")
        fights = min(task.part_config()[self.settings[0].key], tickets)
        for fought in range(1, fights + 1):
            task.step(f"{self.name}: fight {fought} of {fights}")
            fight_bottom(task)
            task.tally("Fights", fought, f"{fought} fight(s)")
        if not fights:
            task.log_info(f"{self.name}: no fights")
        return Result.DONE if claimed or fights else Result.SKIPPED
