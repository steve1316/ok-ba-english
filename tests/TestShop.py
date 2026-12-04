"""Checks the Shop part on saved Android frames: cards are named by their slot, and picks are ticked once and bought only at the right cost.

The frames are git-ignored under `captures/shop/android/`, so a machine without them skips these tests.
"""

import unittest
from unittest import mock

from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.item_shop import BAR_BOX
from src.tasks.item_shop import BUY_CANCEL
from src.tasks.item_shop import BUY_CONFIRM
from src.tasks.item_shop import CANCEL_SELECTION
from src.tasks.item_shop import NORMAL_ITEMS
from src.tasks.item_shop import OWNED_BOX
from src.tasks.item_shop import PURCHASE_SELECTED
from src.tasks.item_shop import REFRESH
from src.tasks.item_shop import REFRESH_CONFIRM
from src.tasks.item_shop import TC_ITEMS
from src.tasks.item_shop import TOTAL_COST_BOX
from src.tasks.item_shop import Card
from src.tasks.item_shop import ShopPart
from src.tasks.item_shop import buy_tab
from src.tasks.item_shop import read_cards
from src.tasks.item_shop import refresh_tc
from src.tasks.item_shop import refreshes_to_use
from src.tasks.item_shop import same
from src.tasks.item_shop import slot_rows
from src.tasks.item_shop import tick_picks

# Where the Shop frames are, under `captures/`.
FRAMES = "shop/android"
# The Tactical Challenge picks a new player starts with.
DEFAULT_TC = ["Lesser Energy Drink (30 AP) x1", "Normal Energy Drink (60 AP) x1"]
# The purchase dialog's "Normal Energy" line. Blanked, the dialog shows "Drink (60 AP)", an item that was not ticked.
DIALOG_NORMAL_LINE = (0.46, 0.30, 0.60, 0.335)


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
        self.assertFalse(refresh_tc(self.task, DEFAULT_TC, 1))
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

    def test_a_selection_or_dialog_that_does_not_add_up_is_cancelled(self):
        # A bar that does not count the ticks cancels the selection. A dialog whose total or names do not match is cancelled.
        bar = blank(f"{FRAMES}/tc_two_ticked", BAR_BOX)
        ticked = load_frame(f"{FRAMES}/tc_two_ticked")
        for case, shown, cancel, never in [("bar", bar, CANCEL_SELECTION, PURCHASE_SELECTED),
                                           ("cost", blank(f"{FRAMES}/tc_purchase_dialog", TOTAL_COST_BOX), BUY_CANCEL, BUY_CONFIRM),
                                           ("names", blank(f"{FRAMES}/tc_purchase_dialog", DIALOG_NORMAL_LINE), BUY_CANCEL, BUY_CONFIRM)]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                screens = [shown] if case == "bar" else [ticked, shown]
                self.show_per_input(sent, *frames("tc_top", "tc_top"), *screens, *frames("tc_top"))
                with self.assertRaises(RuntimeError):
                    buy_tab(self.task, TC_ITEMS, DEFAULT_TC)
                self.assertNotIn(never, sent)
                self.assertEqual(sent[-1], cancel)

    def test_too_little_owned_cancels_without_failing(self):
        # Short funds are an ordinary day, so the tab is skipped rather than failing the part.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("tc_top", "tc_top", "tc_two_ticked", "tc_purchase_dialog", "tc_top"))
        read = self.task.read_texts
        with mock.patch.object(self.task, "read_texts", side_effect=lambda box: ["10"] if box == OWNED_BOX else read(box)):
            self.assertFalse(buy_tab(self.task, TC_ITEMS, DEFAULT_TC))
        self.assertNotIn(BUY_CONFIRM, sent)
        self.assertEqual(sent[-1], BUY_CANCEL)

    def test_a_card_that_does_not_match_its_slot_is_not_ticked(self):
        # Three of row 0's four cards still match, so the row is named row 0, but Miyu's slot now holds another Eleph at the same price.
        row = [Card(0, 0.48, "Lesser Energy Drink (30 AP)", "x1", True), Card(1, 0.48, "Normal Energy Drink (60 AP)", "x1", True),
               Card(2, 0.48, "Hina's Eleph", "x5", True), Card(3, 0.48, "Miyako's Eleph", "x5", True)]
        sent = self.record_inputs()
        with mock.patch("src.tasks.item_shop.read_cards", return_value=row):
            self.assertEqual(tick_picks(self.task, TC_ITEMS, ["Miyu's Eleph x5"]), set())
        self.assertEqual(sent, [])

    def test_a_normal_tab_failure_still_buys_tactical_challenge(self):
        # The default drinks are on Tactical Challenge, so a Normal tab that does not add up must not keep them from being bought.
        config = {"Normal items": ["Aether Dust x1"], "Tactical Challenge items": DEFAULT_TC, "Tactical Challenge refreshes": 0}
        self.record_inputs()
        self.show(f"{FRAMES}/tc_top")
        with mock.patch.object(self.task, "part_config", return_value=config), mock.patch.object(self.task, "go"), \
                mock.patch("src.tasks.item_shop.buy_tab", side_effect=[RuntimeError("Normal"), True]) as buy, self.assertRaises(RuntimeError):
            ShopPart().run(self.task)
        self.assertEqual([call.args[1] for call in buy.call_args_list], [NORMAL_ITEMS, TC_ITEMS])

    def test_normal_picks_scroll_and_tick_each_slot_once(self):
        # Aether Dust x1 sits in rows 4 and 5 of column 1. A drag that did not take shows row 4 again, which must not be ticked twice.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("normal_top", "normal_scroll1", "normal_scroll3", "normal_scroll3", "normal_scroll3", "normal_bottom"))
        self.assertEqual(tick_picks(self.task, NORMAL_ITEMS, ["Aether Dust x1"]), {(4, 1), (5, 1)})
        self.assertEqual(len([point for point in sent if point != "scroll"]), 2)
        self.assertIn("scroll", sent)


if __name__ == "__main__":
    unittest.main()
