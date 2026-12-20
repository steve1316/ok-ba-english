"""Checks the Lessons part: reading the All Locations panel's rooms, ranks and tickets, and picking the room a ticket helps most.

The Lesson frames were captured live and are kept in git-ignored `captures/`, so those tests skip elsewhere.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from tests.ba_case import load_frame
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.BaseBATask import BaseBATask
from src.tasks.lesson import ALL_LOCATIONS_BUTTON
from src.tasks.lesson import NEXT_LOCATION
from src.tasks.lesson import REPORT_CONFIRM
from src.tasks.lesson import START
from src.tasks.lesson import LessonsPart
from src.tasks.lesson import Room
from src.tasks.lesson import hold_lesson
from src.tasks.lesson import location_name
from src.tasks.lesson import pick
from src.tasks.lesson import read_rooms
from src.tasks.lesson import tickets_left
from src.tasks.pages import RANK_UP
from src.tasks.parts import Result

LESSON = "lesson/"


def room(name: str, *ranks: int, done: bool = False) -> Room:
    """Make a room card for the lap tests.

    Args:
        name: The room's name.
        *ranks: Its students' heart ranks.
        done: Whether it was held today.

    Returns:
        The card, tapped in the middle of the screen.
    """
    return Room(name, list(ranks), done, (0.5, 0.5))


class School:
    """A fake round of locations for the lap tests, standing in for the panel reads and taps."""

    def __init__(self, tickets: int, **locations: list[Room]):
        """Start on the first location.

        Args:
            tickets: Lesson tickets left.
            **locations: Each location's rooms, by location name, in the order the right arrow visits them.
        """
        self.tickets = tickets
        self.rooms = locations
        self.at = 0
        # Each location the panel was opened at, and each lesson as (location, room), in order.
        self.opened = []
        self.held = []

    def here(self) -> str:
        """Name the location the map is on.

        Returns:
            Its name.
        """
        return list(self.rooms)[self.at]

    def hold(self, task, held: Room):
        """Spend a ticket on a room and check it.

        Args:
            task: Unused, as in `hold_lesson`.
            held: The room `pick` chose.
        """
        self.tickets -= 1
        self.held.append((self.here(), held.name))
        self.rooms[self.here()] = [card._replace(done=True) if card == held else card for card in self.rooms[self.here()]]

    def move(self, task, name: str) -> str:
        """Go on to the next location, round to the first after the last.

        Args:
            task: Unused, as in `LessonsPart.next_location`.
            name: The location being left.

        Returns:
            The new location's name.
        """
        self.at = (self.at + 1) % len(self.rooms)
        return self.here()

    def run(self, task) -> Result:
        """Run the Lessons part with every read and tap answered by this school.

        Args:
            task: The test's task.

        Returns:
            The part's result.
        """
        with (
            mock.patch("src.tasks.lesson.read_rooms", lambda task: self.rooms[self.here()]),
            mock.patch("src.tasks.lesson.tickets_left", lambda task: self.tickets),
            mock.patch("src.tasks.lesson.location_name", lambda task: self.here()),
            mock.patch("src.tasks.lesson.hold_lesson", self.hold),
            mock.patch.object(LessonsPart, "enter", lambda *args: True),
            mock.patch.object(LessonsPart, "open_panel", lambda part, task: self.opened.append(self.here())),
            mock.patch.object(LessonsPart, "close_panel", lambda *args: None),
            mock.patch.object(LessonsPart, "next_location", self.move),
        ):
            return LessonsPart().run(task)


class TestLesson(BATestCase):
    task_class = BaseBATask

    def rooms_on(self, frame: str) -> dict:
        """Read the rooms on one saved All Locations frame.

        Args:
            frame: The frame stem under `captures/lesson/`.

        Returns:
            Each room by its name.
        """
        self.show(LESSON + frame)
        return {room.name: room for room in read_rooms(self.task)}

    def test_rooms_read_their_names_ranks_and_checks(self):
        # An unrecruited student shows a portrait with no heart number, so the Study Room, Lounge and Garden each read one rank short.
        for frame, expected in [
            ("03_all_locations", {"Gym": [20, 19, 20], "Shooting Range": [20, 14], "Hangar": [16, 12, 21], "Classroom": [20, 18, 14]}),
            ("11_residence_all_locations", {"Study Room": [5], "Lounge": [22, 15], "Garden": [20, 20]}),
        ]:
            with self.subTest(frame=frame):
                rooms = self.rooms_on(frame)
                self.assertEqual(len(rooms), 7)
                for name, ranks in expected.items():
                    self.assertEqual(rooms[name].ranks, ranks)
        self.assertEqual([room.name for room in self.rooms_on("08_all_locations_after").values() if room.done], ["Hangar"])

    def test_pick_takes_the_best_room_the_bar_allows(self):
        # Hangar's 16 and 12 beat the Classroom's 18 and 14 at the same score. The Residence Hall has no room with two under 20.
        office = self.rooms_on("03_all_locations")
        self.assertEqual(pick(list(office.values()), 2).name, "Hangar")
        office["Hangar"] = office["Hangar"]._replace(done=True)
        self.assertEqual(pick(list(office.values()), 2).name, "Classroom")
        residence = list(self.rooms_on("11_residence_all_locations").values())
        self.assertIsNone(pick(residence, 2))
        self.assertEqual(pick(residence, 1).name, "Study Room")

    def test_tickets_and_location_name(self):
        for frame, tickets in [("03_all_locations", 7), ("08_all_locations_after", 6)]:
            with self.subTest(frame=frame):
                self.show(LESSON + frame)
                self.assertEqual(tickets_left(self.task), tickets)
        # An unread count must not pass for no tickets left, which would end the part as if there were nothing to do.
        self.show("lobby")
        with self.assertRaisesRegex(RuntimeError, "ticket count"):
            tickets_left(self.task)
        # Shiratori's rank bar is maxed, so a "MAX" label sits just under its name.
        for frame, name in [("02_schale_office", "Schale Office"), ("10_residence_hall", "Schale Residence Hall"),
                            ("13_shiratori_tickets_spent", "D.U. Shiratori City")]:
            with self.subTest(frame=frame):
                self.show(LESSON + frame)
                self.assertEqual(location_name(self.task), name)

    def test_a_lesson_taps_the_room_start_clears_the_rank_up_and_confirms(self):
        sent = self.record_inputs()
        frames = ["03_all_locations", "04_location_info_hangar", "06_relationship_rank_up", "07_lesson_report", "08_all_locations_after"]
        self.show_per_input(sent, *[LESSON + frame for frame in frames])
        hangar = next(room for room in read_rooms(self.task) if room.name == "Hangar")
        hold_lesson(self.task, hangar)
        self.assertEqual(sent, [hangar.point, START, POPUP_ACTIONS[RANK_UP], REPORT_CONFIRM])

    def test_the_next_location_is_read_once_its_map_has_loaded(self):
        # Just after the arrow the old name still shows, cut by the ripple of the panel X tap, and then the button reads "Now Loading".
        sent = self.record_inputs()
        loading = load_frame(LESSON + "12_next_loading_ripple")
        loaded = load_frame(LESSON + "13_shiratori_tickets_spent")
        height, width = loading.shape[:2]
        tapped = loading.copy()
        # The moment before loading starts: the button's bottom-right corner still reads "All Locations".
        tapped[int(0.85 * height):, int(0.7 * width):] = loaded[int(0.85 * height):, int(0.7 * width):]
        self.show_timed((tapped, 0.2), (loading, 0.6), (loaded, 1))
        self.assertEqual(LessonsPart().next_location(self.task, "Abydos Main Building"), "D.U. Shiratori City")
        self.assertEqual(sent, [NEXT_LOCATION])

    def test_a_slow_panel_is_not_tapped_shut(self):
        # The map's title still reads under the panel, and a second tap on All Locations closes it, as on 2026-12-19.
        sent = self.record_inputs()
        self.show_timed((LESSON + "02_schale_office", 2.5), (LESSON + "03_all_locations", 1))
        LessonsPart().open_panel(self.task)
        self.assertEqual(sent, [ALL_LOCATIONS_BUTTON])

    def test_strict_rooms_everywhere_come_before_loose_ones(self):
        # The first lap only takes rooms with two students under 20, so B's room is held before A's, though A comes first.
        school = School(2, A=[room("Library", 10, 25)], B=[room("Gym", 10, 12)], C=[])
        self.assertEqual(school.run(self.task), Result.DONE)
        self.assertEqual(school.held, [("B", "Gym"), ("A", "Library")])

    def test_three_empty_laps_end_with_tickets_left(self):
        school = School(5, A=[room("Gym", 1, done=True)], B=[room("Hangar", 2, done=True)], C=[room("Garden", 3, done=True)])
        self.assertEqual(school.run(self.task), Result.SKIPPED)
        self.assertEqual(school.opened, ["A", "B", "C"] * 3)
        self.assertEqual(school.held, [])


if __name__ == "__main__":
    unittest.main()
