"""The Mail and Tasks parts: open a page, press each lit claim button, and clear the reward popup it brings up.

Each part checks the lobby's badge dot first, so a page with nothing to claim is never opened. Adapted from BAAH's
`CollectMails` and `CollectDailyRewards` (MIT).
"""

from typing import NamedTuple

from src.tasks.pages import FULL
from src.tasks.pages import REWARD
from src.tasks.parts import Part
from src.tasks.parts import Result

# Claim buttons, in frame fractions.
MAIL_CLAIM_ALL = (0.887, 0.926)
TASKS_CLAIM_ALL = (0.898, 0.926)
# The "Complete at least 8 Daily Task(s)" claim. Checked after Claim All, since claiming tasks is what fills it.
TASKS_COMPLETE = (0.760, 0.928)
# Most passes over the buttons. A claim can finish another task and leave Claim All lit, which took 2 passes live.
MAX_PASSES = 5
# Seconds a claim gets to show its popup. Shorter than a page's, since running out only checks the button and presses again.
CLAIM_TIMEOUT = 10


class Claims(NamedTuple):
    """How pressing a page's claim buttons went."""

    # True when a press gave a reward.
    claimed: bool
    # True when the game refused a press for a full inventory, which leaves that reward to claim later.
    refused: bool


def press_lit(task, page: str, buttons: tuple[tuple[float, float], ...], name: str) -> Claims:
    """Press each lit button in order, and pass over them again while one is still lit, clearing the popup after each press.

    A button is pressed once and waited on, since a second press while the claim is in flight can close the reward popup before it is read.
    One refused for a full inventory stays lit, so it is not pressed again.

    Args:
        task: The running `BaseBATask`, on `page`.
        page: The page in `PAGES` the buttons are on.
        buttons: Claim buttons in frame fractions, from the calling part.
        name: The calling part's name, for the full-inventory log line.

    Returns:
        Whether a press gave a reward, and whether one was refused.

    Raises:
        TimeoutError: A button stayed lit through two presses, or the page was gone with no popup.
    """
    claimed = False
    refused = set()
    ignored = set()
    for _ in range(MAX_PASSES):
        pressed = False
        for button in buttons:
            if button in refused or not task.button_lit(*button):
                continue
            pressed = True
            task.step(f"{name}: claiming")
            task.click_relative(*button)
            try:
                shown = task.wait_any({REWARD, FULL}, CLAIM_TIMEOUT)
            except TimeoutError:
                if task.current_page({page}) != page:
                    raise
                if task.button_lit(*button):
                    # The game dropped the press, so the next pass tries once more.
                    if button in ignored:
                        raise
                    ignored.add(button)
                    continue
                # Grey means the claim was taken, with its popup missed.
                shown = REWARD
            task.wait_any({page})
            if shown == REWARD:
                claimed = True
            else:
                refused.add(button)
                task.log_info(f"{name}: inventory full, left unclaimed")
        if not pressed:
            break
    return Claims(claimed, bool(refused))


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
            task.log_info(f"{self.name}: nothing to claim")
            return Result.SKIPPED
        task.go(self.page)
        if not press_lit(task, self.page, self.buttons, self.name).claimed:
            return Result.SKIPPED
        task.log_info(f"{self.name}: claimed the rewards")
        return Result.DONE


class MailPart(ClaimPart):
    """Claim everything in the mailbox."""

    name = "Mail"
    description = "Claims everything in the Mailbox."
    info = "Runs after the Cafe by default, since AP over the limit is sent to the Mailbox."
    page = "mailbox"
    buttons = (MAIL_CLAIM_ALL,)


class TasksPart(ClaimPart):
    """Claim finished tasks, then the daily completion reward."""

    name = "Tasks"
    description = "Claims the finished tasks, then the daily completion reward."
    info = "Runs last by default, so what the other parts finish counts toward it."
    page = "tasks"
    buttons = (TASKS_CLAIM_ALL, TASKS_COMPLETE)
