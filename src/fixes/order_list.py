"""Make a list row's Edit List dialog read as an order: help on top, numbered draggable rows, plainer headings and arrows in the row.

ok-script's Edit List dialog has no room for help, labels its panels "Available Options" and "Selected Options", and moves rows only
with Move Up and Move Down. A row sets `list_help` in its `config_type` entry, such as Daily Run's Run order, to opt in.
"""

from typing import Any
from typing import Callable

from PySide6.QtCore import QPointF
from PySide6.QtCore import QRect
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QAbstractItemView
from PySide6.QtWidgets import QStyledItemDelegate
from ok import Logger
from ok import og
from ok.ui.qt.kit.theme import theme

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched or relied on here, as `(module under ok.ui.qt, class, attribute)`. A drag calls the dialog's `update_list_actions`
# so Move Up and Move Down follow the moved row.
TARGETS = [("tasks.config_form", "ConfigForm", "_create_config_widget"), ("tasks.config_editors", "ListEditor", "open_dialog"),
           ("tasks.config_editors", "ListEditor", "update_value"), ("tasks.ModifyListDialog", "ModifyListDialog", "update_list_actions"),
           ("kit.labels", "Label", "setText")]
# The `config_type` key that opts a list row in, holding the help text.
LIST_HELP = "list_help"
# The `config_type` key holding the row's own wording for `HEADINGS`, in the same order.
LIST_HEADINGS = "list_headings"
# ok-script's panel title, its caption and the chosen list's title, matched by text.
HEADINGS = ("Available Options", "Click an option to add it.", "Selected Options")
# The widths of the options panel and the chosen list. ok-script's 2:1 leaves the list being edited a third of the dialog.
PANEL_STRETCH = (4, 5)
# Room left inside each chosen row for the step number on the left and the drag grip on the right, in pixels.
ROW_LEFT = 40
ROW_RIGHT = 30
ROW_STYLE = f"QListWidget#featureList::item {{ padding-left: {ROW_LEFT}px; padding-right: {ROW_RIGHT}px; }}"
# The step number's circle and its gap from the row's edge, in pixels, and the number's size against the row's text.
BADGE_SIZE = 20
BADGE_LEFT = 10
BADGE_TEXT_SCALE = 0.85
# The drag grip's two columns of three dots: the first column's distance in from the row's right edge, the dot spacing and radius, in pixels.
GRIP_INSET = 18
GRIP_GAP = 5
GRIP_DOT = 1.3
# Keeps a name, and a name with the arrow after it, on one line when a long Run order wraps.
NBSP = "\u00a0"
ARROW = "\u2192"

# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


def joined_by_arrows(names: list[str]) -> str:
    """Join the chosen names into one sequence that wraps only between names, each line ending on an arrow.

    Args:
        names: The row's list as shown, from its config.

    Returns:
        The names joined by arrows.
    """
    return f"{NBSP}{ARROW} ".join(name.replace(" ", NBSP) for name in names)


class OrderedRows(QStyledItemDelegate):
    """Paint each chosen row's step number and a drag grip, in the room `ROW_STYLE` leaves."""

    def paint(self, painter: QPainter, option: Any, index: Any):
        """Draw the row as usual, then its number and grip.

        Args:
            painter: The list's painter.
            option: The row's style option from the list.
            index: The row's model index.
        """
        super().paint(painter, option, index)
        rect = option.rect
        middle = rect.center().y()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        badge = QRect(rect.left() + BADGE_LEFT, middle - BADGE_SIZE // 2, BADGE_SIZE, BADGE_SIZE)
        painter.setPen(theme.color("border_strong"))
        painter.drawEllipse(badge)
        font = painter.font()
        font.setPointSizeF(font.pointSizeF() * BADGE_TEXT_SCALE)
        painter.setFont(font)
        painter.setPen(theme.color("text_secondary"))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(index.row() + 1))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.color("text_disabled"))
        for dot in range(6):
            column, line = divmod(dot, 3)
            painter.drawEllipse(QPointF(rect.right() - GRIP_INSET + column * GRIP_GAP, middle + (line - 1) * GRIP_GAP), GRIP_DOT, GRIP_DOT)
        painter.restore()


def marking_list_help(original: Callable) -> Callable:
    """Wrap `ConfigForm._create_config_widget` so a row built from a type with `list_help` carries it, which it never sees itself.

    Args:
        original: The unbound `_create_config_widget` being replaced.

    Returns:
        The replacement.
    """
    def _create_config_widget(self, key: str, value: Any) -> Any:
        """Build the row, then copy the help and headings onto it and redraw its value with arrows.

        Args:
            self: The settings card building the row.
            key: The row's config key.
            value: The row's saved value.

        Returns:
            The row.
        """
        widget = original(self, key, value)
        the_type = (self.config_type or {}).get(key)
        if isinstance(the_type, dict) and the_type.get(LIST_HELP):
            widget.list_help = the_type[LIST_HELP]
            widget.list_headings = the_type.get(LIST_HEADINGS, ())
            widget.update_value()
        return widget

    return _create_config_widget


def showing_arrows(original: Callable) -> Callable:
    """Wrap `ListEditor.update_value` so a row with help shows its list as a sequence of arrows instead of commas.

    Args:
        original: The unbound `update_value` being replaced.

    Returns:
        The replacement.
    """
    def update_value(self):
        """Show the value, joined by arrows for a row with help.

        Args:
            self: The list row.
        """
        original(self)
        # `forms.py` wraps this too, to hide an empty value. Either order works, since an empty list joins to empty text either way.
        if getattr(self, "list_help", ""):
            self.list_label.setText(joined_by_arrows([og.app.tr(item) for item in self.config.get(self.key) or []]))

    return update_value


def explaining(original: Callable, dialog_class: type, label_class: type) -> Callable:
    """Wrap `ListEditor.open_dialog` so a row with help opens the same dialog reworked to read as an order.

    Args:
        original: The unbound `open_dialog` being replaced.
        dialog_class: ok-script's `ModifyListDialog`.
        label_class: ok-script's kit `Label`.

    Returns:
        The replacement.
    """
    def open_dialog(self):
        """Open the dialog with help, headings, numbered draggable rows and a wider list for a row with help, or the usual one otherwise.

        Args:
            self: The list row whose Modify button was clicked.
        """
        help_text = getattr(self, "list_help", "")
        if not help_text:
            original(self)
            return
        dialog = dialog_class(self.config.get(self.key), self.window(), options_available=self.options_available,
                              allow_duplication=self.allow_duplication)
        try:
            panels = dialog.body.itemAt(dialog.body.count() - 1).layout()
            for slot, stretch in enumerate(PANEL_STRETCH):
                panels.setStretch(slot, stretch)
            dialog.body.insertWidget(0, label_class(help_text, "caption", dialog.panel, word_wrap=True))
            renames = {dialog.tr(heading): wording for heading, wording in zip(HEADINGS, self.list_headings)}
            for label in dialog.panel.findChildren(label_class):
                if label.text() in renames:
                    label.setText(renames[label.text()])
            rows = dialog.list_widget
            rows.setStyleSheet(ROW_STYLE)
            rows.setItemDelegate(OrderedRows(rows))
            rows.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            rows.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
            rows.model().rowsMoved.connect(dialog.update_list_actions)
            # A row's number follows its place, so a drag renumbers every row.
            rows.model().rowsMoved.connect(rows.viewport().update)
        except AttributeError as error:
            logger.warning(f"the Edit List dialog has changed shape, opening it without all of its order cues: {error}")
        dialog.list_modified.connect(self._list_modified)
        dialog.exec()

    return open_dialog


def apply():
    """Patch the settings form and list rows so a row with `list_help` reads as an order, in its row and in its Edit List dialog."""
    global _patched
    if _patched:
        return
    config_form = import_ui("tasks.config_form", "ConfigForm")
    list_editor = import_ui("tasks.config_editors", "ListEditor")
    dialog_class = import_ui("tasks.ModifyListDialog", "ModifyListDialog")
    label_class = import_ui("kit.labels", "Label")
    if None in (config_form, list_editor, dialog_class, label_class):
        logger.warning("list rows have changed shape, leaving the Edit List dialog as ok-script draws it")
        return
    config_form._create_config_widget = marking_list_help(config_form._create_config_widget)
    list_editor.update_value = showing_arrows(list_editor.update_value)
    list_editor.open_dialog = explaining(list_editor.open_dialog, dialog_class, label_class)
    _patched = True
