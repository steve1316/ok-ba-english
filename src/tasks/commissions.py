"""The Commissions part: sweep the latest 3-starred stage of the Commission the player picked, with AP.

Campaign opens Commissions' Request Select, and `TicketSweepPart` does the rest. Commissions has no tickets, so it reads the top bar's AP,
sweeps as many times as its own setting asks, and its Notice names the AP total rather than the count.
"""

from src.tasks.pages import COMMISSIONS_SELECT
from src.tasks.parts import OFF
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
        Setting("Commissions Request", OFF, "Which Commission to sweep. Off sweeps nothing.", "Base Defense drops Student EXP items. Item Retrieval drops Credits.",
                {"type": "drop_down", "options": [OFF, *REQUESTS]}),
        Setting("Commissions Sweeps", 0, "How many times to sweep. 0 will sweep as many times as your AP allows.",
                "Each sweep costs AP. Fewer are swept when the AP runs short.", {"min": 0, "max": 99}, needs="Commissions Request"),
    )
    tile = COMMISSIONS_TILE
    select_page = COMMISSIONS_SELECT
    places = REQUESTS
    ticket = "AP"
    stock_box = AP_BOX
    any_amount = True
    limit_setting = "Commissions Sweeps"

    def spends_ap(self, config: dict) -> bool:
        """Say whether anything is set to run.

        Args:
            config: The settings, from `task.part_config()`.

        Returns:
            True when a Commission is picked, since its sweeps cost AP.
        """
        return config["Commissions Request"] != OFF
