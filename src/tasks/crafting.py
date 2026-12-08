"""The Crafting part: claim finished crafts, then start a craft in every empty slot with Keystones or Keystone Pieces.

Each craft goes up to the player's node setting, or as deep as the Keystones and Pieces read on Node 1 can pay for. Every ring is filled
with Auto Fill and checked before Unlock, because any other material is off-limits. Each node's five sub-nodes are clicked in turn and
the best one is picked by the player's fixed priority list, read from the sub-node's name and description.
"""

import re
import time
from typing import Any

from src.tasks.BaseBATask import RETRY_AFTER
from src.tasks.pages import BACK
from src.tasks.pages import CRAFT_LIST
from src.tasks.pages import CRAFT_MAP
from src.tasks.pages import CRAFT_MATERIALS
from src.tasks.pages import CRAFT_NOTICE
from src.tasks.pages import CRAFT_READY
from src.tasks.pages import ENTRY
from src.tasks.pages import FULL
from src.tasks.pages import LOBBY
from src.tasks.pages import REWARD
from src.tasks.parts import COUNT_OPTIONS
from src.tasks.parts import Part
from src.tasks.parts import Result
from src.tasks.parts import Setting
from src.tasks.parts import off_as_zero
from src.tasks.sweep import press_until

# The Crafting List's three slots, top to bottom.
SLOTS = ((0.745, 0.36), (0.745, 0.53), (0.745, 0.70))
# The slots' labels. An empty slot reads "Start Crafting" about 0.04 below its point, a running or done one does not.
SLOT_LABELS_BOX = (0.62, 0.33, 0.87, 0.80)
EMPTY_SLOT = re.compile(r"^Start Crafting")
# How far a label may sit from its slot's point, as a fraction of frame height. The slots are 0.17 apart.
SLOT_REACH = 0.08
# Claim All stays lit while crafts run, and then offers to finish them with tickets. So it is pressed only while a finished slot shows Receive.
CLAIM_ALL = (0.88, 0.86)
RECEIVE_BOX = (0.82, 0.31, 0.95, 0.75)
RECEIVE = re.compile(r"^Receive$")
# The materials screen's "Auto Fill On/Off" toggle, and the box it reads in, "Auto Fill" then "on" or "off".
AUTO_FILL = (0.70, 0.14)
AUTO_FILL_BOX = (0.62, 0.11, 0.78, 0.17)
# Node 1's two tiles. The Keystone is only taken while Pieces is found at `PIECES_TILE_1`, and Pieces is clicked wherever it is found.
KEYSTONE_TILE = (0.60, 0.27)
PIECES_TILE_1 = (0.705, 0.27)
# The "xN" owned counts on Node 1's tiles.
KEYSTONE_COUNT_BOX = (0.57, 0.29, 0.67, 0.34)
PIECES_COUNT_BOX = (0.67, 0.29, 0.77, 0.34)
OWNED = re.compile(r"[xX\u00d7]\s*([\d,]+)")
# The bottom-right button: Unlock No. N, Select Node or Start Crafting.
ACTION = (0.86, 0.918)
# A bare spot on the same button, left of its label, where `button_lit` tells lit Unlock from grey.
ACTION_FACE = (0.78, 0.918)
# Shown left of Start Crafting after Select Node, until Node 3.
ADD_ADDITIONAL = (0.64, 0.918)
# The start Notice's Confirm.
NOTICE_CONFIRM = (0.599, 0.696)
# Seconds for the synthesis animation after Confirm, until the Crafting List is back.
CRAFT_TIMEOUT = 30
# Each node's five sub-nodes, as (before the first click, after the view slides left), in click order.
SUB_NODES = (
    (((0.347, 0.77), (0.447, 0.735), (0.533, 0.657), (0.605, 0.54), (0.655, 0.385)),
     ((0.14, 0.77), (0.237, 0.735), (0.323, 0.657), (0.395, 0.54), (0.445, 0.385))),
    (((0.301, 0.282), (0.388, 0.372), (0.455, 0.5), (0.499, 0.653), (0.517, 0.832)),
     ((0.096, 0.282), (0.183, 0.372), (0.25, 0.5), (0.294, 0.653), (0.312, 0.832))),
    (((0.288, 0.775), (0.338, 0.62), (0.41, 0.502), (0.497, 0.423), (0.597, 0.39)),
     ((0.121, 0.775), (0.172, 0.62), (0.244, 0.502), (0.33, 0.423), (0.43, 0.39))),
)
# The materials grid's top row, where Pieces is searched, and the whole visible grid, where filled tiles are counted.
TOP_ROW_BOX = (0.54, 0.20, 1.0, 0.40)
GRID_BOX = (0.54, 0.18, 1.0, 0.75)
PIECES_TEMPLATES = ("keystone_piece", "keystone_piece_android")
# The red minus a filled tile shows. It sits this far from the tile's point, and a match within `BADGE_REACH` of there is that tile's.
FILLED_BADGE = "craft_minus"
BADGE_OFFSET = (0.038, -0.044)
BADGE_REACH = 0.03
# The sub-node panel's name and description, right of the node map.
PANEL_NAME_BOX = (0.56, 0.29, 1.0, 0.37)
PANEL_DESCRIPTION_BOX = (0.56, 0.47, 1.0, 0.60)
# Seconds a panel read waits for a new name after a click. Two sub-nodes of one node can share a name, so the wait has to end.
PANEL_TIMEOUT = 2
# Node 1 to 3's cost in Keystone Pieces. A Keystone pays Node 1 instead.
PIECE_COST = (10, 20, 50)
KEYSTONE_COST = 1
# The player's sub-node list by name, lower case, best first. Gifts, school nodes and furniture are known by their description instead.
RANKS = {
    "diamond": 1,
    "abundance": 2,
    "mystic": 3,
    "radiant": 6,
    "platinum": 7,
    "copper": 7,
    "shiny": 8,
    "brilliant": 9,
    "subtle": 10,
    "silver": 11,
    "gold": 12,
    "metal": 13,
    "weapon parts": 14,
}
# Description words that rank a sub-node, checked in this order. A gift for students is a gift.
KEYWORD_RANKS = (("gift", 4), ("students", 5), ("furniture", 15))
# The rank of a name the list does not know, such as a new node or an OCR misread.
UNKNOWN_RANK = 16


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# Pick rule and cost plan


def rank(name: str, description: str) -> int:
    """Rank a sub-node by the player's list, 1 best.

    Args:
        name: The sub-node's name, read from the panel.
        description: The sub-node's description, read from the panel.

    Returns:
        1 to 15 from the list, or `UNKNOWN_RANK` for a name it does not know.
    """
    text = description.lower()
    for word, value in KEYWORD_RANKS:
        if word in text:
            return value
    return RANKS.get(name.strip().lower(), UNKNOWN_RANK)


def best(offers: list[tuple[str, str]]) -> int:
    """Pick the best of a node's sub-nodes.

    Args:
        offers: Each sub-node's `(name, description)`, in click order.

    Returns:
        The index of the lowest rank. The first one clicked wins a tie.
    """
    ranks = [rank(name, description) for name, description in offers]
    return ranks.index(min(ranks))


def affordable(keystones: int, pieces: int, wanted: int) -> int:
    """Count the nodes a craft can pay for, in order, stopping at the first it cannot.

    Args:
        keystones: Keystones owned, read on Node 1's materials list.
        pieces: Keystone Pieces owned, read on the same list.
        wanted: The player's "Crafting Nodes" setting, 1 to 3.

    Returns:
        The number of nodes to buy, 0 to `wanted`.
    """
    nodes = 0
    for node, cost in enumerate(PIECE_COST[:wanted]):
        if node == 0 and keystones >= KEYSTONE_COST:
            nodes += 1
            continue
        if pieces < cost:
            break
        pieces -= cost
        nodes += 1
    return nodes


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# Screen readers


def empty_slots(task: Any) -> list[tuple[float, float]]:
    """Find the Crafting List's empty slots.

    Args:
        task: The running `BaseBATask`, on the Crafting List.

    Returns:
        The points from `SLOTS` whose label reads "Start Crafting", top to bottom.
    """
    labels = [task.box_centre(text)[1] for text in task.read_boxes(SLOT_LABELS_BOX) if EMPTY_SLOT.match(text.name)]
    return [slot for slot in SLOTS if any(abs(y - slot[1]) < SLOT_REACH for y in labels)]


def claim_finished(task: Any) -> bool:
    """Press Claim All when a slot shows Receive, clearing the reward.

    Args:
        task: The running `BaseBATask`, on the Crafting List.

    Returns:
        True when the press gave a reward. A claim refused for a full inventory does not count.

    Raises:
        RuntimeError: Claim All opened neither, such as its offer to finish crafts with tickets. Esc closed it unconfirmed.
    """
    if not any(RECEIVE.match(text) for text in task.read_texts(RECEIVE_BOX)):
        return False
    task.step("Crafting: claiming the finished crafts")
    try:
        shown = task.click_through(CLAIM_ALL, CRAFT_LIST, {REWARD, FULL})
    except TimeoutError as err:
        # Esc cancels a Notice and never confirms one.
        task.send_key("esc")
        raise RuntimeError("Claim All gave no reward, so whatever it opened was closed") from err
    task.wait_any({CRAFT_LIST})
    if shown == FULL:
        task.log_info("Crafting: inventory full, left unclaimed")
        return False
    return True


def owned_counts(task: Any) -> tuple[int, int]:
    """Read how many Keystones and Keystone Pieces the player owns, off Node 1's two tiles.

    Args:
        task: The running `BaseBATask`, on Node 1's materials screen.

    Returns:
        `(keystones, pieces)`. A Keystone count that does not read, such as a greyed "x0", is 0.

    Raises:
        RuntimeError: The Pieces count did not read.
    """
    keystones, pieces = (OWNED.search(" ".join(task.read_texts(box))) for box in (KEYSTONE_COUNT_BOX, PIECES_COUNT_BOX))
    if pieces is None:
        raise RuntimeError("Crafting: Keystone Pieces count not read")
    return int(keystones.group(1).replace(",", "")) if keystones else 0, int(pieces.group(1).replace(",", ""))


def near(point: tuple[float, float], spot: tuple[float, float]) -> bool:
    """Say whether a found point is the expected spot, within `BADGE_REACH` both ways.

    Args:
        point: A matched template's centre, in frame fractions.
        spot: Where it should be, in frame fractions.

    Returns:
        True when the two are close enough to be the same tile or badge.
    """
    return abs(point[0] - spot[0]) < BADGE_REACH and abs(point[1] - spot[1]) < BADGE_REACH


def seek_pieces(task: Any) -> tuple[float, float] | None:
    """Look for the Keystone Pieces tile in the materials grid's top row.

    Args:
        task: The running `BaseBATask`, on a materials screen.

    Returns:
        The tile's icon centre in frame fractions, or None when neither client's Pieces icon is there, as under a filling ring's glow.
    """
    row = task.box_of_screen(*TOP_ROW_BOX)
    match = next(filter(None, (task.find_one(name, box=row) for name in PIECES_TEMPLATES)), None)
    return None if match is None else task.box_centre(match)


def find_pieces(task: Any) -> tuple[float, float]:
    """Find the Keystone Pieces tile in the materials grid's top row, wherever the list put it.

    Args:
        task: The running `BaseBATask`, on a materials screen.

    Returns:
        The tile's icon centre in frame fractions.

    Raises:
        RuntimeError: Neither client's Pieces icon is in the top row.
    """
    spot = seek_pieces(task)
    if spot is None:
        raise RuntimeError("Crafting: Keystone Pieces not found")
    return spot


def filled_badges(task: Any) -> list[tuple[float, float]]:
    """Find the minus badge of every filled tile in the visible grid.

    Args:
        task: The running `BaseBATask`, on a materials screen.

    Returns:
        Each badge's centre in frame fractions.
    """
    return [task.box_centre(box) for box in task.find_feature(FILLED_BADGE, box=task.box_of_screen(*GRID_BOX))]


def ring_ok(task: Any, tile: tuple[float, float]) -> bool:
    """Say whether the ring is full and filled only from the clicked tile, so Unlock is safe to press.

    A full ring lights Unlock, and every tile that gave items to it shows a minus badge. One badge, on the clicked tile, means nothing
    else went in.

    Args:
        task: The running `BaseBATask`, on a materials screen.
        tile: The tile that was clicked, `KEYSTONE_TILE`, `PIECES_TILE_1` or from `find_pieces`.

    Returns:
        True when Unlock is lit and the only filled tile is `tile`.
    """
    if not task.button_lit(*ACTION_FACE):
        return False
    badges = filled_badges(task)
    return len(badges) == 1 and near(badges[0], (tile[0] + BADGE_OFFSET[0], tile[1] + BADGE_OFFSET[1]))


def read_panel(task: Any, previous: str | None) -> tuple[str, str]:
    """Read the clicked sub-node's name and description off the panel, waiting for the name to change from the last one.

    Args:
        task: The running `BaseBATask`, on the node map after a sub-node click.
        previous: The name the panel showed before the click, or None for a node's first click.

    Returns:
        `(name, description)`, once a new name reads on two frames in a row, so a frame caught mid-change does not count. When none
        does within `PANEL_TIMEOUT`, whatever reads by then.
    """
    started = time.time()
    last = None
    while True:
        name = " ".join(task.read_texts(PANEL_NAME_BOX)).strip().rstrip(".")
        if (name and name != previous and name == last) or time.time() - started >= PANEL_TIMEOUT:
            return name, " ".join(task.read_texts(PANEL_DESCRIPTION_BOX))
        last = name
        task.next_frame()


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# One node, one slot


def auto_fill_on(task: Any) -> bool:
    """Say whether Auto Fill is On.

    Args:
        task: The running `BaseBATask`, on a materials screen.

    Returns:
        False only when the toggle reads "off".
    """
    return "off" not in " ".join(task.read_texts(AUTO_FILL_BOX)).lower()


def buy_node(task: Any, node: int, keystone: bool):
    """Fill a node's ring from one tile with Auto Fill, check it, and unlock the node, ending on the node map with sub-node 1 shown.

    Args:
        task: The running `BaseBATask`, on `CRAFT_MATERIALS`.
        node: The node being bought, 1 to 3.
        keystone: Pay with a Keystone, which only Node 1 offers.

    Raises:
        RuntimeError: Auto Fill would not turn On, Pieces is not where it should be, or the ring is not full from the clicked tile alone.
    """
    if not auto_fill_on(task) and not press_until(task, AUTO_FILL, lambda: auto_fill_on(task), CRAFT_MATERIALS):
        raise RuntimeError("Crafting: Auto Fill did not turn On")
    pieces = find_pieces(task)
    if keystone and not near(pieces, PIECES_TILE_1):
        raise RuntimeError("Crafting: Node 1 does not list the Keystone before Pieces")
    tile = KEYSTONE_TILE if keystone else pieces
    def filled() -> bool:
        """Say whether the click filled the ring. The glow hides Pieces for a moment, which is waited out.

        Returns:
            True when `ring_ok` passes and Pieces reads where it did.
        """
        spot = seek_pieces(task)
        return spot is not None and near(spot, pieces) and ring_ok(task, tile)

    # Pieces still where it was means the grid did not move under the click. The tile is clicked again only when nothing went in.
    if not press_until(task, tile, filled, CRAFT_MATERIALS, lambda: not filled_badges(task)):
        raise RuntimeError("Crafting: ring not filled with Keystones or Pieces only")
    task.click_relative(*ACTION)
    clicked_at = time.time()

    def nudge():
        """Press Unlock again while the materials stay up, else click sub-node 1 to end the animation. Each at most once per `RETRY_AFTER`."""
        nonlocal clicked_at
        if time.time() - clicked_at < RETRY_AFTER:
            return
        task.click_relative(*(ACTION if task.current_page({CRAFT_MATERIALS}) else SUB_NODES[node - 1][0][0]))
        clicked_at = time.time()

    task.wait_any({CRAFT_MAP}, on_miss=nudge)


def pick_sub_node(task: Any, node: int) -> str:
    """Read all five sub-nodes, select the best by `rank`, and press Select Node.

    Args:
        task: The running `BaseBATask`, on `CRAFT_MAP` with sub-node 1's panel shown.
        node: The node being picked, 1 to 3.

    Returns:
        The picked sub-node's name.

    Raises:
        RuntimeError: The best sub-node's panel did not come back after its click.
    """
    points = SUB_NODES[node - 1][1]
    offers = [read_panel(task, None)]
    for point in points[1:]:
        task.click_relative(*point)
        offers.append(read_panel(task, offers[-1][0]))
    pick = best(offers)
    name = offers[pick][0]
    # The last one clicked is already selected, so it is not clicked again.
    if pick != len(points) - 1:
        task.click_relative(*points[pick])
        if read_panel(task, offers[-1][0])[0] != name:
            raise RuntimeError(f"Crafting: {name} did not select")
    task.click_through(ACTION, CRAFT_MAP, {CRAFT_READY})
    return name


def craft_slot(task: Any, slot: tuple[float, float], wanted: int) -> list[str] | None:
    """Start a craft in one empty slot, as many nodes deep as the setting and the owned Keystones and Pieces allow.

    Args:
        task: The running `BaseBATask`, on `CRAFT_LIST`.
        slot: The slot's point, from `empty_slots`.
        wanted: The player's "Crafting Nodes" setting, 1 to 3.

    Returns:
        Each node's picked sub-node, or None when Node 1 cannot be paid, after going back to the list.
    """
    task.click_through(slot, CRAFT_LIST, {CRAFT_MATERIALS})
    keystones, pieces = owned_counts(task)
    task.step(f"Crafting: read {keystones} Keystone(s) and {pieces} Pieces")
    nodes = affordable(keystones, pieces, wanted)
    if not nodes:
        task.click_through(BACK, CRAFT_MATERIALS, {CRAFT_LIST})
        return None
    picks = []
    for node in range(1, nodes + 1):
        if node > 1:
            task.click_through(ADD_ADDITIONAL, CRAFT_READY, {CRAFT_MATERIALS})
        buy_node(task, node, node == 1 and keystones >= KEYSTONE_COST)
        picks.append(pick_sub_node(task, node))
    start_craft(task)
    return picks


def start_craft(task: Any):
    """Press Start Crafting and confirm, ending back on the Crafting List.

    Args:
        task: The running `BaseBATask`, on `CRAFT_READY`.
    """
    task.click_through(ACTION, CRAFT_READY, {CRAFT_NOTICE})
    task.click_through(NOTICE_CONFIRM, CRAFT_NOTICE, {CRAFT_LIST}, CRAFT_TIMEOUT)


def open_list(task: Any) -> bool:
    """Open the Crafting List. The game reopens on a craft left set up but not started, which is started first since it is paid for.

    Args:
        task: The running `BaseBATask`.

    Returns:
        True when such a craft was started.

    Raises:
        TimeoutError: Neither the list nor a set up craft showed.
    """
    if task.current_page({CRAFT_LIST}) == CRAFT_LIST:
        return False
    if task.current_page({CRAFT_READY}) != CRAFT_READY:
        task.go_lobby()
        if task.click_through(ENTRY[CRAFT_LIST], LOBBY, {CRAFT_LIST, CRAFT_READY}) == CRAFT_LIST:
            return False
    start_craft(task)
    return True


# //////////////////////////////////////////////////////////////////////////////////////////////////
# //////////////////////////////////////////////////////////////////////////////////////////////////
# The part


class CraftingPart(Part):
    """Claim finished crafts, then start crafts until as many run as the player wants."""

    name = "Crafting"
    counts = ("Crafts started", "Claimed")
    description = "Claims finished crafts, then starts new ones with Keystones or Keystone Pieces."
    info = "Never uses any other material, Quick Craft or Acceleration Tickets. Sub-nodes are picked by a fixed priority list."
    settings = (
        Setting("Crafting Slots", "3", "How many crafts to keep running. Off only claims finished crafts.",
                "Crafts already running count toward this.", {"type": "drop_down", "options": COUNT_OPTIONS}),
        Setting("Crafting Nodes", "1", "How many nodes each craft goes to.\n\nNode 1 costs a Keystone or 10 Pieces.\nNode 2 costs 20 Pieces.\nNode 3 costs 50 Pieces.",
                "A craft short of Pieces stops at the deepest node it can pay for.", {"type": "drop_down", "options": COUNT_OPTIONS[1:]}, needs="Crafting Slots"),
    )

    def run(self, task) -> Result:
        """Open the Crafting List, claim the finished crafts, and fill empty slots until enough crafts run or Node 1 cannot be paid.

        Ends on the list.

        Args:
            task: The running `DailyRunTask`.

        Returns:
            DONE when a craft was claimed or started, else SKIPPED.

        Raises:
            RuntimeError: A count did not read, or a ring was not filled with Keystones or Pieces only.
        """
        resumed = open_list(task)
        if resumed:
            task.tally("Crafts started", 1, "1 craft(s) started")
            task.step(f"{self.name}: started the craft left set up")
        claimed = claim_finished(task)
        if claimed:
            task.tally("Claimed", "Finished crafts", "claimed the finished crafts")
        slots, nodes = (off_as_zero(task.part_config()[setting.key]) for setting in self.settings)
        empty = empty_slots(task) if slots else []
        crafted = 0
        for slot in empty[:max(0, slots - (len(SLOTS) - len(empty)))]:
            task.step(f"{self.name}: setting up a craft in slot {SLOTS.index(slot) + 1}")
            picks = craft_slot(task, slot, nodes)
            if picks is None:
                task.log_info(f"{self.name}: not enough Keystones or Pieces")
                break
            crafted += 1
            started = crafted + resumed
            task.tally("Crafts started", started, f"{started} craft(s) started")
            task.step(f"Crafting slot {SLOTS.index(slot) + 1}: {' > '.join(picks)}")
        return Result.DONE if resumed or claimed or crafted else Result.SKIPPED
