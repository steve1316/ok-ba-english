"""The Cafe parts: claim the Earnings and invite the lowest-ranked student.

Adapted from BAAH's `CollectPower` and `InviteStudent` (MIT). BAAH invites a fixed row. Here the invite dialog is read before it is
confirmed, so anything but a plain invite of that student is left unconfirmed.
"""

import re

from src.tasks.BaseBATask import RETRY_AFTER
from src.tasks.pages import CAFE_1
from src.tasks.pages import CAFE_2
from src.tasks.pages import DIALOGS
from src.tasks.pages import EARNINGS_PANEL
from src.tasks.pages import FULL
from src.tasks.pages import INVITE
from src.tasks.pages import LOBBY
from src.tasks.pages import MOMOTALK
from src.tasks.pages import OVERFLOW
from src.tasks.pages import REWARD
from src.tasks.pages import SORT
from src.tasks.parts import Part
from src.tasks.parts import Result

# Seconds a Cafe may take to load, from the lobby or from the other Cafe. Its "Tip!" screen is not a known loading screen.
CAFE_LOAD = 30
# The lobby's Cafe button. It opens whichever Cafe was open last.
CAFE_ENTRY = (0.078, 0.945)
# "Move to Cafe No. N", top left.
MOVE = (0.108, 0.141)
# The free Invitation ticket, and the label above it: "Available for Use", or a cooldown timer. "Bonus Invitation" beside it is paid.
INVITATION = (0.692, 0.905)
INVITATION_LABEL = (0.64, 0.80, 0.75, 0.86)
# The MomoTalk list's sort field, which opens the Sort panel, and the arrow that flips the order.
SORT_FIELD = (0.568, 0.211)
SORT_FIELD_BOX = (0.52, 0.19, 0.62, 0.235)
ARROW = (0.648, 0.211)
ARROW_BOX = (0.63, 0.18, 0.68, 0.24)
# What OCR reads off the arrow while the list runs lowest first: an up arrow.
UP = "\u2191"
# The Sort panel's Relationship Rank choice and its Confirm.
RELATIONSHIP = (0.414, 0.443)
SORT_CONFIRM = (0.498, 0.547)
# Each list row's Invite button sits at `INVITE_X`, the first at `FIRST_ROW` and each next one `ROW_GAP` lower. Five show unscrolled.
INVITE_X = 0.602
FIRST_ROW = 0.304
ROW_GAP = 0.109
ROWS = 5
# A row's Cafe tag, name and rank, left of its Invite button: an x range past the pin star, and the reach above and below the button.
ROW_X = (0.335, 0.53)
ROW_UP = 0.045
ROW_DOWN = 0.055
# The invite confirm dialog, read whole before it is confirmed.
DIALOG_BOX = (0.2, 0.15, 0.8, 0.88)
# Words that mean the dialog is not a plain free invite. Pyroxene or Purchase would spend currency.
REFUSE = ("pyroxene", "purchase", "already")
# A row's "No. 2" tag, on a student who is in that Cafe now.
TAG = re.compile(r"^No\.? ?\d$")
# The invite flow's dialogs, closed with Esc on the way out.
LIST_DIALOGS = {SORT, INVITE, MOMOTALK}
# The "Cafe Earnings N %" button, bottom right, and the box its fill reads in. One panel claims both Cafes.
EARNINGS = (0.915, 0.92)
EARNINGS_BOX = (0.84, 0.88, 0.99, 0.97)
PERCENT = re.compile(r"(\d+(?:\.\d+)?) ?%")
# The panel's Claim, yellow while there is something to claim and grey after, and its X.
CLAIM = (0.5, 0.73)
PANEL_X = (0.767, 0.205)
# The mailbox notice's Confirm. The AP is in the mailbox already.
OVERFLOW_CONFIRM = (0.5, 0.70)


def enter_cafe(task) -> str:
    """Open a Cafe from the lobby, or stay in the one on screen.

    Args:
        task: The running `DailyRunTask`.

    Returns:
        The Cafe that showed, `CAFE_1` or `CAFE_2`.
    """
    return task.current_page({CAFE_1, CAFE_2}) or task.click_through(CAFE_ENTRY, LOBBY, {CAFE_1, CAFE_2}, CAFE_LOAD)


class CafePart(Part):
    """A part that runs in the Cafes, so it can start in either one without the trip to the lobby."""

    def can_start_here(self, task) -> bool:
        """Start in either Cafe without going back to the lobby.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True when a Cafe is already up.
        """
        return task.current_page({CAFE_1, CAFE_2}) is not None


def visit_both(task, visit) -> list:
    """Run a visit in the Cafe that opens, then move to the other Cafe and run it there.

    Args:
        task: The running `DailyRunTask`.
        visit: A part's per-Cafe step, called with the task and the Cafe on screen.

    Returns:
        What `visit` returned in each Cafe, in the order visited.
    """
    here = enter_cafe(task)
    there = CAFE_2 if here == CAFE_1 else CAFE_1
    first = visit(task, here)
    task.click_through(MOVE, here, {there}, CAFE_LOAD)
    return [first, visit(task, there)]


def invitation_ready(task) -> bool:
    """Say whether the Cafe on screen has its free Invitation ready.

    Args:
        task: The running task, showing a Cafe.

    Returns:
        True when the label above the ticket reads "Available for Use" rather than a cooldown timer.
    """
    return any("Available" in text for text in task.read_texts(INVITATION_LABEL))


def sorted_by_rank(task) -> bool:
    """Say whether the open MomoTalk list is sorted by Relationship Rank, either way round.

    Args:
        task: The running task, showing the MomoTalk list.

    Returns:
        True when the sort field reads Relationship Rank.
    """
    return "Relationship Rank" in " ".join(task.read_texts(SORT_FIELD_BOX))


def arrow_up(task) -> bool:
    """Say whether the open MomoTalk list runs lowest first.

    Args:
        task: The running task, showing the MomoTalk list.

    Returns:
        True when the sort arrow points up.
    """
    return UP in "".join(task.read_texts(ARROW_BOX))


def free_rows(task) -> list[tuple[int, str]]:
    """List the visible rows whose student is in no Cafe, with each one's name.

    Args:
        task: The running task, showing the MomoTalk list.

    Returns:
        `(row, name)` pairs, top to bottom, with `row` counting from 0.
    """
    rows = []
    for row in range(ROWS):
        y = FIRST_ROW + row * ROW_GAP
        texts = task.read_texts((ROW_X[0], y - ROW_UP, ROW_X[1], y + ROW_DOWN))
        names = [text for text in texts if not text.isdigit()]
        if names and not any(TAG.match(text) for text in texts):
            rows.append((row, names[0]))
    return rows


def invite_allowed(body: str, name: str) -> bool:
    """Say whether a confirm dialog is a plain invite of one student, which is safe to confirm.

    Args:
        body: Every text OCR read in the dialog, joined, from `DIALOG_BOX`.
        name: The student the tapped row named, from `free_rows`.

    Returns:
        True when the dialog speaks of inviting that student and names no cost and no Cafe they are already in.
    """
    text = body.lower().replace(" ", "")
    return "invit" in text and name.lower().replace(" ", "") in text and not any(word in text for word in REFUSE)


def close_list(task, cafe: str):
    """Close the invite flow's dialogs with Esc, one at a time, until the Cafe shows.

    Args:
        task: The running task.
        cafe: The Cafe under the dialogs, `CAFE_1` or `CAFE_2`.
    """
    for _ in range(len(LIST_DIALOGS)):
        if task.current_page(LIST_DIALOGS) is None:
            return
        task.send_key("esc")
        task.wait_any({cafe, *LIST_DIALOGS}, hold=RETRY_AFTER)


class CafeEarningsPart(CafePart):
    """Claim the Credits and AP both Cafes have earned, from the one panel."""

    name = "Cafe Earnings"

    def run(self, task) -> Result:
        """Open the Earnings panel unless it reads empty, claim if Claim is lit, and close the panel.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when the earnings were claimed. SKIPPED when there was nothing to claim.

        Raises:
            RuntimeError: Claim was still lit after the claim.
        """
        cafe = enter_cafe(task)
        fill = PERCENT.search(" ".join(task.read_texts(EARNINGS_BOX)))
        if fill and float(fill.group(1)) == 0:
            return Result.SKIPPED
        task.click_through(EARNINGS, cafe, {EARNINGS_PANEL})
        claimed = False
        if task.button_lit(*CLAIM):
            # AP already at its limit refuses the claim, and confirming that closes the panel. AP that would pass the limit is
            # claimed, and a notice after the reward says it went to the mailbox.
            claimed = task.click_through(CLAIM, EARNINGS_PANEL, {REWARD, FULL}) == REWARD
            page = task.wait_any({EARNINGS_PANEL, cafe, OVERFLOW}, hold=RETRY_AFTER)
            if page == OVERFLOW:
                page = task.click_through(OVERFLOW_CONFIRM, OVERFLOW, {EARNINGS_PANEL, cafe})
            if page == EARNINGS_PANEL and task.button_lit(*CLAIM):
                raise RuntimeError(f"{self.name}: Claim is still lit after the claim")
            if not claimed:
                task.log_info(f"{self.name}: AP is at its limit, left unclaimed")
        if task.current_page({EARNINGS_PANEL}):
            task.click_through(PANEL_X, EARNINGS_PANEL, {cafe})
        return Result.DONE if claimed else Result.SKIPPED


class CafeInvitePart(CafePart):
    """Invite the lowest-ranked free student in each Cafe whose Invitation is ready."""

    name = "Cafe Invite"

    def run(self, task) -> Result:
        """Invite in the Cafe that opens, then move to the other one and invite there.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when either Cafe invited a student. SKIPPED when both Invitations were on cooldown.

        Raises:
            RuntimeError: An invite was left unconfirmed, as `invite_in` says.
        """
        return Result.DONE if any(visit_both(task, self.invite_in)) else Result.SKIPPED

    def invite_in(self, task, cafe: str) -> bool:
        """Spend this Cafe's Invitation on the first free student of the list, sorted lowest rank first.

        Args:
            task: The running `DailyRunTask`, showing `cafe`.
            cafe: The Cafe on screen, `CAFE_1` or `CAFE_2`.

        Returns:
            True when a student was invited. False when the Invitation is on cooldown.

        Raises:
            RuntimeError: The list would not sort, every visible student is in a Cafe, the dialog was not a plain invite, or the
                invite did not take. The list is closed first.
        """
        if not invitation_ready(task):
            return False
        task.click_through(INVITATION, cafe, {MOMOTALK})
        try:
            self.sort_list(task)
            rows = free_rows(task)
            if not rows:
                raise RuntimeError(f"{self.name}: every listed student is in a Cafe already")
            row, student = rows[0]
            task.click_through((INVITE_X, FIRST_ROW + row * ROW_GAP), MOMOTALK, {INVITE})
            body = " ".join(task.read_texts(DIALOG_BOX))
            if not invite_allowed(body, student):
                raise RuntimeError(f"{self.name}: left unconfirmed, the dialog read {body!r}")
            # Space confirms on the Steam client only, so Confirm is clicked where it reads.
            confirm = task.find_probe(DIALOGS[INVITE])
            if confirm is None:
                raise RuntimeError(f"{self.name}: left unconfirmed, Confirm did not read")
            task.click_through(confirm, INVITE, {cafe, MOMOTALK})
        finally:
            close_list(task, cafe)
        if invitation_ready(task):
            raise RuntimeError(f"{self.name}: the invite of {student} did not take")
        task.log_info(f"{self.name}: invited {student}")
        return True

    def sort_list(self, task):
        """Sort the open MomoTalk list by Relationship Rank, lowest first, touching only what is not set already.

        Args:
            task: The running `DailyRunTask`, showing the MomoTalk list.

        Raises:
            RuntimeError: The list still did not read as sorted afterwards.
        """
        if not sorted_by_rank(task):
            # The panel slides in and takes a moment to register a choice. A tap on either too soon is lost.
            task.click_through(SORT_FIELD, MOMOTALK, {SORT})
            task.wait_any({SORT}, hold=RETRY_AFTER)
            task.click_relative(*RELATIONSHIP)
            task.wait_any({SORT}, hold=RETRY_AFTER)
            task.click_through(SORT_CONFIRM, SORT, {MOMOTALK})
            if not sorted_by_rank(task):
                raise RuntimeError(f"{self.name}: the list would not sort by Relationship Rank")
        if not arrow_up(task):
            task.click_relative(*ARROW)
            task.wait_any({MOMOTALK}, hold=RETRY_AFTER)
            if not arrow_up(task):
                raise RuntimeError(f"{self.name}: the list would not sort lowest first")

