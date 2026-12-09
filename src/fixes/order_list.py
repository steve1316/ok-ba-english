"""Make a list row's Edit List dialog read as an order: help on top, numbered draggable rows, plainer headings and arrows in the row.

ok-script's Edit List dialog has no room for help, labels its panels "Available Options" and "Selected Options", and moves rows only
with Move Up and Move Down. A row sets `list_help` in its `config_type` entry, such as Daily Run's Run Order, to opt in. `list_off` adds
a Disable button per row, and `list_runs` an Adjust Runs button and a count per row, each saved in a hidden setting.
"""

from html import escape
from typing import Any
from typing import Callable

from PySide6.QtCore import QPointF
from PySide6.QtCore import QRect
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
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
           ("kit.labels", "Label", "setText"), ("kit.buttons", "Button", "setText"), ("kit.dialogs", "Dialog", "exec"), ("kit.inputs", "NumberBox", "value")]
# The `config_type` key that opts a list row in, holding the help text.
LIST_HELP = "list_help"
# The `config_type` key holding the row's own wording for `HEADINGS`, in the same order.
LIST_HEADINGS = "list_headings"
# The `config_type` key naming the hidden setting that saves which rows are disabled, as their positions in the list.
LIST_OFF = "list_off"
# The `config_type` key naming the hidden setting that saves each row's runs, in the same order as the list.
LIST_RUNS = "list_runs"
# Marks a disabled row on its list item, so the mark moves with the row.
OFF_ROLE = Qt.ItemDataRole.UserRole + 1
# A row's runs on its list item, so the count moves with the row. A row added in the dialog starts at `NEW_RUNS`, and 0 means all the AP.
RUNS_ROLE = Qt.ItemDataRole.UserRole + 2
NEW_RUNS = 1
# The most runs Adjust Runs offers.
MAX_RUNS = 99
# Room kept at the right of a row for its runs, in pixels, when the list has them.
RUNS_ROOM = 70
# ok-script's panel title, its caption and the chosen list's title, matched by text.
HEADINGS = ("Available Options", "Click an option to add it.", "Selected Options")
# The widths of the options panel and the chosen list. ok-script's 2:1 leaves the list being edited a third of the dialog.
PANEL_STRETCH = (4, 5)
# Room left inside each chosen row for the step number on the left and the drag grip on the right, in pixels.
ROW_LEFT = 40
ROW_RIGHT = 30
# How far Qt insets a row's own text past its padding, and the margin the theme leaves under a row. A disabled name is drawn to match.
TEXT_INSET = 3
ROW_GAP = 2
ROW_STYLE = f"QListWidget#featureList::item {{ padding-left: {ROW_LEFT}px; padding-right: {ROW_RIGHT}px; }}"
# The step number's circle and its gap from the row's edge, in pixels, and the number's size against the row's text.
BADGE_SIZE = 20
BADGE_LEFT = 10
BADGE_TEXT_SCALE = 0.85
# The drag grip's two columns of three dots: the first column's distance in from the row's right edge, the dot spacing and radius, in pixels.
GRIP_INSET = 18
GRIP_GAP = 5
GRIP_DOT = 1.3
# Gap between a row's runs and its drag grip, in pixels.
RUNS_GAP = 8
# Keeps a name, and a name with the arrow after it, on one line when a long Run Order wraps.
NBSP = "\u00a0"
ARROW = "\u2192"

# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


def runs_text(runs: int) -> str:
    """Name a row's runs the way the list shows them.

    Args:
        runs: The row's saved runs.

    Returns:
        "x5" for 5 runs, and "All AP" for 0.
    """
    return f"x{runs}" if runs else "All AP"


def joined_by_arrows(names: list[str], off: list[int] | None = None, runs: list[int] | None = None) -> str:
    """Join the chosen names into one sequence that wraps only between names, each line ending on an arrow.

    Args:
        names: The row's list as shown, from its config.
        off: The positions of the disabled names, from the row's hidden setting.
        runs: The runs of each name from the row's hidden setting, shown after it. None for a list without runs.

    Returns:
        The names joined by arrows, as rich text with the disabled ones in red when there are any.
    """
    if runs is not None:
        names = [f"{name} {runs_text(runs[position] if position < len(runs) else NEW_RUNS)}" for position, name in enumerate(names)]
    shown = [name.replace(" ", NBSP) for name in names]
    disabled = {position for position in off or [] if position < len(shown)}
    if disabled:
        red = theme.color("danger").name()
        shown = [f'<span style="color:{red}">{escape(name)}</span>' if position in disabled else escape(name) for position, name in enumerate(shown)]
    return f"{NBSP}{ARROW} ".join(shown)


class OrderedRows(QStyledItemDelegate):
    """Paint each chosen row's step number and a drag grip, in the room `ROW_STYLE` leaves, and a disabled row's name in red."""

    def initStyleOption(self, option: Any, index: Any):
        """Blank a disabled row's text, since the theme's stylesheet would draw it in the usual colour. `paint` draws it instead.

        Args:
            option: The row's style option, filled in here.
            index: The row's model index.
        """
        super().initStyleOption(option, index)
        if index.data(OFF_ROLE):
            option.text = ""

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
        if index.data(OFF_ROLE):
            painter.setPen(theme.color("danger"))
            painter.drawText(rect.adjusted(ROW_LEFT + TEXT_INSET, 0, -ROW_RIGHT, -ROW_GAP), Qt.AlignmentFlag.AlignVCenter, index.data())
        badge = QRect(rect.left() + BADGE_LEFT, middle - BADGE_SIZE // 2, BADGE_SIZE, BADGE_SIZE)
        painter.setPen(theme.color("border_strong"))
        painter.drawEllipse(badge)
        full = painter.font()
        font = QFont(full)
        # The theme sizes fonts in pixels, which leaves the point size at -1.
        if font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() * BADGE_TEXT_SCALE)
        else:
            font.setPixelSize(max(1, round(font.pixelSize() * BADGE_TEXT_SCALE)))
        painter.setFont(font)
        painter.setPen(theme.color("text_secondary"))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(index.row() + 1))
        painter.setFont(full)
        if index.data(RUNS_ROLE) is not None:
            painter.setPen(theme.color("text_secondary"))
            painter.drawText(rect.adjusted(0, 0, -(ROW_RIGHT + RUNS_GAP), 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                             runs_text(index.data(RUNS_ROLE)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.color("text_disabled"))
        for dot in range(6):
            column, line = divmod(dot, 3)
            painter.drawEllipse(QPointF(rect.right() - GRIP_INSET + column * GRIP_GAP, middle + (line - 1) * GRIP_GAP), GRIP_DOT, GRIP_DOT)
        painter.restore()


def button_column(dialog: Any) -> Any:
    """Find the column of buttons beside the chosen list: Move Up, Move Down and Remove.

    Args:
        dialog: The open `ModifyListDialog`.

    Returns:
        The column's layout, to insert buttons into.
    """
    # The options panel, then the list's column, its list-and-buttons row and the buttons.
    panels = dialog.body.itemAt(dialog.body.count() - 1).layout()
    return panels.itemAt(1).layout().itemAt(1).layout().itemAt(1).layout()


def ask_runs(parent: Any, name: str, runs: int) -> int | None:
    """Ask for a row's runs in a small dialog of the app's own.

    Args:
        parent: The open `ModifyListDialog`, which the question sits over.
        name: The row's name, shown in the question.
        runs: The row's runs now, filled in.

    Returns:
        The new runs, or None when the dialog was cancelled.
    """
    dialog_class, number_class = import_ui("kit.dialogs", "Dialog"), import_ui("kit.inputs", "NumberBox")
    if None in (dialog_class, number_class):
        return None
    question = dialog_class(parent, f"Runs for {name}", "0 sweeps as many times as your AP allows, so every stage after it in the list has none left.")
    box = number_class(runs, 0, MAX_RUNS, parent=question.panel)
    question.body.addWidget(box)
    return box.value() if question.exec() else None


def add_runs(dialog: Any, button_class: type, runs: list[int]):
    """Give each row its runs and put an Adjust Runs button under Remove, which sets the selected row's.

    Args:
        dialog: The open `ModifyListDialog`.
        button_class: ok-script's kit `Button`.
        runs: The runs of each row in order, from the row's hidden setting. A row it does not reach starts at `NEW_RUNS`.
    """
    rows = dialog.list_widget
    rows.setStyleSheet(ROW_STYLE.replace(f"{ROW_RIGHT}px", f"{ROW_RIGHT + RUNS_ROOM}px"))
    for position in range(rows.count()):
        rows.item(position).setData(RUNS_ROLE, runs[position] if position < len(runs) else NEW_RUNS)

    def start_new(_parent: Any, first: int, last: int):
        """Give a row just added from the options its starting runs.

        Args:
            _parent: The model's parent index, unused.
            first: The first new row.
            last: The last new row.
        """
        for position in range(first, last + 1):
            if rows.item(position).data(RUNS_ROLE) is None:
                rows.item(position).setData(RUNS_ROLE, NEW_RUNS)

    rows.model().rowsInserted.connect(start_new)
    button = button_class(dialog.tr("Adjust Runs"), "pen", "subtle", parent=dialog.panel)
    actions = button_column(dialog)
    actions.insertWidget(actions.indexOf(dialog.remove_button) + 1, button)

    def adjust():
        """Ask for the selected row's runs and save them on the row."""
        item = rows.currentItem()
        if item is None:
            return
        asked = ask_runs(dialog, item.text(), item.data(RUNS_ROLE))
        if asked is not None:
            item.setData(RUNS_ROLE, int(asked))
            rows.viewport().update()

    def refresh():
        """Grey the button out with no row selected."""
        button.setEnabled(rows.currentItem() is not None)

    button.clicked.connect(adjust)
    rows.currentRowChanged.connect(lambda _: refresh())
    rows.itemSelectionChanged.connect(refresh)
    refresh()


def add_toggle(dialog: Any, button_class: type, off: list[int]):
    """Mark the disabled rows and put a Disable / Enable button under Remove, which flips the selected row.

    Args:
        dialog: The open `ModifyListDialog`.
        button_class: ok-script's kit `Button`.
        off: The positions of the rows that are disabled, from the row's hidden setting.
    """
    rows = dialog.list_widget
    for position in off:
        if position < rows.count():
            rows.item(position).setData(OFF_ROLE, True)
    button = button_class(dialog.tr("Disable"), "power", "subtle", parent=dialog.panel)
    actions = button_column(dialog)
    actions.insertWidget(actions.indexOf(dialog.remove_button) + 1, button)

    def refresh():
        """Name the button after what it would do to the selected row, greyed out with none."""
        item = rows.currentItem()
        button.setEnabled(item is not None)
        button.setText(dialog.tr("Enable" if item is not None and item.data(OFF_ROLE) else "Disable"))

    def flip():
        """Disable the selected row, or enable it again."""
        item = rows.currentItem()
        if item is not None:
            item.setData(OFF_ROLE, not item.data(OFF_ROLE))
            refresh()

    button.clicked.connect(flip)
    rows.currentRowChanged.connect(lambda _: refresh())
    rows.itemSelectionChanged.connect(refresh)
    refresh()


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
            widget.list_off = the_type.get(LIST_OFF, "")
            widget.list_runs = the_type.get(LIST_RUNS, "")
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
            off = self.config.get(self.list_off) if self.list_off else None
            runs = (self.config.get(self.list_runs) or []) if self.list_runs else None
            self.list_label.setText(joined_by_arrows([og.app.tr(item) for item in self.config.get(self.key) or []], off, runs))

    return update_value


def explaining(original: Callable, dialog_class: type, label_class: type, button_class: type) -> Callable:
    """Wrap `ListEditor.open_dialog` so a row with help opens the same dialog reworked to read as an order.

    Args:
        original: The unbound `open_dialog` being replaced.
        dialog_class: ok-script's `ModifyListDialog`.
        label_class: ok-script's kit `Label`.
        button_class: ok-script's kit `Button`.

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
            if self.list_off:
                add_toggle(dialog, button_class, self.config.get(self.list_off) or [])
            if self.list_runs:
                add_runs(dialog, button_class, self.config.get(self.list_runs) or [])
        except AttributeError as error:
            logger.warning(f"the Edit List dialog has changed shape, opening it without all of its order cues: {error}")
        dialog.list_modified.connect(self._list_modified)

        def save_off():
            """Save which rows are disabled and redraw the row. Runs after Confirm has saved the list, and never on Cancel."""
            rows = dialog.list_widget
            self.config[self.list_off] = [position for position in range(rows.count()) if rows.item(position).data(OFF_ROLE)]
            self.update_value()

        def save_runs():
            """Save each row's runs in list order and redraw the row. Runs after Confirm has saved the list, and never on Cancel."""
            rows = dialog.list_widget
            self.config[self.list_runs] = [rows.item(position).data(RUNS_ROLE) for position in range(rows.count())]
            self.update_value()

        if self.list_off:
            dialog.accepted.connect(save_off)
        if self.list_runs:
            dialog.accepted.connect(save_runs)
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
    button_class = import_ui("kit.buttons", "Button")
    if None in (config_form, list_editor, dialog_class, label_class, button_class):
        logger.warning("list rows have changed shape, leaving the Edit List dialog as ok-script draws it")
        return
    config_form._create_config_widget = marking_list_help(config_form._create_config_widget)
    list_editor.update_value = showing_arrows(list_editor.update_value)
    list_editor.open_dialog = explaining(list_editor.open_dialog, dialog_class, label_class, button_class)
    _patched = True
