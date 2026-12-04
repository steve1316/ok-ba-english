"""The Mail and Tasks parts: open a page, press each lit claim button, and clear the reward popup it brings up.

Each part checks the lobby's badge dot first, so a page with nothing to claim is never opened. Adapted from BAAH's
`CollectMails` and `CollectDailyRewards` (MIT).
"""

from src.tasks.pages import FULL
from src.tasks.pages import REWARD
from src.tasks.parts import Part
from src.tasks.parts import Result

# Claim buttons, in frame fractions.
MAIL_CLAIM_ALL = (0.887, 0.926)
TASKS_CLAIM_ALL = (0.898, 0.926)
# The "Complete at least 8 Daily Task(s)" claim. Checked after Claim All, since claiming tasks is what fills it.
TASKS_COMPLETE = (0.760, 0.928)


class ClaimPart(Part):
    """A part that presses the lit claim buttons on one page."""

    # The page in `PAGES` the buttons are on.
    page = ""
    # Claim buttons, pressed in this order when lit.
    buttons: tuple[tuple[float, float], ...] = ()

    def can_start_here(self, task) -> bool:
        """Start on the part's own page without going back to the lobby.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True when `page` is already up.
        """
        return task.current_page({self.page}) == self.page

    def run(self, task) -> Result:
        """Press each lit button, clearing the reward popup or full-inventory notice after each.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when a press gave a reward. SKIPPED when the lobby showed no badge, no button was lit, or the inventory was full.
        """
        if task.nothing_badged(self.page):
            return Result.SKIPPED
        task.go(self.page)
        claimed = False
        for button in self.buttons:
            if not task.button_lit(*button):
                continue
            shown = task.click_through(button, self.page, {REWARD, FULL})
            task.wait_any({self.page})
            if shown == REWARD:
                claimed = True
            else:
                task.log_info(f"{self.name}: inventory full, left unclaimed")
        return Result.DONE if claimed else Result.SKIPPED


class MailPart(ClaimPart):
    """Claim everything in the mailbox."""

    name = "Mail"
    description = "Claims everything in the Mailbox."
    info = "Runs after the Cafe by default, since AP over the limit is sent to the Mailbox."
    section = "Claims"
    page = "mailbox"
    buttons = (MAIL_CLAIM_ALL,)


class TasksPart(ClaimPart):
    """Claim finished tasks, then the daily completion reward."""

    name = "Tasks"
    description = "Claims the finished tasks, then the daily completion reward."
    info = "Runs last by default, so what the other parts finish counts toward it."
    section = "Claims"
    page = "tasks"
    buttons = (TASKS_CLAIM_ALL, TASKS_COMPLETE)
