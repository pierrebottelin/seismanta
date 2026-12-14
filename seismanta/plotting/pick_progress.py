"""
Picking progress in the right panel of the data window:

    - above the list of gathers, a green bar: picked traces among all traces
      of the profile (number and %), then the list title (Shot list...)
    - in the list, a very small bar below every gather name (shot, file,
      receiver): picked traces of this gather (with the % right of the name)
    - orange background of a shot or file whose geophone co-located with
      the shot has a pick far from t = 0 (see t0_correction.py)
    - dot left of the % of a shot picked automatically, to be checked
      visually (see picking_batch.py; right click to mark it as checked)

A trace counts as picked if it has at least one pick.
"""

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets

PICKED_COLOR = "#2e9e44"           # green
TRACK_COLOR = "#d9d9d9"
MINI_BAR = 4                       # height of the bar in the list (pixels)
FRACTION_ROLE = QtCore.Qt.UserRole + 1
T0_WARN_ROLE = QtCore.Qt.UserRole + 2
T0_WARN_COLOR = "#ffb74d"         # orange
TO_VALIDATE_ROLE = QtCore.Qt.UserRole + 3
TO_VALIDATE_COLOR = "#e65100"     # dark orange
DOT = 7                            # diameter of the dot (pixels)


def picked_mask(traces):
    """Boolean array: trace has at least one pick."""
    return np.asarray(traces.npick)[:traces.number_of_traces] > 0


def gather_mask(traces, text, row):
    """Traces of the list entry `text` (row `row`), None if unknown."""
    kind, _, num = text.partition(" ")
    try:
        n = int(num)
    except ValueError:
        return None
    if kind == "Shot":
        return np.asarray(traces.shot) == n - 1
    if kind == "Receiver":
        return np.asarray(traces.receiver) == n - 1
    if kind == "File":
        # list entries follow the order of the files (traces.file = index)
        return np.asarray(traces.file) == row
    return None


class ProgressDelegate(QtWidgets.QStyledItemDelegate):
    """List entry: name, % picked on the right, mini bar below."""

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        if index.data(FRACTION_ROLE) is None:
            return size
        return QtCore.QSize(size.width(), size.height() + MINI_BAR + 3)

    def paint(self, painter, option, index):
        frac = index.data(FRACTION_ROLE)
        if frac is None:
            return super().paint(painter, option, index)
        r = option.rect
        selected = bool(option.state & QtWidgets.QStyle.State_Selected)
        # time 0 warning: orange background (the selection colour wins)
        if index.data(T0_WARN_ROLE) and not selected:
            painter.fillRect(r, QtGui.QColor(T0_WARN_COLOR))
        # standard drawing (background, selection, name) in the full rect
        super().paint(painter, option, index)
        painter.save()
        # percentage, right of the name
        font = QtGui.QFont(option.font)
        font.setPointSizeF(max(option.font.pointSizeF() * 0.85, 6.))
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QtGui.QColor("white" if selected else "#555555"))
        text_rect = QtCore.QRect(r.left(), r.top(), r.width() - 6,
                                 r.height() - MINI_BAR - 3)
        text = f"{100 * frac:.0f} %"
        painter.drawText(text_rect, QtCore.Qt.AlignRight
                         | QtCore.Qt.AlignVCenter, text)
        # automatic picks to be checked: dot left of the percentage
        if index.data(TO_VALIDATE_ROLE):
            w = QtGui.QFontMetrics(font).horizontalAdvance(text)
            x = text_rect.right() - w - DOT - 6
            y = text_rect.center().y() - DOT // 2 + 1
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor("white" if selected
                                          else TO_VALIDATE_COLOR))
            painter.drawEllipse(x, y, DOT, DOT)
        # mini bar at the bottom of the entry
        bar = QtCore.QRect(r.left() + 4, r.bottom() - MINI_BAR - 1,
                           r.width() - 8, MINI_BAR)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor(TRACK_COLOR))
        painter.drawRect(bar)
        if frac > 0:
            done = QtCore.QRect(bar)
            done.setWidth(max(int(round(bar.width() * frac)), 1))
            painter.setBrush(QtGui.QColor(PICKED_COLOR))
            painter.drawRect(done)
        painter.restore()


class PickProgressMixin:
    """Progress bars of picking in the right panel of the data window."""

    def setupPickProgress(self):
        """
        One column on the right: global picking bar on top, then the title
        and the list of gathers.
        """
        lst = self.mplfigs
        lay = self.centralwidget.layout()
        idx = lay.indexOf(lst)
        lay.removeWidget(lst)
        panel = QtWidgets.QWidget(self.centralwidget)
        panel.setSizePolicy(QtWidgets.QSizePolicy.Maximum,
                            QtWidgets.QSizePolicy.Expanding)
        panel.setMaximumWidth(lst.maximumWidth())
        col = QtWidgets.QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        label = QtWidgets.QLabel("Picked traces (profile)")
        label.setStyleSheet("color: #333333;")
        col.addWidget(label)
        bar = QtWidgets.QProgressBar(panel)
        bar.setMinimum(0)
        bar.setTextVisible(True)
        bar.setAlignment(QtCore.Qt.AlignCenter)
        bar.setStyleSheet(
            "QProgressBar { border: 1px solid #999999; border-radius: 3px;"
            f" background: {TRACK_COLOR}; color: black; min-height: 18px; }}"
            f"QProgressBar::chunk {{ background: {PICKED_COLOR}; }}")
        bar.setToolTip("Traces with a pick / all traces of the profile")
        col.addWidget(bar)
        col.addSpacing(8)
        title = QtWidgets.QLabel("Shot list")
        title.setStyleSheet("font-weight: bold; color: #333333;")
        col.addWidget(title)
        col.addWidget(lst, stretch=1)
        lay.insertWidget(idx, panel)
        lst.setItemDelegate(ProgressDelegate(lst))
        lst.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        lst.customContextMenuRequested.connect(self.gatherListMenu)
        self.pick_bar = bar
        self.list_title = title
        self.updatePickProgress()

    def updateListTitle(self):
        """Title of the list: Shot / File / Receiver list... (gather type)."""
        title = getattr(self, "list_title", None)
        lst = self.mplfigs
        if title is None or lst.count() == 0:
            return
        kind = lst.item(0).text().partition(" ")[0]
        title.setText(f"{kind} list" if kind.isalpha() else "Gather list")

    def updatePickProgress(self):
        """Recount the picked traces: global bar and bars of the list."""
        self.updateListTitle()
        bar = getattr(self, "pick_bar", None)
        traces = getattr(getattr(self, "main", None), "traces", None)
        if bar is None or traces is None or \
                not getattr(traces, "number_of_traces", 0):
            return
        picked = picked_mask(traces)
        n, total = int(picked.sum()), len(picked)
        bar.setMaximum(total)
        bar.setValue(n)
        bar.setFormat(f"{n} / {total}  ({100 * n / total:.1f} %)")
        lst = self.mplfigs
        warn_files = self.t0WarningFiles() if hasattr(
            self, "t0WarningFiles") else set()
        to_check = self.toValidate() if hasattr(self, "toValidate") \
            else set()
        files = np.asarray(traces.file)
        for row in range(lst.count()):
            item = lst.item(row)
            mask = gather_mask(traces, item.text(), row)
            frac = None
            if mask is not None and len(mask) == len(picked) and mask.any():
                frac = float(picked[mask].mean())
            item.setData(FRACTION_ROLE, frac)
            tip = None if frac is None else \
                f"{int(picked[mask].sum())} / {int(mask.sum())} traces " \
                f"picked ({100 * frac:.0f} %)"
            warn = bool(frac is not None and warn_files
                        and item.text().split(" ")[0] in ("Shot", "File")
                        and warn_files & set(files[mask].tolist()))
            item.setData(T0_WARN_ROLE, warn)
            check = bool(frac is not None and to_check and hasattr(
                self, "itemShot") and self.itemShot(item.text(), row)
                in to_check)
            item.setData(TO_VALIDATE_ROLE, check)
            if check:
                tip += ("\nAutomatic picks, to be checked visually "
                        "(right click: Mark as checked)")
            if warn:
                tip += ("\nThe geophone at the shot has a pick far from "
                        "t = 0: see Picking > Time 0 from co-located "
                        "geophones")
            item.setToolTip(tip)
        lst.viewport().update()
