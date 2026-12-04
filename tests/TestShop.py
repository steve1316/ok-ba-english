"""Checks the Shop part on saved Android frames: cards are named by their slot, and picks are ticked once and bought only at the right cost.

The frames are git-ignored under `captures/shop/android/`, so a machine without them skips these tests.
"""

import unittest

from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.item_shop import BUY_CANCEL
from src.tasks.item_shop import BUY_CONFIRM
from src.tasks.item_shop import NORMAL_ITEMS
from src.tasks.item_shop import REFRESH
from src.tasks.item_shop import REFRESH_CONFIRM
from src.tasks.item_shop import ShopPart
from src.tasks.item_shop import TC_ITEMS
from src.tasks.item_shop import TOTAL_COST_BOX
from src.tasks.item_shop import buy_tab
from src.tasks.item_shop import read_cards
from src.tasks.item_shop import refreshes_to_use
from src.tasks.item_shop import same
from src.tasks.item_shop import slot_rows
from src.tasks.item_shop import tick_picks

# Where the Shop frames are, under `captures/`.
FRAMES = "shop/android"
# The smallest window `supported_resolution` allows, where OCR reads an upscaled crop.
SMALL = (1280, 720)
# The Tactical Challenge picks a new player starts with.
DEFAULT_TC = ["Lesser Energy Drink (30 AP) x1", "Normal Energy Drink (60 AP) x1"]


def frames(*names: str) -> list[str]:
    """Name Shop frames by their stems.

    Args:
        names: Stems under `FRAMES`, such as "tc_top".

    Returns:
        The `captures/` paths `load_frame` takes.
    """
    return [f"{FRAMES}/{name}" for name in names]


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

    def test_refreshes_to_use(self):
        # Refreshes already spent today count against the setting, so a second run on the same day does not refresh again.
        for available, wanted, expected in [(3, 0, 0), (3, 2, 2), (1, 2, 0), (2, 3, 2), (0, 3, 0)]:
            with self.subTest(available=available, wanted=wanted):
                self.assertEqual(refreshes_to_use(available, 3, wanted), expected)

    def test_one_refresh_wanted_confirms_once_and_stops(self):
        # The dialog reads 3/3 left. Confirming a second time, or opening the dialog again, would spend coins the setting did not allow.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("tc_sold_out", "tc_refresh_dialog", "tc_sold_out"))
        self.assertFalse(ShopPart().refresh(self.task, DEFAULT_TC, 1))
        self.assertEqual(sent, [REFRESH, REFRESH_CONFIRM])

    def test_default_picks_tick_both_drinks_and_buy_once(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("tc_top", "tc_top", "tc_two_ticked", "tc_purchase_dialog", "tc_reward", "tc_sold_out"))
        self.assertTrue(buy_tab(self.task, TC_ITEMS, DEFAULT_TC))
        self.assert_clicks(sent, [(0.506, 0.277), (0.623, 0.277), (0.909, 0.92), (0.599, 0.792), (0.5, 0.878)])

    def test_sold_out_picks_are_skipped_without_clicks(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("tc_sold_out"))
        self.assertFalse(buy_tab(self.task, TC_ITEMS, DEFAULT_TC))
        self.assertEqual(sent, [])

    def test_a_dialog_whose_cost_does_not_match_is_cancelled(self):
        sent = self.record_inputs()
        dialog = blank(f"{FRAMES}/tc_purchase_dialog", TOTAL_COST_BOX)
        self.show_per_input(sent, *frames("tc_top", "tc_top", "tc_two_ticked"), dialog, *frames("tc_top"))
        with self.assertRaises(RuntimeError):
            buy_tab(self.task, TC_ITEMS, DEFAULT_TC)
        self.assertNotIn(BUY_CONFIRM, sent)
        self.assertEqual(sent[-1], BUY_CANCEL)

    def test_normal_picks_scroll_and_tick_each_slot_once(self):
        # Aether Dust x1 sits in rows 4 and 5 of column 1. The frames do not change on a tick, so a missed slot check would tick twice.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("normal_top", "normal_scroll1", "normal_scroll3", "normal_bottom"))
        self.assertEqual(tick_picks(self.task, NORMAL_ITEMS, ["Aether Dust x1"]), {(4, 1), (5, 1)})
        self.assertEqual(len([point for point in sent if point != "scroll"]), 2)
        self.assertIn("scroll", sent)


if __name__ == "__main__":
    unittest.main()
