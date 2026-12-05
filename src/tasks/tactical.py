"""The Tactical Challenge part: take the Time and Daily Rewards, then spend the player's tickets on the weakest opponent.

Campaign's tile opens the page. Each claim is pressed once when lit, since the Time Reward lights again within a minute. A fight waits
out the Standby cooldown first, because the opponent dialog opens during it anyway. Either result, WIN or LOSE, counts for the daily task.
"""

import re
import time
from typing import Any

from src.tasks.pages import FULL
from src.tasks.pages import REWARD
from src.tasks.pages import TACTICAL

# The claim buttons on the page's left panel. OCR reads "Claim" lit or grey, so `button_lit` tells them apart.
TIME_CLAIM = (0.276, 0.537)
DAILY_CLAIM = (0.276, 0.647)
# "Tickets Owned 5/5", read as one box or two.
TICKETS_BOX = (0.04, 0.65, 0.22, 0.70)
# "Standby Time 00:23" while the cooldown after a fight runs, about 30 s. When it ends no mm:ss reads there.
STANDBY_BOX = (0.04, 0.70, 0.22, 0.76)
STANDBY_COUNT = re.compile(r"\d+:\d+")
# Seconds to wait for Standby to end.
STANDBY_TIMEOUT = 40


def claim_rewards(task: Any) -> bool:
    """Press each lit claim once, Time Reward then Daily Reward, and clear what each brings up.

    Args:
        task: The running `BaseBATask`, on the Tactical Challenge page.

    Returns:
        True when a press gave a reward. A claim refused at the AP limit does not count.
    """
    claimed = False
    for button in (TIME_CLAIM, DAILY_CLAIM):
        if not task.button_lit(*button):
            continue
        shown = task.click_through(button, TACTICAL, {REWARD, FULL})
        task.wait_any({TACTICAL})
        if shown == REWARD:
            claimed = True
        else:
            task.log_info("Tactical Challenge: inventory full, left unclaimed")
    return claimed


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
