"""The Free Daily Pack part: buy the one free pack in the Cash Shop's General > Daily tab.

The Cash Shop also sells packs for real money, so nothing is tapped unless OCR reads the price as "Free", first on the card and
again on the purchase dialog. A dialog that is not free is cancelled and the part stops.
"""

import re

from src.tasks.pages import CASH_SHOP
from src.tasks.pages import PURCHASE
from src.tasks.pages import REWARD
from src.tasks.pages import SHOP_DAILY
from src.tasks.parts import Part
from src.tasks.parts import Result

# Shop tabs, in frame fractions.
GENERAL = (0.088, 0.438)
DAILY_TAB = (0.695, 0.137)
# The pack card's price button, which opens the purchase dialog.
FREE_PACK = (0.300, 0.587)
# The purchase dialog's buttons.
CONFIRM = (0.597, 0.821)
CANCEL = (0.409, 0.820)
# OCR boxes `(x, y, to_x, to_y)`: the card's "Can purchase N time(s) a day" line, its price, and the dialog's cost.
LEFT_BOX = (0.2, 0.43, 0.4, 0.47)
PRICE_BOX = (0.22, 0.56, 0.38, 0.62)
COST_BOX = (0.6, 0.59, 0.74, 0.64)
LEFT = re.compile(r"Can purchase (\d+)")


class FreePackPart(Part):
    """Buy the Free Daily Pack."""

    name = "Free Daily Pack"
    description = "Takes the Cash Shop's free daily pack."
    info = "Nothing is bought unless the price reads Free, on the card and again on the purchase dialog."

    def can_start_here(self, task) -> bool:
        """Start in the Cash Shop without going back to the lobby.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True when the Cash Shop is already up.
        """
        return task.current_page({SHOP_DAILY, CASH_SHOP}) is not None

    def run(self, task) -> Result:
        """Open General > Daily, and buy the pack when it has a purchase left and reads free twice.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when the pack was bought. SKIPPED when the lobby showed no Cash Shop badge or the pack was already bought today.

        Raises:
            RuntimeError: The card's purchases left did not read, or the card or the purchase dialog did not read "Free". Nothing was bought.
        """
        if task.nothing_badged(CASH_SHOP):
            task.log_info(f"{self.name}: already claimed")
            return Result.SKIPPED
        if task.current_page({SHOP_DAILY}) != SHOP_DAILY:
            task.go(CASH_SHOP)
            task.click_relative(*GENERAL)
            task.click_through(DAILY_TAB, CASH_SHOP, {SHOP_DAILY})
        left = LEFT.search(" ".join(task.read_texts(LEFT_BOX)))
        if not left:
            raise RuntimeError(f"{self.name} purchases left do not read, left unbought")
        if left.group(1) == "0":
            task.log_info(f"{self.name}: already claimed")
            return Result.SKIPPED
        if "Free" not in task.read_texts(PRICE_BOX):
            raise RuntimeError(f"{self.name} does not read free, left unbought")
        task.click_through(FREE_PACK, SHOP_DAILY, {PURCHASE})
        if "Free" not in task.read_texts(COST_BOX):
            task.click_through(CANCEL, PURCHASE, {SHOP_DAILY})
            raise RuntimeError(f"{self.name} purchase does not cost free, cancelled")
        task.click_through(CONFIRM, PURCHASE, {REWARD})
        task.wait_any({SHOP_DAILY})
        task.log_info(f"{self.name}: claimed the pack")
        return Result.DONE
