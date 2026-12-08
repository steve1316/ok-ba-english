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
from src.tasks.crafting import ACTION
from src.tasks.crafting import ADD_ADDITIONAL
from src.tasks.crafting import AUTO_FILL
from src.tasks.crafting import BACK
from src.tasks.crafting import CLAIM_ALL
from src.tasks.crafting import KEYSTONE_TILE
from src.tasks.crafting import NOTICE_CONFIRM
from src.tasks.crafting import PIECES_TILE_1
from src.tasks.crafting import SLOTS
from src.tasks.crafting import SUB_NODES
from src.tasks.crafting import CraftingPart
from src.tasks.crafting import affordable
from src.tasks.crafting import best
from src.tasks.crafting import buy_node
from src.tasks.crafting import claim_finished
from src.tasks.crafting import craft_slot
from src.tasks.crafting import empty_slots
from src.tasks.crafting import find_pieces
from src.tasks.crafting import owned_counts
from src.tasks.crafting import rank
from src.tasks.crafting import read_panel
from src.tasks.crafting import ring_ok
from src.tasks.pages import CRAFT_LIST
from src.tasks.pages import CRAFT_READY
from src.tasks.pages import ENTRY
from src.tasks.parts import Result

# Where the frames are, under `captures/`.
PC = "crafting/pc"
ANDROID = "crafting/android"
# The top right of the materials grid's first and third tiles, where a filled tile shows its minus badge.
BADGE_TILE_1 = (0.613, 0.20, 0.653, 0.25)
BADGE_TILE_3 = (0.826, 0.20, 0.866, 0.25)
# Where `find_pieces` puts the Pieces tile on w18, Node 2's list.
W18_PIECES = (0.594, 0.27)


def gift_frame():
    """Copy w18's filled Pieces badge onto its third tile, a gift, as if Auto Fill had put a gift in the ring too.

    Returns:
        The patched frame.
    """
    frame = load_frame(f"{PC}/w18")
    height, width = frame.shape[:2]
    x, y, to_x, to_y = (int(v * size) for v, size in zip(BADGE_TILE_1, (width, height, width, height)))
    x3 = int(BADGE_TILE_3[0] * width)
    frame[y:to_y, x3:x3 + to_x - x] = frame[y:to_y, x:to_x].copy()
    return frame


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
        cases = [
            (f"{PC}/w06", PIECES_TILE_1, True),
            (f"{PC}/w09", KEYSTONE_TILE, True),
            (f"{PC}/w18", W18_PIECES, True),
            (f"{PC}/w27", (0.70, 0.27), True),
            (f"{ANDROID}/c07_ten_pieces_unlock_lit", PIECES_TILE_1, True),
            (f"{PC}/w05", PIECES_TILE_1, False),
            (f"{PC}/w06", KEYSTONE_TILE, False),
            (gift_frame(), W18_PIECES, False),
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

    def test_panel_read_waits_out_a_passing_frame(self):
        """Takes a new name only once it reads on two frames in a row, so a frame caught mid-change is not read as the offer."""
        self.show(f"{PC}/w22", f"{PC}/w14")
        self.assertEqual(read_panel(self.task, None)[0], "Subtle")

    def test_panel_read_returns_on_a_repeated_name(self):
        """Gives up waiting for a new name once the timeout runs out, rather than hanging on two sub-nodes with one name."""
        self.show(f"{PC}/w14")
        with mock.patch("src.tasks.crafting.PANEL_TIMEOUT", 0.5):
            started = time.time()
            self.assertEqual(read_panel(self.task, "Subtle")[0], "Subtle")
            self.assertLess(time.time() - started, 0.5 + 1)

    def test_a_node_is_bought_with_pieces_only(self):
        """Turns Auto Fill On, fills Node 1 from the Pieces tile, clicking it again when nothing went in, then unlocks it and clicks a sub-node."""
        cases = [
            (("w04", "w05", "w06", "w10", "w13"), [AUTO_FILL, PIECES_TILE_1, ACTION, SUB_NODES[0][0][0]]),
            (("w05", "w05", "w06", "w10", "w13"), [PIECES_TILE_1, PIECES_TILE_1, ACTION, SUB_NODES[0][0][0]]),
        ]
        for names, clicks in cases:
            with self.subTest(frames=names), mock.patch("src.tasks.sweep.RETRY_AFTER", 0.1):
                sent = self.record_inputs()
                self.show_per_input(sent, *(f"{PC}/{name}" for name in names))
                buy_node(self.task, 1, keystone=False)
                self.assert_clicks(sent, clicks)

    def test_a_gift_in_the_ring_stops_before_unlock(self):
        """Raises before Unlock when a second tile went into the ring."""
        sent = self.record_inputs()
        self.show(gift_frame())
        with mock.patch("src.tasks.sweep.RETRY_AFTER", 0.1), self.assertRaisesRegex(RuntimeError, "ring not filled"):
            buy_node(self.task, 2, keystone=False)
        self.assertNotIn(ACTION, sent)

    def test_slot_passes_the_affordable_depth(self):
        """Buys as many nodes as the owned counts pay for, up to the setting, and backs out when Node 1 cannot be paid."""
        cases = [
            ((0, 30), 3, [(1, False), (2, False)]),
            ((1, 0), 3, [(1, True)]),
            ((0, 9), 1, None),
        ]
        for owned, wanted, bought in cases:
            with self.subTest(owned=owned, wanted=wanted), mock.patch("src.tasks.crafting.owned_counts", return_value=owned), \
                    mock.patch("src.tasks.crafting.buy_node") as buy, mock.patch("src.tasks.crafting.pick_sub_node", return_value="Shiny"), \
                    mock.patch.object(self.task, "click_through") as click:
                picks = craft_slot(self.task, SLOTS[0], wanted)
                points = [call.args[0] for call in click.call_args_list]
                if bought is None:
                    self.assertIsNone(picks)
                    self.assertEqual(points, [SLOTS[0], BACK])
                    buy.assert_not_called()
                    continue
                self.assertEqual([call.args[1:] for call in buy.call_args_list], bought)
                self.assertEqual(picks, ["Shiny"] * len(bought))
                self.assertEqual(points.count(ADD_ADDITIONAL), len(bought) - 1)

    def test_run_fills_slots_until_materials_run_out(self):
        """Crafts in each empty slot, stops at the first that cannot be paid, and is DONE only when something was claimed or crafted."""
        cases = [
            (False, [["Shiny"], ["Gold"], ["Radiant"]], 3, Result.DONE),
            (False, [["Shiny"], None, ["Gold"]], 2, Result.DONE),
            (False, [None], 1, Result.SKIPPED),
            (True, [None], 1, Result.DONE),
        ]
        for claimed, outcomes, calls, result in cases:
            with self.subTest(claimed=claimed, outcomes=outcomes), mock.patch("src.tasks.crafting.open_list", return_value=False), \
                    mock.patch("src.tasks.crafting.claim_finished", return_value=claimed), mock.patch("src.tasks.crafting.empty_slots", return_value=list(SLOTS)), \
                    mock.patch("src.tasks.crafting.craft_slot", side_effect=outcomes) as craft, mock.patch.object(self.task, "log_info") as log,                     mock.patch.object(self.task, "step") as step:
                self.assertEqual(CraftingPart().run(self.task), result)
                self.assertEqual(craft.call_count, calls)
                self.assertEqual({call.args[2] for call in craft.call_args_list}, {1})
                lines = [call.args[0] for call in log.call_args_list]
                self.assertEqual("Crafting: not enough Keystones or Pieces" in lines, None in outcomes)
                if outcomes[0]:
                    step.assert_any_call(f"Crafting slot 1: {outcomes[0][0]}")

    def test_only_as_many_crafts_are_started_as_are_wanted_active(self):
        # (the "Crafting Slots" setting, empty slots, crafts started). A craft already running counts toward the wanted number.
        for wanted, empty, started in [("Off", 3, 0), ("1", 3, 1), ("2", 3, 2), ("2", 2, 1), ("2", 1, 0), ("3", 2, 2)]:
            config = {"Crafting Slots": wanted, "Crafting Nodes": "2"}
            with self.subTest(wanted=wanted, empty=empty), mock.patch("src.tasks.crafting.open_list", return_value=False), mock.patch.object(self.task, "part_config", return_value=config), \
                    mock.patch("src.tasks.crafting.claim_finished", return_value=True), mock.patch("src.tasks.crafting.empty_slots", return_value=list(SLOTS[3 - empty:])), \
                    mock.patch("src.tasks.crafting.craft_slot", return_value=["Shiny"]) as craft, mock.patch.object(self.task, "log_info"):
                self.assertEqual(CraftingPart().run(self.task), Result.DONE)
                self.assertEqual([call.args[2] for call in craft.call_args_list], [2] * started)

    def test_a_craft_left_set_up_is_started(self):
        # A run that fails between the nodes and the Notice leaves the game reopening on that craft, with no Crafting List to wait for.
        config = {"Crafting Slots": "Off", "Crafting Nodes": "1"}
        # Already showing, or only reached by the lobby's Crafting button.
        for shown, opened in [(CRAFT_READY, []), (None, [ENTRY[CRAFT_LIST]])]:
            with self.subTest(shown=shown), mock.patch.object(self.task, "go_lobby"), mock.patch.object(self.task, "current_page", return_value=shown), \
                    mock.patch.object(self.task, "part_config", return_value=config), mock.patch.object(self.task, "click_through", return_value=CRAFT_READY) as click, \
                    mock.patch("src.tasks.crafting.claim_finished", return_value=False), mock.patch.object(self.task, "log_info"):
                self.assertEqual(CraftingPart().run(self.task), Result.DONE)
                self.assertEqual([call.args[0] for call in click.call_args_list], [*opened, ACTION, NOTICE_CONFIRM])

    def test_only_a_finished_craft_is_claimed(self):
        # Claim All stays lit while crafts run and then offers to finish them with tickets, so nothing is pressed without a Receive.
        sent = self.record_inputs()
        for name in ("w37", "w61"):
            with self.subTest(running=name):
                self.show(f"{PC}/{name}")
                self.assertFalse(claim_finished(self.task))
        self.assertEqual(sent, [])
        self.show_per_input(sent, f"{PC}/w01", f"{PC}/w02", f"{PC}/w03")
        self.assertTrue(claim_finished(self.task))
        self.assertEqual(sent[0], CLAIM_ALL)

    def test_a_keystone_is_only_taken_beside_the_pieces(self):
        """Refuses Node 1's Keystone tile, before any tile click, when the Pieces icon is not right of it."""
        sent = self.record_inputs()
        self.show(blank(f"{PC}/w05", (0.66, 0.20, 0.75, 0.34)))
        with self.assertRaisesRegex(RuntimeError, "Keystone Pieces not found"):
            buy_node(self.task, 1, keystone=True)
        self.assertNotIn(KEYSTONE_TILE, sent)

    def test_the_rings_glow_over_pieces_is_waited_out(self):
        spot = (0.705, 0.27)
        sent = self.record_inputs()
        self.show("crafting/pc/pieces_glow")
        with mock.patch.multiple("src.tasks.crafting", auto_fill_on=mock.Mock(return_value=True), ring_ok=mock.Mock(return_value=True),
                                 seek_pieces=mock.Mock(side_effect=[spot, None, spot])), mock.patch.object(self.task, "wait_any"):
            buy_node(self.task, 1, False)
        self.assertEqual(len(sent), 2)
