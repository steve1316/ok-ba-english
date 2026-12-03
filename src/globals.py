"""App-wide singleton that wires in the debug bridge and the device fixes at startup.

ok-script builds it once from `config['my_app']`. Each module's `apply()` is idempotent, and none depends on another's order.
"""

import threading

from PySide6.QtCore import QObject

from src.bridge import remote
from src.fixes import devices
from src.fixes import shutdown


class Globals(QObject):

    def __init__(self, exit_event: threading.Event):
        """Apply each startup fix.

        Args:
            exit_event: ok-script's process-wide exit event, passed in by the framework.
        """
        super().__init__()
        remote.apply()
        devices.apply()
        shutdown.apply()
