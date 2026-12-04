"""The Bounty part: sweep every Bounty ticket on the latest 3-starred stage at the location the player picked.

Campaign opens Bounty's Location Select, which shows the tickets owned. Each location's Stage List opens scrolled to the latest
3-starred stage, so its bottom-most Enter is the stage to sweep, and `sweep` does the rest from Mission Info.
"""

from src.tasks.pages import BOUNTY_SELECT
from src.tasks.pages import CAMPAIGN
from src.tasks.pages import MISSION_INFO
from src.tasks.pages import STAGE_LIST
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.sweep import latest_enter
from src.tasks.sweep import sweep
from src.tasks.sweep import tickets_owned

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


class BountyPart(Part):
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

    def run(self, task) -> Result:
        """Open the picked location and sweep its latest stage with every ticket. The part ends on the Stage List.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when anything was swept. SKIPPED when there were no tickets, or Max left nothing to sweep.

        Raises:
            RuntimeError: The location setting is unknown, the tickets or the stage did not read, or `sweep` refused the stage.
        """
        name = task.part_config()["Bounty location"]
        if name not in LOCATIONS:
            raise RuntimeError(f"unknown Bounty location {name!r}")
        task.go(CAMPAIGN)
        task.click_through(BOUNTY_TILE, CAMPAIGN, {BOUNTY_SELECT})
        owned = tickets_owned(task)
        if owned is None:
            raise RuntimeError("could not read Bounty tickets")
        if owned == 0:
            task.log_info("Bounty: no tickets")
            return Result.SKIPPED
        task.click_through(LOCATIONS[name], BOUNTY_SELECT, {STAGE_LIST})
        latest = latest_enter(task)
        if latest is None:
            raise RuntimeError("no stage to enter")
        task.click_through(latest, STAGE_LIST, {MISSION_INFO})
        count = sweep(task, TICKET)
        task.log_info(f"Bounty: swept {count} at {name}")
        return Result.DONE if count else Result.SKIPPED
