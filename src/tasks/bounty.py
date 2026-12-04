"""The Bounty part: sweep every Bounty ticket on the latest 3-starred stage at the location the player picked.

Campaign opens Bounty's Location Select, and `TicketSweepPart` does the rest. Only the tile, the page, the locations and the setting are Bounty's own.
"""

from src.tasks.pages import BOUNTY_SELECT
from src.tasks.parts import Setting
from src.tasks.sweep import TicketSweepPart

# The Bounty tile on Campaign.
BOUNTY_TILE = (0.58, 0.57)
# Each location's row on Location Select, in the order the game lists them.
LOCATIONS = {
    "Overpass": (0.74, 0.30),
    "Desert Railroad": (0.74, 0.47),
    "Classroom": (0.74, 0.64),
}
# What a Bounty sweep spends, as its Notice names it.
TICKET = "Bounty Ticket"


class BountyPart(TicketSweepPart):
    """Sweep the day's Bounty tickets at the picked location."""

    name = "Bounty"
    description = "Sweeps your Bounty tickets on the latest stage at the location you pick."
    info = "Only a 3-starred stage can be swept. Each location drops Tech Notes and Artifacts for different academies."
    settings = (
        Setting("Bounty location", "Overpass", "Which Bounty location to sweep.",
                "Overpass: Gehenna, Shanhaijing, Valkyrie, Highlander. Desert Railroad: Trinity, Hyakkiyako, Arius. "
                "Classroom: Millennium, Abydos, Red Winter, Wildhunt.",
                {"type": "drop_down", "options": list(LOCATIONS)}),
    )
    tile = BOUNTY_TILE
    select_page = BOUNTY_SELECT
    places = LOCATIONS
    ticket = TICKET
    setting = "Bounty location"
