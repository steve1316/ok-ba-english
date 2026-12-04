"""The Commissions part: sweep the latest 3-starred stage of the Commission the player picked, with AP.

Campaign opens Commissions' Request Select, and `TicketSweepPart` does the rest. Commissions has no tickets, so it reads the top bar's AP,
sweeps as many times as its own setting asks, and its Notice names the AP total rather than the count.
"""

from src.tasks.pages import COMMISSIONS_SELECT
from src.tasks.parts import Setting
from src.tasks.sweep import AP_BOX
from src.tasks.sweep import TicketSweepPart

# The Commissions tile on Campaign.
COMMISSIONS_TILE = (0.565, 0.71)
# Each request's row on Request Select, in the order the game lists them.
REQUESTS = {
    "Base Defense": (0.74, 0.28),
    "Item Retrieval": (0.74, 0.43),
}


class CommissionsPart(TicketSweepPart):
    """Sweep the picked Commission with AP, as many times as the player set."""

    name = "Commissions"
    description = "Sweeps the latest stage of the Commission you pick with AP."
    info = "Only a 3-starred stage can be swept."
    settings = (
        Setting("Commissions request", "Base Defense", "Which Commission to sweep.", "Base Defense drops Student EXP items. Item Retrieval drops Credits.",
                {"type": "drop_down", "options": list(REQUESTS)}),
        Setting("Commissions sweeps", 0, "How many times to sweep. 0 sweeps as many times as your AP allows.",
                "Each sweep costs AP. Fewer are swept when the AP runs short.", {"min": 0, "max": 99}),
    )
    tile = COMMISSIONS_TILE
    select_page = COMMISSIONS_SELECT
    places = REQUESTS
    ticket = "AP"
    stock_box = AP_BOX
    any_amount = True

    def limit(self, task) -> int:
        """Say how many sweeps to run at most, from the "Commissions sweeps" setting.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            The setting's value. 0 sweeps as many times as Max allows.
        """
        return task.part_config()["Commissions sweeps"]
