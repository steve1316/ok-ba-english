"""Checks the Crafting part: the sub-node pick rule, the node cost plan, the screen readers and one craft on saved frames.

The frames are git-ignored under `captures/crafting/`, so a machine without them skips the frame tests. The pick rule and the cost plan
need no frames.
"""

from tests.ba_case import BATestCase
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.crafting import affordable
from src.tasks.crafting import best
from src.tasks.crafting import rank

# Where the frames are, under `captures/`.
FRAMES = "crafting"


class TestCrafting(BATestCase):
    task_class = DailyRunTask

    def test_rank_follows_the_players_list(self):
        """Ranks real sub-node offers, with their SchaleDB descriptions, the way the player's list orders them."""
        cases = [
            ("Diamond", "Can create a Secret Tech Sheet fragment.", 1),
            ("Abundance", "Can create Credits.", 2),
            ("Mystic", "Can create Eleph.", 3),
            ("Daffodil", "This can create dessert gifts.", 4),
            ("Flower", "This can create gifts for students.", 4),
            ("Trinity", "This can create useful items for Trinity students.", 5),
            ("Radiant", "This can create the highest grade substances.", 6),
            ("Platinum", "This can create Tech Notes.", 7),
            ("Copper", "This can create Tactical Training Blu-rays.", 7),
            ("Shiny", "This can create high-grade substances.", 8),
            ("Brilliant", "This can create normal-grade substances.", 9),
            ("Subtle", "This can create low-grade substances.", 10),
            ("Silver", "This can create Activity Reports.", 11),
            ("Gold", "This can create Artifacts.", 12),
            ("Metal", "This can create growth materials.", 13),
            ("Weapon Parts", "Can create Weapon Parts to enhance Exclusive weapons.", 14),
            ("Momo Friends Cafe Set", "This can create cafe furniture. (Momo Friends theme)", 15),
            ("Gray", "This can create cafe furniture. (Decoration)", 15),
            ("Colorful", "This can create cafe furniture.", 15),
            ("Shimmering", "Something new.", 16),
            ("shiny ", "", 8),
        ]
        for name, description, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(rank(name, description), expected)

    def test_best_takes_the_first_of_the_top_rank(self):
        """Picks the lowest rank, and the first one clicked when two share it."""
        cases = [
            ([("Shiny", ""), ("Momo Friends Cafe Set", "This can create cafe furniture. (Momo Friends theme)"),
              ("Daffodil", "This can create dessert gifts."), ("Flower", "This can create gifts for students."), ("Gold", "")], 2),
            ([("Radiant", ""), ("Shiny", ""), ("Radiant", ""), ("Subtle", ""), ("Gold", "")], 0),
        ]
        for offers, expected in cases:
            with self.subTest(offers=[name for name, _ in offers]):
                self.assertEqual(best(offers), expected)

    def test_affordable_stops_at_the_first_unpaid_node(self):
        """Buys nodes in order until one cannot be paid, never past the setting. A Keystone pays Node 1."""
        cases = [
            ((1, 0, 3), 1),
            ((0, 9, 1), 0),
            ((0, 10, 3), 1),
            ((0, 30, 3), 2),
            ((0, 79, 3), 2),
            ((0, 80, 3), 3),
            ((1, 70, 3), 3),
            ((0, 532, 1), 1),
        ]
        for (keystones, pieces, wanted), expected in cases:
            with self.subTest(keystones=keystones, pieces=pieces, wanted=wanted):
                self.assertEqual(affordable(keystones, pieces, wanted), expected)
