# -*- coding: utf-8 -*-
"""
Difficulty levels of the teaching, shown as background colours of menu items
(same code and colours as geoelec):

    GGC3 = Licence 3, GGC4 = Master 1, GGC5 = Master 2.

Qt style sheets cannot colour one ordinary menu item. The items stay
ordinary (native) menu items, so that their text and shortcut are aligned
with the other items of the menu; a proxy style of the menu paints the
background of the items that carry a level. level_item() marks an action,
level_submenu() the entry of a submenu (the submenu is coloured too). To
re-classify a feature, change its level where level_item() is called
(Pyrefra.py).
"""

from PyQt5 import QtGui, QtWidgets

#          level: (students, background colour, hover / border colour)
LEVELS = {
    "GGC3": ("Licence 3", "#dcf2d4", "#a9d99a"),   # green
    "GGC4": ("Master 1", "#d9e7fa", "#9fc0ec"),    # blue
    "GGC5": ("Master 2", "#fbdcd2", "#eea58f"),    # orange-red
}

LEVEL_PROPERTY = "teaching_level"


def label(level):
    return f"{level} ({LEVELS[level][0]})"


def menu_style(level):
    """Style sheet of a whole (sub)menu in the colour of `level`."""
    _, bg, hi = LEVELS[level]
    return (f"QMenu {{ background: {bg}; border: 1px solid {hi}; }}"
            f"QMenu::item {{ padding: 4px 22px 4px 22px; }}"
            f"QMenu::item:selected {{ background: {hi}; color: black; }}"
            "QMenu::item:disabled { color: #888; }")


class LevelMenuStyle(QtWidgets.QProxyStyle):
    """Menu style painting the background of the items with a level."""

    def drawControl(self, element, option, painter, widget=None):
        if element == QtWidgets.QStyle.CE_MenuItem and \
                isinstance(widget, QtWidgets.QMenu):
            action = widget.actionAt(option.rect.center())
            level = action.property(LEVEL_PROPERTY) if action else None
            if level in LEVELS:
                _, bg, hi = LEVELS[level]
                selected = (option.state & QtWidgets.QStyle.State_Selected
                            and option.state & QtWidgets.QStyle.State_Enabled)
                painter.fillRect(option.rect, QtGui.QColor(hi if selected
                                                           else bg))
        super().drawControl(element, option, painter, widget)


_STYLE = []


def _colour_menu(menu):
    """Give `menu` the level style (one shared instance)."""
    if not _STYLE:
        _STYLE.append(LevelMenuStyle())
    if menu.style() is not _STYLE[0]:
        menu.setStyle(_STYLE[0])
    menu.setToolTipsVisible(True)


def _mark(action, level):
    tip = action.toolTip()
    own_tip = tip and tip != action.text().replace("&", "")
    action.setProperty(LEVEL_PROPERTY, level)
    action.setText(f"{action.text()}   [{level}]")
    action.setToolTip((tip + "\n" if own_tip else "")
                      + f"Level {label(level)}")


def level_submenu(menu, submenu, level):
    """
    Show the submenu entry of `menu` in the colour of `level`, and the
    submenu itself in that colour.
    """
    submenu.setStyleSheet(menu_style(level))
    _colour_menu(menu)
    action = submenu.menuAction()
    _mark(action, level)
    return action


def level_item(menu, action, level, window=None):
    """
    Show `action` of `menu` in the colour of `level`, at the same place.
    Returns the action.
    """
    _colour_menu(menu)
    _mark(action, level)
    return action
