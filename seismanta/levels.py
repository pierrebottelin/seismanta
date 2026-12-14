# -*- coding: utf-8 -*-
"""
Difficulty levels of the teaching, shown as background colours of menu items
(same code and colours as geoelec):

    GGC3 = Licence 3, GGC4 = Master 1, GGC5 = Master 2.

Qt style sheets cannot colour one ordinary menu item: level_item() replaces
it in its menu by a coloured item (QWidgetAction) that triggers the original
action; level_submenu() does the same for a submenu entry, which opens the
submenu (coloured too) on hover or click. The original action stays in the window, so its shortcut still
works, and its enabled state is followed. To re-classify a feature, change
its level where level_item() is called (Pyrefra.py).
"""

from PyQt5 import QtCore, QtWidgets

#          level: (students, background colour, hover / border colour)
LEVELS = {
    "GGC3": ("Licence 3", "#dcf2d4", "#a9d99a"),   # green
    "GGC4": ("Master 1", "#d9e7fa", "#9fc0ec"),    # blue
    "GGC5": ("Master 2", "#fbdcd2", "#eea58f"),    # orange-red
}


def label(level):
    return f"{level} ({LEVELS[level][0]})"


def _button(text, level, tooltip=""):
    """Flat button in the colour of `level`, used as a menu item."""
    _, bg, hi = LEVELS[level]
    button = QtWidgets.QPushButton(f"{text}   [{level}]")
    button.setFlat(True)
    button.setToolTip((tooltip + "\n" if tooltip else "")
                      + f"Level {label(level)}")
    button.setStyleSheet(
        f"QPushButton {{ background: {bg}; padding: 4px 10px 4px 22px;"
        " text-align: left; border: none; }"
        f"QPushButton:hover {{ background: {hi}; }}"
        "QPushButton:disabled { color: #888; }")
    return button


def menu_style(level):
    """Style sheet of a whole (sub)menu in the colour of `level`."""
    _, bg, hi = LEVELS[level]
    return (f"QMenu {{ background: {bg}; border: 1px solid {hi}; }}"
            f"QMenu::item {{ padding: 4px 22px 4px 22px; }}"
            f"QMenu::item:selected {{ background: {hi}; color: black; }}"
            "QMenu::item:disabled { color: #888; }")


class _HoverOpener(QtCore.QObject):
    """Opens a submenu when the mouse enters its coloured entry."""

    def __init__(self, button, open_menu):
        super().__init__(button)
        self.open_menu = open_menu

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Enter:
            self.open_menu()
        return False


def level_submenu(menu, submenu, level):
    """
    Show the submenu entry of `menu` in the colour of `level`, and the
    submenu itself in that colour. The coloured entry opens the submenu on
    its right when hovered or clicked.
    """
    submenu.setStyleSheet(menu_style(level))
    item = QtWidgets.QWidgetAction(menu)
    button = _button(submenu.title() + "  ▸", level)

    def open_menu():
        if not submenu.isVisible():
            submenu.popup(button.mapToGlobal(
                QtCore.QPoint(button.width(), 0)))

    button.clicked.connect(open_menu)
    button.installEventFilter(_HoverOpener(button, open_menu))
    # a choice in the submenu closes the parent menu too (the submenu is
    # opened by hand, so QMenu.triggered is not emitted: use its actions)
    for act in submenu.actions():
        act.triggered.connect(
            lambda _=False: QtCore.QTimer.singleShot(0, menu.close))
    item.setDefaultWidget(button)
    item.button = button
    item.submenu = submenu
    menu.insertAction(submenu.menuAction(), item)
    menu.removeAction(submenu.menuAction())
    return item


def level_item(menu, action, level, window=None):
    """
    Show `action` of `menu` in the colour of `level`, at the same place.

    Returns the new QWidgetAction (its button: .button).
    """
    item = QtWidgets.QWidgetAction(menu)
    text = action.text()
    shortcut = action.shortcut().toString()
    if shortcut:
        text += f"  ({shortcut})"
    tip = action.toolTip()
    button = _button(text, level, tip if tip != action.text() else "")

    def clicked():
        menu.close()
        action.trigger()

    button.clicked.connect(clicked)
    action.changed.connect(lambda: button.setEnabled(action.isEnabled()))
    button.setEnabled(action.isEnabled())
    item.setDefaultWidget(button)
    item.button = button
    menu.insertAction(action, item)
    menu.removeAction(action)
    # keep the shortcut alive once the action is no longer in a menu
    (window or menu.window()).addAction(action)
    return item
