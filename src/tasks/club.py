"""The Club part: open Club from the lobby's Social menu and confirm the daily Club Attendance Reward.

Opening Club once a day brings up the reward popup, x10 AP sent to the Mailbox. No popup means it was claimed already. The part waits
`POPUP_GRACE` before trusting a Club page with no popup, since a popup left up after the part ends would block the Home button.
"""

from src.tasks.pages import CLUB
from src.tasks.pages import CLUB_REWARD
from src.tasks.pages import SOCIAL
from src.tasks.parts import Part
from src.tasks.parts import Result

# The Club card on the Social menu, in frame fractions.
CLUB_CARD = (0.24, 0.53)
# The reward popup's Confirm button, in frame fractions.
CONFIRM = (0.50, 0.68)
# Seconds the Club page or the popup must hold before it counts. The popup was up 0.5 s after the click, and the Tasks popup has run 2 s late.
POPUP_GRACE = 3.0


class ClubPart(Part):
    """Claim the daily Club Attendance Reward."""

    name = "Club"
    description = "Claims the daily Club Attendance Reward."
    info = "Runs before Mail by default, since the AP is sent to the Mailbox."

    def run(self, task) -> Result:
        """Open Club when Social shows its dot, and confirm the reward popup if it comes up.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when the reward was confirmed. SKIPPED when the lobby showed no Social dot or Club opened with no popup.
        """
        if task.nothing_badged(SOCIAL):
            task.log_info(f"{self.name}: already claimed")
            return Result.SKIPPED
        task.go(SOCIAL)
        if task.click_through(CLUB_CARD, SOCIAL, {CLUB_REWARD, CLUB}, hold=POPUP_GRACE) == CLUB:
            task.log_info(f"{self.name}: already claimed")
            return Result.SKIPPED
        task.click_through(CONFIRM, CLUB_REWARD, {CLUB})
        task.log_info(f"{self.name}: claimed the attendance reward")
        return Result.DONE
