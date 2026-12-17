"""Check that the app config points at real code and never launches the game: tasks import, the bridge connects on the bot's thread, and launch is off.

Each breaks silently otherwise - a bad task path only fails when the GUI loads it, a connect off the bot's thread leaves BitBlt
capture returning nothing, and ok-script launches the game on Start unless `start_exe` is off.
"""

import importlib
import inspect
import json
import os
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ok import BaseTask
from ok.util import GlobalConfig

from src.bridge import remote
from src.config import config
from src.fixes import devices
from src.fixes import forms
from src.fixes import info_table
from src.fixes import order_list
from src.fixes import sections
from src.fixes import start_lock
from src.fixes import task_tabs
from src.fixes import update_notes
from src.fixes.task_icons import two_tone
from src.fixes.framework import import_ui


class TestConfig(unittest.TestCase):

    def test_registered_tasks_import(self):
        """Each `[module, class]` in the task lists resolves to a `BaseTask` subclass."""
        for module_name, class_name in config["onetime_tasks"] + config["trigger_tasks"]:
            with self.subTest(task=class_name):
                cls = getattr(importlib.import_module(module_name), class_name)
                self.assertTrue(issubclass(cls, BaseTask))

    def test_bridge_connect_captures_on_the_bot_thread(self):
        """ok-script's BitBlt capture only works on the thread that first captured, and connect captures a check frame."""
        bot = ThreadPoolExecutor(1)
        bot_thread = bot.submit(threading.get_ident).result()
        threads = []
        start = mock.Mock(side_effect=lambda **_: threads.append(threading.get_ident()) or True)
        og = SimpleNamespace(
            device_manager=SimpleNamespace(do_refresh=mock.Mock(), get_preferred_device=lambda: {"device": "windows", "connected": True}),
            app=SimpleNamespace(start_controller=SimpleNamespace(start_device=start)),
        )
        executor = SimpleNamespace(connected=lambda: bool(threads), get_all_tasks=lambda: [SimpleNamespace(enabled=False)], current_task=None,
                                   paused=False, submit=lambda run, name: SimpleNamespace(future=bot.submit(run)))
        with mock.patch.object(remote, "og", og), mock.patch.object(remote, "_executor", return_value=executor):
            remote.connect()
        bot.shutdown()
        self.assertEqual(threads, [bot_thread])

    def test_bridge_connect_refuses_a_game_that_is_not_running(self):
        """With `start_exe` off, the bridge's connect raises for a game that is not up, instead of asking ok-script to launch it."""
        start = mock.Mock(return_value=True)
        og = SimpleNamespace(
            device_manager=SimpleNamespace(do_refresh=mock.Mock(), get_preferred_device=lambda: {"device": "windows", "connected": False}),
            app=SimpleNamespace(start_controller=SimpleNamespace(start_device=start, start_exe=False)),
        )
        with mock.patch.object(remote, "og", og), mock.patch.object(remote, "_executor", return_value=SimpleNamespace(connected=lambda: False)):
            with self.assertRaises(RuntimeError):
                remote._ensure_device()
        start.assert_not_called()

    def test_ui_patches_find_their_ok_script_targets(self):
        """Each settings UI patch still finds what it patches in the installed ok-script, since a moved name silently turns it off."""
        for module in (sections, forms, order_list, start_lock, task_tabs, info_table, update_notes):
            for ui_module, name, attribute in module.TARGETS:
                with self.subTest(f"{module.__name__}: {ui_module}.{name}.{attribute}"):
                    self.assertTrue(hasattr(import_ui(ui_module, name), attribute))

    def test_run_order_dialog_finds_the_headings_it_renames(self):
        """The Edit List dialog's headings are renamed by matching ok-script's text, so a reworded heading silently keeps the old one."""
        source = inspect.getsource(import_ui("tasks.ModifyListDialog", "ModifyListDialog"))
        for heading in order_list.HEADINGS:
            with self.subTest(heading):
                self.assertIn(f'"{heading}"', source)

    def test_ui_patches_skip_rather_than_crash_when_ok_script_changes(self):
        """A moved setting, a renamed row attribute or a missing icon skips that one tweak, since a raise here stops the app starting."""
        section = GlobalConfig.NOTIFICATION_OPTION_NAME
        option = SimpleNamespace(config_type={})
        saved = {GlobalConfig.QQ_NOTIFICATION_ENABLED: True}
        forms.hide_settings(SimpleNamespace(config_options={section: option}, get_config=lambda name: saved))
        self.assertTrue(option.config_type[GlobalConfig.QQ_NOTIFICATION_ENABLED]["hidden"])
        self.assertFalse(saved[GlobalConfig.QQ_NOTIFICATION_ENABLED])
        moved_section = SimpleNamespace(config_options={}, get_config=lambda name: {})
        no_types = SimpleNamespace(config_options={section: SimpleNamespace(config_type=None)}, get_config=lambda name: {})
        cases = {
            "settings section gone": lambda: forms.hide_settings(moved_section),
            "settings section has no types": lambda: forms.hide_settings(no_types),
            "constant renamed": lambda: [mock.patch.object(forms, "HIDDEN_SETTINGS", {"NO_SUCH_SECTION": ("NO_SUCH_KEY",)}).start(),
                                         forms.hide_settings(moved_section)],
            "list row reshaped": lambda: forms.value_under_label(lambda row, *args, **kwargs: None)(SimpleNamespace()),
        }
        for name, case in cases.items():
            with self.subTest(name):
                case()
        mock.patch.stopall()
        self.assertTrue(two_tone("no-such-icon").isNull())

    def test_the_pc_window_never_keeps_a_capture_it_cannot_run(self):
        """The run bar prints the saved value as it is, so an emulator's "adb" showed beside the PC window."""
        cases = (("left over from an emulator", "windows", "adb", False, "BitBlt_RenderFull"),
                 ("an emulator captured by its window is left alone", "adb", "windows", False, "windows"))
        for why, kind, saved, has_wgc, expected in cases:
            with self.subTest(why), mock.patch.object(devices, "windows_graphics_available", return_value=has_wgc):
                manager = SimpleNamespace(config={"capture": saved}, windows_capture_config={"capture_method": ["WGC", "BitBlt_RenderFull"]},
                                          get_preferred_device=lambda: {"device": kind})
                used = []
                devices.naming_a_pc_method(lambda m: used.append(m.config["capture"]))(manager)
                self.assertEqual([expected], used)

    def test_the_update_card_lists_each_note_once(self):
        """The card listed the installed version's notes as part of every update, and again above "Update success"."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import pyappify
        from PySide6.QtWidgets import QApplication

        # Held on the class, since Qt needs the application to outlive the card.
        type(self).qt_app = QApplication.instance() or QApplication([])
        update_notes.apply()
        versions = [{"version": f"v{number}.0.0", "update_note": [f"note {number}"]} for number in (3, 2, 1)]
        # Why, the version updated from, the installed one, the picked one, what "Update success" lists, and what the card should show.
        cases = (("an update lists only what it adds", "v2.0.0", "v2.0.0", "v3.0.0", [], "\u2022 note 3"),
                 ("a downgrade lists only what it takes away", "v3.0.0", "v3.0.0", "v2.0.0", [], "\u2022 note 3"),
                 ("the page already lists the installed notes", "v2.0.0", "v3.0.0", "v3.0.0", ["note 3"], ""),
                 ("a fresh install has them nowhere else", "v3.0.0", "v3.0.0", "v3.0.0", [], "\u2022 note 3"))
        for why, started, installed, picked, listed, expected in cases:
            with self.subTest(why), mock.patch.multiple(pyappify, app_starting_version=started, app_version=installed, update_note=json.dumps(listed)):
                card = import_ui("about.UpdateCard", "UpdateCard")(installed, pyappify)
                card._apply_versions((True, versions))
                card.version_combo.setCurrentIndex([entry["version"] for entry in versions].index(picked))
                self.assertEqual(expected, card.notes_edit.toPlainText())

if __name__ == "__main__":
    unittest.main()
