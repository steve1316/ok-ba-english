"""Draw the Tasks page's Info table without column titles, with rows tall enough for their text and colored by how a part ended.

ok-script fixes every row at one height, which cuts a long result off, and its `Info` / `Value` titles say nothing the rows do not.
"""

from types import SimpleNamespace
from typing import Any
from typing import Callable

from ok import Logger
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched here, as `(module under ok.ui.qt, class, attribute)`.
TARGETS = [("tasks.tasks_page", "TaskDetail", "_fill_info"), ("tasks.tasks_page", "TaskDetail", "_has_info")]

# What a value starts with once a part has ended or is disabled, and the color its row's name then takes: green, grey, red and red.
ENDED_COLORS = {"Done in ": "#3ddc84", "Skipped in ": "#8f9199", "Failed in ": "#ff6b6b", "Disabled": "#ff6b6b"}

# Set once the patch is in, so a second `apply` changes nothing.
_patched = False


def _fitting(original: Callable) -> Callable:
    """Wrap `TaskDetail._fill_info` to hide the column titles, grow each row to fit its text, never below ok-script's height, and color the ended parts.

    ok-script fills the table whenever it is shown, so the titles are gone before it is ever seen.

    Args:
        original: The unbound `_fill_info` being replaced.

    Returns:
        The replacement.
    """
    def fill_info(self, *args: Any, **kwargs: Any):
        """Fill the table as before, then hide the titles, fit the rows and color their names.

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
            name, value = table.item(row, 0), table.item(row, 1)
            if name is None or value is None:
                continue
            color = next((color for start, color in ENDED_COLORS.items() if value.text().startswith(start)), None)
            # None puts back the theme's own color, since the table's items are reused from one task to the next.
            name.setData(Qt.ItemDataRole.ForegroundRole, QColor(color) if color else None)

    return fill_info


def preview_of(task: Any) -> dict:
    """Read the rows a task offers for before it has any of its own.

    Args:
        task: The detail pane's task, or None with none selected.

    Returns:
        Its `info_preview` while its info is empty, otherwise nothing. Nothing for a task without one.
    """
    preview = getattr(task, "info_preview", None)
    return preview() if preview and not task.info else {}


def _previewing(original: Callable) -> Callable:
    """Wrap `TaskDetail._fill_info` to show a task's preview rows while it has none of its own.

    Args:
        original: The unbound `_fill_info` being replaced.

    Returns:
        The replacement.
    """
    def fill_info(self, *args: Any, **kwargs: Any):
        """Fill the table from the preview, or as before.

        Args:
            self: The detail pane.
            *args: Passed through to the original.
            **kwargs: Passed through to the original.
        """
        task = self.task
        rows = preview_of(task)
        if not rows:
            original(self, *args, **kwargs)
            return
        # The original reads only `task.info`, so a stand-in shows the rows without writing them into the task.
        self.task = SimpleNamespace(info=rows)
        try:
            original(self, *args, **kwargs)
        finally:
            self.task = task

    return fill_info


def _always_there(original: Callable) -> Callable:
    """Wrap `TaskDetail._has_info` so a task with preview rows keeps its Info tab before it has run.

    Args:
        original: The unbound `_has_info` being replaced.

    Returns:
        The replacement.
    """
    def has_info(self) -> bool:
        """Say whether to show the Info tab.

        Args:
            self: The detail pane.

        Returns:
            True when ok-script would show it, or the task has preview rows.
        """
        return original(self) or bool(preview_of(self.task))

    return has_info


def apply():
    """Tidy the Info table on the Tasks page's detail pane."""
    global _patched
    if _patched:
        return
    detail = import_ui("tasks.tasks_page", "TaskDetail")
    if detail is None:
        logger.warning("the Tasks page has changed shape, leaving the Info table as it is")
        return
    detail._fill_info = _fitting(_previewing(detail._fill_info))
    detail._has_info = _always_there(detail._has_info)
    _patched = True
