"""Checks the Shop part on saved Android frames: each card row is named by its slot, and a sold-out card reads unlit.

The frames are git-ignored under `captures/shop/android/`, so a machine without them skips these tests.
"""

import unittest

from tests.ba_case import BATestCase
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.item_shop import NORMAL_ITEMS
from src.tasks.item_shop import TC_ITEMS
from src.tasks.item_shop import read_cards
from src.tasks.item_shop import same
from src.tasks.item_shop import slot_rows

# Where the Shop frames are, under `captures/`.
FRAMES = "shop/android"
# The smallest window `supported_resolution` allows, where OCR reads an upscaled crop.
SMALL = (1280, 720)


class TestShop(BATestCase):
    task_class = DailyRunTask

    def test_cards_read_as_their_table_slots(self):
        # A bottom frame's upper row has its names cut off at the grid's top, so only its last row is read there.
        for frame, items, rows in [("normal_top", NORMAL_ITEMS, [0, 1]), ("normal_bottom", NORMAL_ITEMS, [5]),
                                   ("tc_top", TC_ITEMS, [0, 1]), ("tc_bottom", TC_ITEMS, [4])]:
            for size in (None, SMALL):
                with self.subTest(frame=frame, size=size):
                    self.show(load_frame(f"{FRAMES}/{frame}", size))
                    self.assertEqual(sorted(set(slot_rows(read_cards(self.task), items).values())), rows)

    def test_a_sold_out_card_reads_unlit(self):
        self.show(f"{FRAMES}/tc_sold_out")
        cards = read_cards(self.task)
        lit = {name: [card.lit for card in cards if same(card.name, name)] for name in ("Lesser Energy Drink (30 AP)", "Miyu's Eleph")}
        self.assertEqual(lit, {"Lesser Energy Drink (30 AP)": [False], "Miyu's Eleph": [True]})


if __name__ == "__main__":
    unittest.main()
