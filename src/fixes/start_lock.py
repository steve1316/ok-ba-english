"""Grey out every other task's Run button while one task is running.

ok-script lets a second Run through and queues that task behind the running one, which only shows as a small "Waiting for" note,
so a click meant to switch tasks would wait silently and run later. Shortcuts and the MCP bridge start tasks without these buttons.
"""

from typing import Any
from typing import Callable

from ok import Logger
from ok import og

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched here, as `(module under ok.ui.qt, class, attribute)`.
TARGETS = [("tasks.tasks_page", "TaskRow", "refresh"), ("tasks.tasks_page", "TaskDetail", "refresh"),
           ("tasks.tasks_page", "TasksPage", "_on_task_event")]
# Tooltip on a locked Run button. One key with a placeholder, so it translates whatever task is running.
LOCKED_TEXT = "{task_name} is running. Stop it first."

# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


def _lock(button: Any, task: Any, unlocked_tooltip: str):
    """Grey out `button` if another task holds the executor, otherwise make sure it is clickable.

    Args:
        button: A task row's action button or the detail pane's Run button.
        task: The one-time task that `button` starts.
        unlocked_tooltip: The tooltip to show when `button` is not locked.
    """
    # A task that is itself running, queued or paused shows Stop or Resume, and those must stay clickable.
    blocker = None if task.enabled else next((other for other in task.executor.onetime_tasks if other is not task and other.enabled), None)
    button.setEnabled(blocker is None)
    button.setToolTip(og.app.tr(LOCKED_TEXT).format(task_name=og.app.tr(blocker.name)) if blocker else unlocked_tooltip)


def _locking_row(original: Callable) -> Callable:
    """Wrap `TaskRow.refresh` so a row's button is greyed out while another task holds the executor.

    Args:
        original: The unbound `refresh` being replaced.

    Returns:
        The replacement.
    """
    def refresh(self):
        """Draw the row as before, then lock or unlock its button.

        Args:
            self: The task row.
        """
        original(self)
        # Trigger rows have an on/off switch and no button.
        if not self.is_trigger and self.action_button is not None:
            # ok-script has just set the button's own tooltip, so that is the one to keep when unlocked.
            _lock(self.action_button, self.task, self.action_button.toolTip())

    return refresh


def _locking_detail(original: Callable) -> Callable:
    """Wrap `TaskDetail.refresh` so the Run button is greyed out while another task holds the executor.

    Args:
        original: The unbound `refresh` being replaced.

    Returns:
        The replacement.
    """
    def refresh(self):
        """Draw the pane as before, then lock or unlock Run.

        Args:
            self: The detail pane.
        """
        original(self)
        # The pane starts with no task, and its Run button is hidden for a trigger task.
        if self.task is not None and not self.is_trigger:
            _lock(self.run_button, self.task, "")

    return refresh


def _redrawing_every_row(original: Callable) -> Callable:
    """Wrap `TasksPage._on_task_event` so every row redraws when any task changes, not only the changed one.

    ok-script leaves the other rows to a one-second timer, which would leave their Run buttons clickable for that long.

    Args:
        original: The unbound `_on_task_event` being replaced.

    Returns:
        The replacement.
    """
    def on_task_event(self, task: Any = None):
        """Redraw every row by dropping the task, which is how ok-script asks for all of them.

        Args:
            self: The Tasks page.
            task: The task that changed, ignored.
        """
        original(self)

    return on_task_event


def apply():
    """Lock the other Run buttons while a task runs."""
    global _patched
    if _patched:
        return
    row = import_ui("tasks.tasks_page", "TaskRow")
    detail = import_ui("tasks.tasks_page", "TaskDetail")
    page = import_ui("tasks.tasks_page", "TasksPage")
    if row is None or detail is None or page is None:
        logger.warning("the Tasks page has changed shape, leaving the other Run buttons unlocked")
        return
    row.refresh = _locking_row(row.refresh)
    detail.refresh = _locking_detail(detail.refresh)
    page._on_task_event = _redrawing_every_row(page._on_task_event)
    _patched = True
