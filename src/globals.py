"""App-wide singleton that wires in the debug bridge, the device fixes and the settings UI patches at startup.

ok-script builds it once from `config['my_app']`, before the Settings page is built, which `forms` needs to hide its notifiers in
time. Each module's `apply()` is idempotent.
"""

import threading

from PySide6.QtCore import QObject

from src.bridge import remote
from src.fixes import devices
from src.fixes import forms
from src.fixes import info_table
from src.fixes import log_noise
from src.fixes import order_list
from src.fixes import sections
from src.fixes import shutdown
from src.fixes import start_lock
from src.fixes import task_tabs
from src.fixes import update_notes
from src.tasks.parts import DAILY_GROUP


class Globals(QObject):

    def __init__(self, exit_event: threading.Event):
        """Apply each startup fix and settings UI patch.

        Args:
            exit_event: ok-script's process-wide exit event, passed in by the framework.
        """
        super().__init__()
        log_noise.apply()
        remote.apply()
        devices.apply()
        shutdown.apply()
        forms.apply()
        sections.apply()
        order_list.apply()
        start_lock.apply()
        task_tabs.apply(DAILY_GROUP)
        info_table.apply()
        update_notes.apply()
