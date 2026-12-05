"""The Crafting part: claim finished crafts, then start a craft in every empty slot with Keystones or Keystone Pieces.

Each craft goes up to the player's node setting, or as deep as the Keystones and Pieces read on Node 1 can pay for. Every ring is filled
with Auto Fill and checked before Unlock, because any other material is off-limits. Each node's five sub-nodes are clicked in turn and
the best one is picked by the player's fixed priority list, read from the sub-node's name and description.
"""

import re
import time
from typing import Any

# The Crafting List's three slots, top to bottom.
SLOTS = ((0.745, 0.36), (0.745, 0.53), (0.745, 0.70))
# The slots' labels. An empty slot reads "Start Crafting" about 0.04 below its point, a running or done one does not.
SLOT_LABELS_BOX = (0.62, 0.33, 0.87, 0.80)
EMPTY_SLOT = re.compile(r"^Start Crafting")
# How far a label may sit from its slot's point, as a fraction of frame height. The slots are 0.17 apart.
SLOT_REACH = 0.08
# The Crafting List's Claim All, lit yellow when a craft is done.
CLAIM_ALL = (0.88, 0.86)
# The materials screen's "Auto Fill On/Off" toggle.
AUTO_FILL = (0.70, 0.14)
# Node 1's two tiles. Nodes 2 and 3 list Pieces among other items, so `find_pieces` finds it there.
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
        wanted: The player's "Crafting nodes" setting, 1 to 3.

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


def find_pieces(task: Any) -> tuple[float, float]:
    """Find the Keystone Pieces tile in the materials grid's top row, wherever the list put it.

    Args:
        task: The running `BaseBATask`, on a materials screen.

    Returns:
        The tile's icon centre in frame fractions.

    Raises:
        RuntimeError: Neither client's Pieces icon is in the top row.
    """
    row = task.box_of_screen(*TOP_ROW_BOX)
    match = next(filter(None, (task.find_one(name, box=row) for name in PIECES_TEMPLATES)), None)
    if match is None:
        raise RuntimeError("Crafting: Keystone Pieces not found")
    return task.box_centre(match)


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
    badges = [task.box_centre(box) for box in task.find_feature(FILLED_BADGE, box=task.box_of_screen(*GRID_BOX))]
    badge_x, badge_y = tile[0] + BADGE_OFFSET[0], tile[1] + BADGE_OFFSET[1]
    return len(badges) == 1 and abs(badges[0][0] - badge_x) < BADGE_REACH and abs(badges[0][1] - badge_y) < BADGE_REACH


def read_panel(task: Any, previous: str | None) -> tuple[str, str]:
    """Read the clicked sub-node's name and description off the panel, waiting for the name to change from the last one.

    Args:
        task: The running `BaseBATask`, on the node map after a sub-node click.
        previous: The name the panel showed before the click, or None for a node's first click.

    Returns:
        `(name, description)`. When no new name reads within `PANEL_TIMEOUT`, whatever reads by then.
    """
    started = time.time()
    while True:
        name = " ".join(task.read_texts(PANEL_NAME_BOX)).strip().rstrip(".")
        if (name and name != previous) or time.time() - started >= PANEL_TIMEOUT:
            return name, " ".join(task.read_texts(PANEL_DESCRIPTION_BOX))
        task.next_frame()
