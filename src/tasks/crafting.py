"""The Crafting part: claim finished crafts, then start a craft in every empty slot with Keystones or Keystone Pieces.

Each craft goes up to the player's node setting, or as deep as the Keystones and Pieces read on Node 1 can pay for. Every ring is filled
with Auto Fill and checked before Unlock, because any other material is off-limits. Each node's five sub-nodes are clicked in turn and
the best one is picked by the player's fixed priority list, read from the sub-node's name and description.
"""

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
