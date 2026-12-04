"""Open the Tasks page on one group's tab, and list that tab ahead of the other groups.

ok-script orders group tabs by whichever task registered first and reopens whichever tab was left open last. The Daily tab should
win both, and registration order cannot change to suit it, since shortcuts and scheduled tasks store a position in that list.
"""

import sys
from typing import Any
from typing import Callable

from ok import Logger

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched here, as `(module under ok.ui.qt, class, attribute)`. `task_groups` is a module function, so it is checked by call.
TARGETS = [("tasks.tasks_page", "TasksPage", "__init__"), ("tasks.tasks_page", "TasksPage", "set_filter"),
           ("tasks.tasks_page", "task_groups", "__call__")]

# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


def _listing_first(original: Callable, group: str) -> Callable:
    """Wrap `task_groups` so `group` comes first.

    Args:
        original: The `task_groups` function being replaced.
        group: The group's name.

    Returns:
        The replacement.
    """
    def task_groups(tasks: list) -> dict:
        """Return the same groups, with `group` moved to the front.

        Args:
            tasks: The tasks the page lists, passed through.

        Returns:
            Group name -> group icon, in tab order.
        """
        groups = original(tasks)
        return {group: groups[group], **groups} if group in groups else groups

    return task_groups


def _opening_on(original: Callable, key: str) -> Callable:
    """Wrap `TasksPage.__init__` so a new page starts on the tab `key`.

    Args:
        original: The unbound `__init__` being replaced.
        key: The tab's key.

    Returns:
        The replacement. Later rebuilds of the tabs keep whichever one is open by then.
    """
    def __init__(self, *args: Any, **kwargs: Any):
        """Build the page, then switch to the tab.

        Args:
            self: The Tasks page.
            *args: Passed through to the original.
            **kwargs: Passed through to the original.
        """
        original(self, *args, **kwargs)
        self.set_filter(key)

    return __init__


def apply(group: str):
    """Make `group` the tab the Tasks page lists first and opens on.

    Args:
        group: The group's name, as the tasks set it in `group_name`.
    """
    global _patched
    if _patched:
        return
    page = import_ui("tasks.tasks_page", "TasksPage")
    task_groups = import_ui("tasks.tasks_page", "task_groups")
    prefix = import_ui("tasks.tasks_page", "GROUP_PREFIX")
    if page is None or task_groups is None or prefix is None:
        logger.warning(f"the Tasks page has changed shape, leaving it to open on its last tab instead of {group}")
        return
    # The page calls `task_groups` through its own module, so that is where it is swapped.
    sys.modules[page.__module__].task_groups = _listing_first(task_groups, group)
    page.__init__ = _opening_on(page.__init__, prefix + group)
    _patched = True
