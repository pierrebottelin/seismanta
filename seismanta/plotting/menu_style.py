# -*- coding: utf-8 -*-
"""
Menu bar style with one menu title highlighted: blue background, white bold
text and a "play" triangle in front (the Windows style ignores the font and
the colours of single menu actions).

Contains the following Class:
    HighlightMenuBarStyle
and the function highlight_menu_title.
"""

from PyQt5 import QtCore, QtGui, QtWidgets

COLOR = "#24527a"          # deep steel blue, as the buttons of the windows
COLOR_HOVER = "#3d7ab0"    # lighter blue under the mouse or when open
ICON_WIDTH = 14            # play triangle + gap before the text
PADDING = 10               # extra width on both sides of the title


class HighlightMenuBarStyle(QtWidgets.QProxyStyle):
    """Draws the menu bar title `title` highlighted."""

    def __init__(self, title, base_style_name=None, color=COLOR,
                 color_hover=COLOR_HOVER):
        # QProxyStyle owns its base style: give it a copy of the style of the
        # application by name, never the application style object itself
        super().__init__(base_style_name)
        self.title = title
        self.color = QtGui.QColor(color)
        self.color_hover = QtGui.QColor(color_hover)

    def _is_title(self, option):
        return option.text.replace("&", "") == self.title

    def drawControl(self, element, option, painter, widget=None):
        if element != QtWidgets.QStyle.CE_MenuBarItem \
                or not self._is_title(option):
            super().drawControl(element, option, painter, widget)
            return
        active = bool(option.state & (QtWidgets.QStyle.State_Selected
                                      | QtWidgets.QStyle.State_Sunken))
        rect = QtCore.QRectF(option.rect).adjusted(2, 2, -2, -2)
        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(self.color_hover if active else self.color)
        painter.drawRoundedRect(rect, 4, 4)
        # play triangle
        h = rect.height()*0.42
        x0 = rect.left()+PADDING
        y0 = rect.center().y()
        painter.setBrush(QtGui.QColor("white"))
        painter.drawPolygon(QtGui.QPolygonF([
            QtCore.QPointF(x0, y0-h/2), QtCore.QPointF(x0, y0+h/2),
            QtCore.QPointF(x0+h*0.9, y0)]))
        # bold white title
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QtGui.QColor("white"))
        text_rect = QtCore.QRectF(x0+ICON_WIDTH, rect.top(),
                                  rect.right()-x0-ICON_WIDTH-PADDING/2,
                                  rect.height())
        painter.drawText(text_rect, QtCore.Qt.AlignVCenter
                         | QtCore.Qt.AlignLeft, self.title)
        painter.restore()

    def sizeFromContents(self, contents_type, option, size, widget=None):
        result = super().sizeFromContents(contents_type, option, size, widget)
        if contents_type == QtWidgets.QStyle.CT_MenuBarItem \
                and self._is_title(option):
            bold = QtGui.QFont(option.font)
            bold.setBold(True)
            text_w = QtGui.QFontMetrics(bold).horizontalAdvance(self.title)
            result.setWidth(text_w+ICON_WIDTH+2*PADDING+4)
        return result


def highlight_menu_title(menubar, title, color=COLOR, color_hover=COLOR_HOVER):
    """Show the menu called `title` of the menu bar highlighted."""
    style = HighlightMenuBarStyle(
        title, QtWidgets.QApplication.style().objectName(), color,
        color_hover)
    menubar.setStyle(style)
    menubar._highlight_style = style   # keep a reference (Qt does not own it)
