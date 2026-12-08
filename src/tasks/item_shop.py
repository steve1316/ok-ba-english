"""The Shop part: buy the player's picks on the Normal and Tactical Challenge tabs, then refresh Tactical Challenge and buy again.

Both tabs sell fixed cards in a fixed order, kept here as tables. A bought card moves to the end of the list, so a card is matched by its
printed name and count, never by position, and an unknown card is left unmatched instead of bought. Nothing is bought unless the bar counts
the ticked cards and the dialog's total is their summed price.
"""

import re
from typing import Any
from typing import NamedTuple

from src.tasks.BaseBATask import number
from src.tasks.pages import REWARD
from src.tasks.pages import SHOP
from src.tasks.pages import SHOP_BUY
from src.tasks.pages import SHOP_NO_REFRESH
from src.tasks.pages import SHOP_REFRESH
from src.tasks.parts import COUNT_OPTIONS
from src.tasks.parts import OFF
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.parts import off_as_zero
from src.tasks.sweep import press_until

# The grid's reading box, in frame fractions. Its top edge is where a scrolled row's names start to be cut off.
GRID_BOX = (0.49, 0.18, 0.95, 0.85)
# Each grid column's centre, as a fraction of frame width.
COLUMNS = (0.545, 0.662, 0.780, 0.898)
# How far above a card's Purchase label its name lines sit, as fractions of frame height: from, to.
NAME_SPAN = (0.30, 0.22)
# How far above the Purchase label the first name line starts. A card whose names start above `GRID_BOX` is half hidden and is not read.
NAME_REACH = 0.28
# How far above the Purchase label the count badge ("x5") sits: from, to.
COUNT_SPAN = (0.13, 0.07)
# The checkbox's offset from a card's column centre and Purchase label, in frame fractions.
CHECKBOX_OFFSET = (-0.039, -0.204)
# Where a card's button brightness is read: this far left of the column centre, beside the label's white letters.
BUTTON_SAMPLE_DX = 0.045
# Button brightness (HSV value) at or under which the card is sold out. Lit reads 238-255, sold out ~175.
SOLD_OUT_BRIGHTNESS = 215
# A count badge as OCR reads it, such as "x5", "x5000" or "x25K".
COUNT = re.compile(r"^x[\d,.k]+$", re.IGNORECASE)
# The text on every card's button.
PURCHASE_LABEL = "Purchase"
# Grid scrolls before the tick pass gives up on a pick it has not reached. Six one-row scrolls pass the Normal tab's last row.
MAX_SCROLLS = 6
# The tab list's entries, in frame fractions. Tactical Challenge shows only once the list is dragged up by `TAB_SCROLL`.
NORMAL_TAB = (0.08, 0.19)
TC_TAB = (0.10, 0.40)
TAB_SCROLL = ((0.12, 0.72), (0.12, 0.30))
# A drag that scrolls the grid down about one row.
ROW_SCROLL = ((0.72, 0.80), (0.72, 0.45))
# The bottom bar: its "N product(s) currently selected" line, and its buttons.
BAR_BOX = (0.485, 0.88, 0.75, 0.97)
BAR_COUNT = re.compile(r"(\d+) product")
PURCHASE_SELECTED = (0.909, 0.92)
CANCEL_SELECTION = (0.795, 0.92)
# The purchase dialog: what the player owns, what the ticked cards cost, and its buttons.
OWNED_BOX = (0.33, 0.64, 0.49, 0.70)
TOTAL_COST_BOX = (0.60, 0.64, 0.82, 0.70)
# The purchase dialog's first row of item names. A wider box loses a name line at 1280x720.
DIALOG_NAMES_BOX = (0.15, 0.29, 0.85, 0.37)
# How far apart in frame width two lines can sit and still be one name.
NAME_LINE_DX = 0.06
BUY_CONFIRM = (0.599, 0.792)
BUY_CANCEL = (0.403, 0.794)
# The refresh button, and its dialog: the "N/M Refresh Available" line, the cost, and the buttons.
REFRESH = (0.92, 0.918)
REFRESHES_BOX = (0.40, 0.44, 0.60, 0.50)
REFRESHES = re.compile(r"(\d+)/(\d+)")
REFRESH_COST_BOX = (0.50, 0.52, 0.65, 0.58)
REFRESH_CONFIRM = (0.598, 0.668)
REFRESH_CANCEL = (0.402, 0.668)
# Confirm on the "Cannot refresh anymore." Notice.
NO_REFRESH_CONFIRM = (0.499, 0.70)
# The Tactical Challenge coins the player holds, top right. It still reads with the refresh dialog up.
COINS_BOX = (0.55, 0.09, 0.70, 0.15)


class Item(NamedTuple):
    """One card the Shop sells, in its fixed slot."""

    # The name as the card prints it.
    name: str
    # The count badge as the card prints it, such as "x5". Not `count`, which would hide the tuple method.
    amount: str
    # The price in the tab's currency: credits on Normal, coins on Tactical Challenge.
    price: int
    # The grid row, from 0 at the top.
    row: int
    # The grid column, from 0 on the left.
    column: int

    @property
    def option(self) -> str:
        """Name the item in the settings picker, with its count, since some items are sold at two counts.

        Returns:
            The name and count, such as "Lesser Enhancement Stone x5".
        """
        return f"{self.name} {self.amount}"


class Card(NamedTuple):
    """One card read off the current frame."""

    # The grid column, an index into `COLUMNS`.
    column: int
    # The centre height of the card's Purchase label, as a fraction of frame height.
    purchase_y: float
    # The name lines OCR read, joined by spaces.
    name: str
    # The count badge OCR read, or "" when none was read.
    amount: str
    # True when the Purchase button is lit. False means sold out.
    lit: bool


def table(rows: list[list[tuple[str, str, int]]]) -> list[Item]:
    """Turn a tab's rows of `(name, amount, price)` into items, numbering rows and columns from the top left.

    Args:
        rows: The tab's cards, row by row, as captured.

    Returns:
        The items in slot order.
    """
    return [Item(name, amount, price, row, column) for row, cards in enumerate(rows) for column, (name, amount, price) in enumerate(cards)]


# The Normal tab, paid in credits.
NORMAL_ITEMS = table([
    [("Novice Activity Report", "x5", 12500), ("Normal Activity Report", "x5", 125000), ("Advanced Activity Report", "x3", 300000),
     ("Superior Activity Report", "x1", 500000)],
    [("Lesser Enhancement Stone", "x5", 10000), ("Normal Enhancement Stone", "x5", 40000), ("Advanced Enhancement Stone", "x3", 96000),
     ("Superior Enhancement Stone", "x1", 128000)],
    [("Lesser Enhancement Stone", "x10", 20000), ("Normal Enhancement Stone", "x10", 80000), ("Advanced Enhancement Stone", "x6", 192000),
     ("Superior Enhancement Stone", "x2", 256000)],
    [("Enhancement Stone Bundle A", "x1", 110000), ("Enhancement Stone Bundle B", "x1", 240000), ("Enhancement Stone Bundle C", "x1", 384000),
     ("Enhancement Stone Bundle D", "x1", 496000)],
    [("Mandrake Seed", "x1", 8000), ("Aether Dust", "x1", 8000), ("Broken Nimrud Lens", "x1", 25000), ("Damaged Rohonc Codex", "x1", 25000)],
    [("Phaistos Disc Piece", "x1", 8000), ("Aether Dust", "x1", 8000), ("Mandrake Sprout", "x1", 25000), ("Aether Piece", "x1", 25000)],
])
# The Tactical Challenge tab, paid in coins.
TC_ITEMS = table([
    [("Lesser Energy Drink (30 AP)", "x1", 15), ("Normal Energy Drink (60 AP)", "x1", 30), ("Miyu's Eleph", "x5", 50), ("Miyako's Eleph", "x5", 50)],
    [("Shizuko's Eleph", "x5", 50), ("Mashiro's Eleph", "x5", 50), ("Saya's Eleph", "x5", 50), ("Fuuka's Eleph", "x5", 50)],
    [("Utaha's Eleph", "x5", 50), ("Novice Activity Report", "x10", 5), ("Normal Activity Report", "x5", 25), ("Advanced Activity Report", "x3", 60)],
    [("Superior Activity Report", "x1", 100), ("Credits", "x5000", 4), ("Credits", "x25K", 20), ("Credits", "x75K", 60)],
    [("Credits", "x125K", 100)],
])


def same(a: str, b: str) -> bool:
    """Compare two printed names or counts the way OCR reads them, ignoring case, spaces and commas.

    Args:
        a: A name or count from OCR or an item table.
        b: The other one.

    Returns:
        True when they match, such as "Drink(30 AP)" and "Drink (30 AP)".
    """
    def key(text: str) -> str:
        """Drop what OCR reads unevenly.

        Args:
            text: The name or count.

        Returns:
            The text lowercased, without spaces or commas.
        """
        return text.lower().replace(" ", "").replace(",", "")

    return key(a) == key(b)


def nearest_column(x: float) -> int:
    """Name the grid column a point falls in.

    Args:
        x: A text's centre, as a fraction of frame width.

    Returns:
        The index into `COLUMNS` of the nearest column centre.
    """
    return min(range(len(COLUMNS)), key=lambda column: abs(COLUMNS[column] - x))


def read_cards(task: Any) -> list[Card]:
    """Read every card on the grid whose name is in full view, with one OCR of `GRID_BOX`.

    Args:
        task: The running `BaseBATask`, on the Shop.

    Returns:
        The cards, top row first.
    """
    height, width = task.frame.shape[:2]
    texts = [(text.name, nearest_column((text.x + text.width / 2) / width), (text.y + text.height / 2) / height) for text in task.read_boxes(GRID_BOX)]
    cards = []
    for label, column, purchase_y in texts:
        if label != PURCHASE_LABEL or purchase_y - NAME_REACH < GRID_BOX[1]:
            continue
        here = sorted((y, name) for name, at, y in texts if at == column)
        name = " ".join(name for y, name in here if purchase_y - NAME_SPAN[0] <= y <= purchase_y - NAME_SPAN[1])
        amount = next((name for y, name in here if purchase_y - COUNT_SPAN[0] <= y <= purchase_y - COUNT_SPAN[1] and COUNT.match(name)), "")
        brightness = float(task.hsv_patch(COLUMNS[column] - BUTTON_SAMPLE_DX, purchase_y, 2)[..., 2].mean())
        cards.append(Card(column, purchase_y, name, amount, brightness > SOLD_OUT_BRIGHTNESS))
    return sorted(cards, key=lambda card: (card.purchase_y, card.column))


def place(cards: list[Card], items: list[Item]) -> list[tuple[Card, Item]]:
    """Name each card on screen by the table item with its printed name and count, wherever on the grid it sits.

    A bought card moves to the end of the list and the cards after it shift up, so a card's grid position does not name it.

    Args:
        cards: The cards from `read_cards`.
        items: The tab's table, `NORMAL_ITEMS` or `TC_ITEMS`.

    Returns:
        Each card the table knows, with its item. A name that fits two items takes the one listed closest to its nearest sure neighbor.
    """
    matches = [[i for i, item in enumerate(items) if same(card.name, item.name) and (not card.amount or same(card.amount, item.amount))] for card in cards]
    sure = {at: found[0] for at, found in enumerate(matches) if len(found) == 1}
    placed = []
    for at, (card, found) in enumerate(zip(cards, matches)):
        if not found:
            continue
        near = sure[min(sure, key=lambda other: abs(other - at))] if sure else 0
        placed.append((card, items[min(found, key=lambda i: abs(i - near))]))
    return placed


def checkbox(card: Card) -> tuple[float, float]:
    """Find a card's checkbox, top left of its picture.

    Args:
        card: A card from `read_cards`.

    Returns:
        The checkbox centre in frame fractions.
    """
    return COLUMNS[card.column] + CHECKBOX_OFFSET[0], card.purchase_y + CHECKBOX_OFFSET[1]


def dialog_names(task: Any) -> list[str]:
    """Read the item names the purchase dialog shows, joining each name's lines from the top down.

    Args:
        task: The running `BaseBATask`, on the purchase dialog.

    Returns:
        Each name as one string, such as "Lesser Energy Drink (30 AP)".
    """
    frame_width = task.frame.shape[1]
    names: list[list[Any]] = []
    for text in sorted(task.read_boxes(DIALOG_NAMES_BOX), key=lambda text: text.y):
        x = (text.x + text.width / 2) / frame_width
        name = next((lines for lines in names if abs(lines[0] - x) < NAME_LINE_DX), None)
        if name:
            name.append(text.name)
        else:
            names.append([x, text.name])
    return [" ".join(lines[1:]) for lines in names]


def settle(task: Any):
    """Wait on a fresh frame until the Shop holds, after an input that changes the grid or the bar.

    Args:
        task: The running `BaseBATask`, on the Shop.
    """
    task.next_frame()
    task.wait_any({SHOP})


def bar_counts(bar: str, ticked: int) -> bool:
    """Say whether the selection bar agrees with the number of cards ticked.

    OCR drops a lone "1", so a bar with no number is accepted for a single tick. The purchase dialog's total and names are still checked.

    Args:
        bar: The text read in `BAR_BOX`.
        ticked: How many cards were ticked.

    Returns:
        True when the bar's number matches.
    """
    selected = BAR_COUNT.search(bar)
    if selected:
        return int(selected.group(1)) == ticked
    return ticked == 1 and bar.startswith("product")


def refreshes_to_use(available: int, total: int, wanted: int) -> int:
    """Count the refreshes still to use today, counting the ones already spent against the setting.

    Args:
        available: Refreshes left today, from the refresh dialog's "N/M".
        total: Refreshes a day, from the same line.
        wanted: The "Tactical Challenge Refreshes" setting.

    Returns:
        How many more refreshes to use, never more than are left.
    """
    return max(0, min(available, wanted - (total - available)))


def tick_picks(task: Any, items: list[Item], picks: list[str]) -> set[tuple[int, int]]:
    """Tick every lit card that is picked, scrolling down the grid until a card listed after the last pick shows.

    A pick that has not shown by then was bought earlier and moved to the end of the list.

    Args:
        task: The running `BaseBATask`, on the Shop tab that sells `items`.
        items: The tab's table, `NORMAL_ITEMS` or `TC_ITEMS`.
        picks: The tab's setting, as `Item.option` names.

    Returns:
        The table `(row, column)` slots ticked. A sold-out or already bought pick, or one not reached in `MAX_SCROLLS`, is left out.
    """
    wanted = {(item.row, item.column): item for item in items if item.option in picks}
    # Slots already sold out, so each is logged once.
    ticked, passed = set(), set()
    if not wanted:
        return ticked
    deepest = max(wanted)
    for scrolls in range(MAX_SCROLLS + 1):
        placed = place(read_cards(task), items)
        for card, item in placed:
            slot = (item.row, item.column)
            if slot not in wanted or slot in ticked or slot in passed:
                continue
            if card.lit:
                ticked.add(slot)
                # A tick right on the heels of the last one is dropped, so the bar has to count each. A tick is a toggle, so it is never pressed twice.
                press_until(task, checkbox(card), lambda: bar_counts(" ".join(task.read_texts(BAR_BOX)), len(ticked)), SHOP, retry_if=lambda: False)
            else:
                passed.add(slot)
                task.log_info(f"Shop: {item.option} is sold out")
        past = any((item.row, item.column) > deepest for _, item in placed)
        if past or len(ticked | passed) == len(wanted) or scrolls == MAX_SCROLLS:
            break
        task.scroll_list(*ROW_SCROLL)
        settle(task)
    for slot in sorted(set(wanted) - ticked - passed):
        task.log_info(f"Shop: {wanted[slot].option} is not in its spot, already bought")
    return ticked


def buy_tab(task: Any, items: list[Item], picks: list[str]) -> bool:
    """Tick the picks on the current tab and buy them in one purchase, once the bar and the dialog agree on what was ticked.

    Args:
        task: The running `BaseBATask`, on the Shop tab that sells `items`.
        items: The tab's table, `NORMAL_ITEMS` or `TC_ITEMS`.
        picks: The tab's setting, as `Item.option` names.

    Returns:
        True when something was bought. False when no pick could be ticked, or the player owns too little to pay.

    Raises:
        RuntimeError: The bar's count, or the dialog's total, items or what the player owns did not read right. The ticks or the
            dialog were cancelled, so nothing was bought.
    """
    task.step("Shop: picking items")
    ticked = tick_picks(task, items, picks)
    if not ticked:
        return False
    settle(task)
    if not bar_counts(" ".join(task.read_texts(BAR_BOX)), len(ticked)):
        task.click_relative(*CANCEL_SELECTION)
        raise RuntimeError(f"Shop bar does not count the {len(ticked)} ticked, left unbought")
    task.click_through(PURCHASE_SELECTED, SHOP, {SHOP_BUY})
    bought = [item for item in items if (item.row, item.column) in ticked]
    price = sum(item.price for item in bought)
    cost, owned = number(task.read_texts(TOTAL_COST_BOX)), number(task.read_texts(OWNED_BOX))
    task.step(f"Shop: the purchase reads a cost of {cost} with {owned} owned")
    names = dialog_names(task)
    stray = [name for name in names if not any(same(name, item.name) for item in bought)]
    if cost != price or owned is None or not names or stray:
        task.click_through(BUY_CANCEL, SHOP_BUY, {SHOP})
        raise RuntimeError(f"Shop purchase reads cost {cost}, owned {owned} and items {names} for a price of {price}, cancelled")
    if owned < cost:
        task.click_through(BUY_CANCEL, SHOP_BUY, {SHOP})
        task.log_info(f"Shop: {owned} owned does not cover the {cost} total, left unbought")
        return False
    task.click_through(BUY_CONFIRM, SHOP_BUY, {REWARD})
    task.wait_any({SHOP})
    names = [item.option for item in bought]
    listed = task.tally_joined("Bought", *names)
    task.tally("Bought", listed, f"{len(listed.split(', '))} item(s) bought")
    task.step(f"Shop: bought {', '.join(names)}")
    return True


def refresh_tc(task: Any, picks: list[str], wanted: int) -> bool:
    """Refresh the Tactical Challenge tab and buy the picks again, until today's refreshes reach the setting or coins run short.

    Args:
        task: The running `BaseBATask`, on the Tactical Challenge tab.
        picks: The "Tactical Challenge Items" setting.
        wanted: The "Tactical Challenge Refreshes" setting as a number, 0 for none.

    Returns:
        True when anything was bought after a refresh.

    Raises:
        RuntimeError: The refresh dialog's count, its cost or the coins did not read. The dialog was cancelled.
    """
    bought = False
    refreshed = 0
    while wanted:
        if task.click_through(REFRESH, SHOP, {SHOP_REFRESH, SHOP_NO_REFRESH}) == SHOP_NO_REFRESH:
            task.click_through(NO_REFRESH_CONFIRM, SHOP_NO_REFRESH, {SHOP})
            task.log_info("Shop: no refreshes left today")
            break
        left = REFRESHES.search(" ".join(task.read_texts(REFRESHES_BOX)))
        cost, coins = number(task.read_texts(REFRESH_COST_BOX)), number(task.read_texts(COINS_BOX))
        task.step(f"Shop: the refresh reads a cost of {cost} with {coins} coins")
        if not left or cost is None or coins is None:
            task.click_through(REFRESH_CANCEL, SHOP_REFRESH, {SHOP})
            raise RuntimeError(f"Shop refresh reads {left and left.group(0)} left, cost {cost} and coins {coins}, cancelled")
        available, total = int(left.group(1)), int(left.group(2))
        if coins < cost:
            task.log_info(f"Shop: {coins} coins do not cover a {cost} refresh")
        if coins < cost or not refreshes_to_use(available, total, wanted):
            task.click_through(REFRESH_CANCEL, SHOP_REFRESH, {SHOP})
            break
        task.click_through(REFRESH_CONFIRM, SHOP_REFRESH, {SHOP})
        refreshed += 1
        task.tally("Refreshes", refreshed, f"{refreshed} refresh(es)")
        task.step(f"Shop: refreshed {refreshed} time(s)")
        bought = buy_tab(task, TC_ITEMS, picks) or bought
        # The refresh just used counts too, so the last one wanted ends here instead of opening the dialog only to cancel it.
        if not refreshes_to_use(available - 1, total, wanted):
            break
    return bought


class ShopPart(Part):
    """Buy the picked items on the Shop's Normal and Tactical Challenge tabs."""

    name = "Shop"
    counts = ("Bought", "Refreshes")
    description = "Buys the items you pick on the Shop's Normal and Tactical Challenge tabs."
    info = "Only the picks you set are bought. A sold-out pick is skipped, and nothing is bought if the total does not add up."
    settings = (
        Setting("Normal Items", [], "Items to buy with credits on the Normal tab.", "Each pick is bought once a day while it is in stock.",
                {"options_available": list(dict.fromkeys(item.option for item in NORMAL_ITEMS))}),
        Setting("Tactical Challenge Items", ["Lesser Energy Drink (30 AP) x1", "Normal Energy Drink (60 AP) x1"],
                "Items to buy with Tactical Challenge coins.", "Each pick is bought once per restock while it is in stock.",
                {"options_available": [item.option for item in TC_ITEMS]}),
        Setting("Tactical Challenge Refreshes", OFF, "Restocks the Tactical Challenge tab this many times a day and buys the picks again.",
                "Each refresh costs Tactical Challenge coins. The Normal tab is never refreshed, since it costs Pyroxenes.",
                {"type": "drop_down", "options": COUNT_OPTIONS}, needs="Tactical Challenge Items"),
    )

    def can_start_here(self, task) -> bool:
        """Start on the Shop without going back to the lobby.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            True when the Shop is already up.
        """
        return task.current_page({SHOP}) == SHOP

    def run(self, task) -> Result:
        """Buy the Normal picks, then the Tactical Challenge picks, refreshing that tab and buying again as the setting asks.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when anything was bought. SKIPPED when nothing is picked, or every pick was sold out.

        Raises:
            RuntimeError: A purchase or refresh did not read right and was cancelled. A Normal tab failure is raised only after the
                Tactical Challenge tab has been tried.
        """
        config = task.part_config()
        normal, tc = config["Normal Items"], config["Tactical Challenge Items"]
        if not normal and not tc:
            task.log_info("Shop: nothing picked")
            return Result.SKIPPED
        task.go(SHOP)
        bought, failed = False, None
        if normal:
            task.click_relative(*NORMAL_TAB)
            settle(task)
            try:
                bought = buy_tab(task, NORMAL_ITEMS, normal)
            except RuntimeError as error:
                task.log_info(f"Shop: Normal tab {error}")
                failed = error
        if tc:
            task.scroll_list(*TAB_SCROLL)
            task.click_relative(*TC_TAB)
            settle(task)
            bought = buy_tab(task, TC_ITEMS, tc) or bought
            bought = refresh_tc(task, tc, off_as_zero(config["Tactical Challenge Refreshes"])) or bought
        if failed:
            raise failed
        return Result.DONE if bought else Result.SKIPPED
