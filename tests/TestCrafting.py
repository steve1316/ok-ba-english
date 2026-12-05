"""Checks the Crafting part: the sub-node pick rule, the node cost plan, the screen readers and one craft on saved frames.

The frames are git-ignored under `captures/crafting/`, so a machine without them skips the frame tests. The pick rule and the cost plan
need no frames.
"""

import time
from unittest import mock

from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.crafting import KEYSTONE_TILE
from src.tasks.crafting import PIECES_TILE_1
from src.tasks.crafting import SLOTS
from src.tasks.crafting import affordable
from src.tasks.crafting import best
from src.tasks.crafting import empty_slots
from src.tasks.crafting import find_pieces
from src.tasks.crafting import owned_counts
from src.tasks.crafting import rank
from src.tasks.crafting import read_panel
from src.tasks.crafting import ring_ok

# Where the frames are, under `captures/`.
PC = "crafting/pc"
ANDROID = "crafting/android"
# The top right of the materials grid's first and third tiles, where a filled tile shows its minus badge.
BADGE_TILE_1 = (0.613, 0.20, 0.653, 0.25)
BADGE_TILE_3 = (0.826, 0.20, 0.866, 0.25)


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

    def test_empty_slots_read(self):
        """Names the slots that read "Start Crafting", not one running or done."""
        for name, expected in [(f"{PC}/w03", SLOTS), (f"{PC}/w37", SLOTS[1:]), (f"{PC}/w01", SLOTS[1:]), (f"{ANDROID}/c04_slots_empty", SLOTS)]:
            with self.subTest(frame=name):
                self.show(name)
                self.assertEqual(empty_slots(self.task), list(expected))

    def test_owned_counts_read(self):
        """Reads Keystones and Pieces off Node 1's tiles, a greyed Keystone as 0."""
        for name, expected in [(f"{PC}/w05", (1, 532)), (f"{PC}/w38", (0, 462)), (f"{ANDROID}/c05_step1_materials", (3, 302))]:
            with self.subTest(frame=name):
                self.show(name)
                self.assertEqual(owned_counts(self.task), expected)

    def test_pieces_found_wherever_the_list_puts_them(self):
        """Finds the Pieces tile first at Node 2, second at Node 3 and on Android, and raises when it is gone."""
        for name, x in [(f"{PC}/w17", 0.594), (f"{PC}/w26", 0.70), (f"{ANDROID}/c05_step1_materials", 0.705)]:
            with self.subTest(frame=name):
                self.show(name)
                self.assertAlmostEqual(find_pieces(self.task)[0], x, delta=0.03)
        self.show(blank(f"{PC}/w17", (0.54, 0.20, 1.0, 0.40)))
        with self.assertRaisesRegex(RuntimeError, "Keystone Pieces not found"):
            find_pieces(self.task)

    def test_ring_check(self):
        """Passes a full ring filled from the clicked tile only. Refuses an empty ring, the wrong tile, and a second filled tile."""
        gift = load_frame(f"{PC}/w18")
        height, width = gift.shape[:2]
        x, y, to_x, to_y = (int(v * size) for v, size in zip(BADGE_TILE_1, (width, height, width, height)))
        x3 = int(BADGE_TILE_3[0] * width)
        gift[y:to_y, x3:x3 + to_x - x] = gift[y:to_y, x:to_x].copy()
        cases = [
            (f"{PC}/w06", PIECES_TILE_1, True),
            (f"{PC}/w09", KEYSTONE_TILE, True),
            (f"{PC}/w18", (0.594, 0.27), True),
            (f"{PC}/w27", (0.70, 0.27), True),
            (f"{ANDROID}/c07_ten_pieces_unlock_lit", PIECES_TILE_1, True),
            (f"{PC}/w05", PIECES_TILE_1, False),
            (f"{PC}/w06", KEYSTONE_TILE, False),
            (gift, (0.594, 0.27), False),
        ]
        for frame, tile, expected in cases:
            with self.subTest(frame=frame if isinstance(frame, str) else "w18 with a filled gift", tile=tile):
                self.show(frame)
                self.assertEqual(ring_ok(self.task, tile), expected)

    def test_panel_names_the_clicked_sub_node(self):
        """Reads the clicked sub-node's name and description off the right panel."""
        cases = [
            ("w14", "Subtle", "low-grade"),
            ("w22", "Momo Friends Cafe Set", "furniture"),
            ("w23", "Daffodil", "gifts"),
            ("w31", "Platinum", "Tech Notes"),
        ]
        for name, expected, words in cases:
            with self.subTest(frame=name):
                self.show(f"{PC}/{name}")
                found, description = read_panel(self.task, None)
                self.assertEqual(found, expected)
                self.assertIn(words, description)

    def test_panel_read_returns_on_a_repeated_name(self):
        """Gives up waiting for a new name once the timeout runs out, rather than hanging on two sub-nodes with one name."""
        self.show(f"{PC}/w14")
        with mock.patch("src.tasks.crafting.PANEL_TIMEOUT", 0.5):
            started = time.time()
            self.assertEqual(read_panel(self.task, "Subtle")[0], "Subtle")
            self.assertLess(time.time() - started, 0.5 + 1)
