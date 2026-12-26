"""The Bounty part: sweep every Bounty ticket on the latest 3-starred stage at the location the player picked.

Campaign opens Bounty's Location Select, and `TicketSweepPart` does the rest. Only the tile, the page and the locations are Bounty's own.
"""

from src.tasks.pages import BOUNTY_SELECT
from src.tasks.parts import OFF
from src.tasks.parts import Setting
from src.tasks.sweep import TicketSweepPart

# The Bounty tile on Campaign.
BOUNTY_TILE = (0.58, 0.57)
# The tile's dot, shown while there are tickets to spend.
BOUNTY_BADGE = (0.578, 0.5555)
# Each location's row on Location Select, in the order the game lists them.
LOCATIONS = {
    "Overpass": (0.74, 0.30),
    "Desert Railroad": (0.74, 0.47),
    "Classroom": (0.74, 0.64),
    "Ruined Road": (0.74, 0.81),
    # Only its top edge shows until the list is scrolled, which is enough to open it.
    "Historic Mansion": (0.74, 0.93),
}


class BountyPart(TicketSweepPart):
    """Sweep the day's Bounty tickets at the picked location."""

    name = "Bounty"
    description = "Sweeps your Bounty tickets on the latest stage at the location you pick."
    info = "Only a 3-starred stage can be swept. Each location drops Tech Notes and Artifacts for different academies."
    settings = (
        Setting("Bounty Location", "Overpass", "Which Bounty location to sweep. Off sweeps nothing.",
                "Overpass: Gehenna, Highlander.\nDesert Railroad: Trinity, Valkyrie.\nClassroom: Millennium, Arius.\n"
                "Ruined Road: Hyakkiyako, Shanhaijing, Wildhunt.\nHistoric Mansion: Abydos, Red Winter, Odyssey.",
                {"type": "drop_down", "options": [OFF, *LOCATIONS]}),
    )
    tile = BOUNTY_TILE
    select_page = BOUNTY_SELECT
    places = LOCATIONS
    ticket = "Bounty Ticket"
    badge = BOUNTY_BADGE
