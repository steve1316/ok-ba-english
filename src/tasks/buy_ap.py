"""The Buy AP part: buy AP refills with Pyroxene, up to the player's daily number.

The Lobby's + beside AP opens the game's Purchase AP dialog, which sells one price band at a time. This spends Pyroxene, so
Confirm is pressed only once the prices read as `PRICE_BANDS` says, and never twice for one dialog.
"""

import re
import time

from src.tasks.pages import AP_PURCHASE
from src.tasks.pages import LOBBY
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.sweep import AP_BOX
from src.tasks.sweep import owned

REFILLS = "AP Refills"
# The game sells this many refills a day.
MAX_REFILLS = 20
# What one refill gives, and the AP the game never goes past.
REFILL_AP, AP_LIMIT = 120, 999
# (last refill of the band, Pyroxene per refill).
PRICE_BANDS = ((3, 30), (6, 60), (9, 100), (12, 150), (15, 200), (MAX_REFILLS, 300))
# The row warns above this many, where the price first goes up.
WARN_ABOVE = PRICE_BANDS[0][0]
# The + beside AP on the Lobby, and the dialog's +, Cancel and Confirm.
AP_PLUS = (0.492, 0.049)
MORE = (0.629, 0.480)
CANCEL = (0.403, 0.698)
CONFIRM = (0.599, 0.698)
# OCR boxes: the Lobby's Pyroxene, then the dialog's "Can purchase N/20 time(s)", Unit Cost and Total Cost.
PYROXENE_BOX = (0.70, 0.02, 0.775, 0.08)
LEFT_BOX = (0.38, 0.36, 0.62, 0.41)
UNIT_BOX = (0.37, 0.545, 0.47, 0.60)
TOTAL_BOX = (0.61, 0.545, 0.72, 0.60)
LEFT = re.compile(r"Can purchase (\d+)\s*/\s*(\d+)")
# Seconds the total has to follow a press of +.
PRESS_TIME = 1.5


def price_of(refill: int) -> int:
    """Give the price of one refill.

    Args:
        refill: Which refill of the day, 1 to `MAX_REFILLS`.

    Returns:
        Its price in Pyroxene.
    """
    return next(price for last, price in PRICE_BANDS if refill <= last)


def cost_of(refills: int) -> int:
    """Give what a day's refills cost in all.

    Args:
        refills: How many, 0 to `MAX_REFILLS`.

    Returns:
        The total in Pyroxene.
    """
    return sum(price_of(refill) for refill in range(1, refills + 1))


def refill_warning(refills: int) -> str:
    """Word the warning under the `REFILLS` row.

    Args:
        refills: The row's value.

    Returns:
        The day's cost once it passes `WARN_ABOVE`, else "".
    """
    if refills <= WARN_ABOVE:
        return ""
    return f"{refills} refills cost {cost_of(refills):,} Pyroxenes a day. Past {WARN_ABOVE}, each one costs at least double."


def read_amount(task, box: tuple[float, float, float, float]) -> int | None:
    """Read a price or balance, such as "28,491".

    Args:
        task: The running `BaseBATask`.
        box: Where it is, one of the OCR boxes above.

    Returns:
        The number, or None when it did not read.
    """
    digits = "".join(task.read_texts(box)).replace(",", "").strip()
    return int(digits) if digits.isdigit() else None


def set_count(task, count: int, price: int):
    """Press + until the dialog's total shows `count` refills, waiting for each press to show.

    A dropped press leaves the total short, which the caller reads and buys as fewer.

    Args:
        task: The running `BaseBATask`, on the Purchase AP dialog, which opens at 1.
        count: How many refills to set.
        price: What each one costs.
    """
    for shown in range(2, count + 1):
        task.click_relative(*MORE)
        deadline = time.time() + PRESS_TIME
        while time.time() < deadline:
            task.next_frame()
            if read_amount(task, TOTAL_BOX) == price * shown:
                break


def buy_band(task, wanted: int, last_left: int | None) -> tuple[int, int]:
    """Open the dialog and buy as many of the wanted refills as its price band sells.

    Args:
        task: The running `DailyRunTask`, on the Lobby.
        wanted: The day's total the player asked for.
        last_left: Refills the dialog had left before the last purchase, or None before the first.

    Returns:
        How many were bought, 0 to stop, and the refills the dialog had left when it opened.

    Raises:
        RuntimeError: The dialog or its prices did not read as expected, or the last purchase did not go through. Nothing more was bought.
    """
    pyroxene = read_amount(task, PYROXENE_BOX)
    ap = owned(task, AP_BOX)
    if pyroxene is None or ap is None:
        raise RuntimeError("the AP or Pyroxenes on the Lobby did not read, nothing bought")
    task.click_through(AP_PLUS, LOBBY, {AP_PURCHASE})
    found = LEFT.search(" ".join(task.read_texts(LEFT_BOX)))
    if not found:
        raise RuntimeError("the refills left did not read, nothing bought")
    left, total = int(found.group(1)), int(found.group(2))
    if last_left is not None and left >= last_left:
        raise RuntimeError("the last purchase did not go through, stopped")
    bought = total - left
    count = min(wanted - bought, left)
    if count <= 0:
        task.log_info(f"Buy AP: {bought} refill(s) already bought today")
        return 0, left
    price = price_of(bought + 1)
    band_last = next(last for last, _ in PRICE_BANDS if bought < last)
    count = min(count, band_last - bought, (AP_LIMIT - ap) // REFILL_AP, pyroxene // price)
    if count <= 0:
        task.log_info(f"Buy AP: no room for more, with {ap} AP and {pyroxene} Pyroxenes")
        return 0, left
    set_count(task, count, price)
    unit, cost = read_amount(task, UNIT_BOX), read_amount(task, TOTAL_BOX)
    if unit != price or not cost or cost % price or cost > price * count:
        raise RuntimeError(f"the price reads {unit} each and {cost} in all, expected {price} each, nothing bought")
    task.step(f"Buy AP: buying {cost // price} refill(s) for {cost} Pyroxenes")
    # Clicked once and never retried, since a second Confirm could buy again.
    task.click_relative(*CONFIRM)
    task.wait_any({LOBBY})
    return cost // price, left


class BuyAPPart(Part):
    """Buy the day's AP refills before the parts that spend AP."""

    name = "Buy AP"
    description = "Buys AP refills with Pyroxenes, up to the number you set."
    info = "In a Daily Run, it only buys when a part listed after it spends AP. Refills you already bought today count toward the number."
    counts = ("Refills",)
    settings = (
        Setting(REFILLS, 0, "How many AP refills to have bought each day. 0 buys nothing.",
                "Each gives 120 AP. Refills 1-3 cost 30 Pyroxenes each, and the price rises every 3 after that.", {"min": 0, "max": MAX_REFILLS},
                warn=refill_warning),
    )

    def run(self, task) -> Result:
        """Buy up to the day's number, one price band per dialog. The part ends on the Lobby.

        Args:
            task: The running task, on the Lobby.

        Returns:
            DONE when anything was bought. SKIPPED when the number is 0 or already met, nothing later spends AP, or there is no room or Pyroxene.

        Raises:
            RuntimeError: As `buy_band` raises.
        """
        config = task.part_config()
        wanted = config[REFILLS]
        if not wanted:
            task.log_info("Buy AP: nothing set")
            return Result.SKIPPED
        later = task.later_parts()
        if later is not None and not any(part.spends_ap(config) for part in later):
            task.log_info("Buy AP: nothing after this spends AP")
            return Result.SKIPPED
        bought, last_left = 0, None
        try:
            while True:
                count, last_left = buy_band(task, wanted, last_left)
                if not count:
                    break
                bought += count
                task.tally("Refills", bought, f"{bought} refill(s) bought")
                # Read from the dialog itself, so the loop ends without opening it again once the number is met.
                if MAX_REFILLS - last_left + count >= wanted:
                    break
        finally:
            # Left open, the Lobby shows through it and the next part would click blind.
            if task.current_page({AP_PURCHASE}):
                task.click_relative(*CANCEL)
                task.wait_any({LOBBY})
        return Result.DONE if bought else Result.SKIPPED
