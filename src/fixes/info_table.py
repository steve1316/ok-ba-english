"""Draw the Tasks page's Info table without column titles, with rows tall enough for their text.

ok-script fixes every row at one height, which cuts a long result off, and its `Info` / `Value` titles say nothing the rows do not.
"""

from typing import Any
from typing import Callable

from ok import Logger

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched here, as `(module under ok.ui.qt, class, attribute)`.
TARGETS = [("tasks.tasks_page", "TaskDetail", "_fill_info")]

# Set once the patch is in, so a second `apply` changes nothing.
_patched = False


def _fitting(original: Callable) -> Callable:
    """Wrap `TaskDetail._fill_info` to hide the column titles and grow each row to fit its text, never below ok-script's height.

    ok-script fills the table whenever it is shown, so the titles are gone before it is ever seen.

    Args:
        original: The unbound `_fill_info` being replaced.

    Returns:
        The replacement.
    """
    def fill_info(self, *args: Any, **kwargs: Any):
        """Fill the table as before, then hide the titles and fit the rows.

        Args:
            self: The detail pane.
            *args: Passed through to the original.
            **kwargs: Passed through to the original.
        """
        original(self, *args, **kwargs)
        table = self.info_table
        table.horizontalHeader().hide()
        # ok-script's own row height. A one-line row keeps it, so only rows with more to say grow.
        floor = table.verticalHeader().defaultSectionSize()
        for row in range(table.rowCount()):
            table.setRowHeight(row, max(floor, table.sizeHintForRow(row)))

    return fill_info


def apply():
    """Tidy the Info table on the Tasks page's detail pane."""
    global _patched
    if _patched:
        return
    detail = import_ui("tasks.tasks_page", "TaskDetail")
    if detail is None:
        logger.warning("the Tasks page has changed shape, leaving the Info table as it is")
        return
    detail._fill_info = _fitting(detail._fill_info)
    _patched = True
