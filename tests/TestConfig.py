"""Check that the app config points at real code: every registered task imports, and every bridge command exists.

Both break silently otherwise - a bad task path only fails when the GUI loads it, and a bridge command missing from
`remote.py` only fails when the MCP tool is called.
"""

import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ok import BaseTask

from src.bridge import remote
from src.config import config


class TestConfig(unittest.TestCase):

    def test_registered_tasks_import(self):
        """Each `[module, class]` in the task lists resolves to a `BaseTask` subclass."""
        for module_name, class_name in config["onetime_tasks"] + config["trigger_tasks"]:
            with self.subTest(task=class_name):
                cls = getattr(importlib.import_module(module_name), class_name)
                self.assertTrue(issubclass(cls, BaseTask))

    def test_both_targets_configured(self):
        """The Steam window and the Android package are both set, so neither target is dropped by a config edit."""
        self.assertIn("BlueArchive.exe", config["windows"]["exe"])
        self.assertIn("com.nexon.bluearchive", config["adb"]["packages"])

    def test_bridge_commands_exist(self):
        """Every name in `remote.COMMANDS` is a function the HTTP handler can dispatch to."""
        for name in remote.COMMANDS:
            with self.subTest(command=name):
                self.assertTrue(callable(getattr(remote, name, None)))


if __name__ == "__main__":
    unittest.main()
