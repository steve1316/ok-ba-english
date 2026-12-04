"""The Scrimmage part: sweep every Scrimmage ticket on the latest 3-starred stage at the academy the player picked.

Campaign opens Scrimmage's Academy Select, and `TicketSweepPart` does the rest. Only the tile, the page and the academies are Scrimmage's own.
"""

from src.tasks.pages import SCRIMMAGE_SELECT
from src.tasks.parts import Setting
from src.tasks.sweep import TicketSweepPart

# The Scrimmage tile on Campaign.
SCRIMMAGE_TILE = (0.555, 0.85)
# Each academy's row on Academy Select, in the order the game lists them.
ACADEMIES = {
    "Trinity": (0.74, 0.28),
    "Gehenna": (0.74, 0.43),
    "Millennium": (0.74, 0.58),
}
# What a Scrimmage sweep spends, as its Notice names it.
TICKET = "Scrimmage Ticket"


class ScrimmagePart(TicketSweepPart):
    """Sweep the day's Scrimmage tickets at the picked academy."""

    name = "Scrimmage"
    description = "Sweeps your Scrimmage tickets on the latest stage at the academy you pick."
    info = "Only a 3-starred stage can be swept. Each sweep also costs AP."
    settings = (
        Setting("Scrimmage academy", "Trinity", "Which academy's Scrimmage to sweep.",
                "Each academy drops Exclusive Weapon Growth materials for its own students.",
                {"type": "drop_down", "options": list(ACADEMIES)}),
    )
    tile = SCRIMMAGE_TILE
    select_page = SCRIMMAGE_SELECT
    places = ACADEMIES
    ticket = TICKET
    setting = "Scrimmage academy"
