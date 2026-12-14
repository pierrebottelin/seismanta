# -*- coding: utf-8 -*-
"""
'Velocity colour scale' box of the tomography window (as the colour scale
box of geoelec-ert): automatic / fixed limits, colour map, reverse,
import / export. It edits the ColourScale of the window and emits changed.
"""
from PyQt5 import QtCore, QtGui, QtWidgets

from ..colour_scale import CURATED, CURATED_NAMES, all_cmap_names
from ..levels import LEVELS

MORE = "More colour maps...   [GGC5]"


def _spin(value):
    s = QtWidgets.QDoubleSpinBox()
    s.setRange(0., 20000.)
    s.setDecimals(0)
    s.setSingleStep(100.)
    s.setSuffix(" m/s")
    s.setValue(value)
    s.setKeyboardTracking(False)
    return s


class ColourScaleBox(QtWidgets.QGroupBox):
    changed = QtCore.pyqtSignal()            # the scale was edited here
    import_requested = QtCore.pyqtSignal()
    export_requested = QtCore.pyqtSignal()

    def __init__(self, scale, parent=None):
        super().__init__("Velocity colour scale", parent)
        self.scale = scale
        self._auto = (300., 4000.)
        self.setToolTip("Linear in velocity. The same scale is used for the "
                        "final model and the starting model.")
        vl = QtWidgets.QVBoxLayout(self)
        vl.setContentsMargins(6, 4, 6, 4)
        self.rb_auto = QtWidgets.QRadioButton("Automatic (these models)")
        self.rb_auto.setToolTip("1 - 99 % of the velocities of the starting "
                                "and final models, rounded to 100 m/s.")
        self.rb_fixed = QtWidgets.QRadioButton(
            "Fixed (to compare profiles)")
        self.rb_fixed.setToolTip(
            "Same colours for several profiles. Your limits: export them, "
            "then import them for the other "
            "profiles. Velocities outside are drawn pink (below) and dark "
            "red (above), triangles on the colour bar.")
        self.l_auto = QtWidgets.QLabel()
        self.l_auto.setStyleSheet("color: #52606d;")
        vl.addWidget(self.rb_auto)
        vl.addWidget(self.l_auto)
        vl.addWidget(self.rb_fixed)
        form = QtWidgets.QFormLayout()
        self.s_min, self.s_max = _spin(scale.vmin), _spin(scale.vmax)
        form.addRow("min", self.s_min)
        form.addRow("max", self.s_max)
        vl.addLayout(form)
        self.l_out = QtWidgets.QLabel()
        self.l_out.setWordWrap(True)
        self.l_out.setStyleSheet("color: #b03a2e;")
        vl.addWidget(self.l_out)

        row = QtWidgets.QHBoxLayout()
        self.cb_cmap = QtWidgets.QComboBox()
        self.cb_cmap.setSizeAdjustPolicy(
            QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_cmap.setMinimumContentsLength(10)
        self.cb_cmap.setToolTip("Colour map of the velocities")
        row.addWidget(self.cb_cmap, 1)
        self.cb_rev = QtWidgets.QCheckBox("Reverse")
        row.addWidget(self.cb_rev)
        vl.addLayout(row)
        self.l_special = QtWidgets.QLabel()
        self.l_special.setWordWrap(True)
        self.l_special.setStyleSheet("color: #b03a2e;")
        vl.addWidget(self.l_special)
        row = QtWidgets.QHBoxLayout()
        self.b_import = QtWidgets.QPushButton("Import...")
        self.b_import.setToolTip(
            "Read a scale: SeisManta .json (everything), Surfer .clr "
            "(colours only) or contour values .txt (limits only). The scale "
            "becomes fixed.")
        self.b_export = QtWidgets.QPushButton("Export...")
        self.b_export.setToolTip(
            "Save this scale (its current limits): SeisManta .json, Surfer "
            ".clr (colours) or contour values (.txt).")
        self.b_import.clicked.connect(self.import_requested.emit)
        self.b_export.clicked.connect(self.export_requested.emit)
        row.addWidget(self.b_import)
        row.addWidget(self.b_export)
        vl.addLayout(row)

        self.rb_auto.toggled.connect(self._edited)
        self.s_min.valueChanged.connect(self._edited)
        self.s_max.valueChanged.connect(self._edited)
        self.cb_cmap.activated.connect(self._cmap_chosen)
        self.cb_rev.toggled.connect(self._edited)
        self.refresh()

# ------------------------------------------------------------------ display
    def _fill_cmaps(self):
        cb = self.cb_cmap
        cb.blockSignals(True)
        cb.clear()
        if self.scale.cmap not in CURATED_NAMES:   # imported / chosen
            cb.addItem(self.scale.cmap, self.scale.cmap)
        for name, text, tip in CURATED:
            cb.addItem(text, name)
            cb.setItemData(cb.count()-1, tip, QtCore.Qt.ToolTipRole)
        cb.insertSeparator(cb.count())
        cb.addItem(MORE, MORE)
        bg = LEVELS["GGC5"][1]
        cb.setItemData(cb.count()-1, QtGui.QColor(bg),
                       QtCore.Qt.BackgroundRole)
        cb.setItemData(cb.count()-1, "Every matplotlib colour map (level "
                       "GGC5).", QtCore.Qt.ToolTipRole)
        cb.setCurrentIndex(cb.findData(self.scale.cmap))
        cb.blockSignals(False)

    def refresh(self):
        """Show the scale (after a change made elsewhere: import...)."""
        s = self.scale
        widgets = (self.rb_auto, self.rb_fixed, self.s_min, self.s_max,
                   self.cb_rev)
        for w in widgets:
            w.blockSignals(True)
        (self.rb_fixed if s.fixed else self.rb_auto).setChecked(True)
        self.s_min.setValue(s.vmin)
        self.s_max.setValue(s.vmax)
        self.cb_rev.setChecked(s.reverse)
        for w in widgets:
            w.blockSignals(False)
        self._fill_cmaps()
        for w in (self.s_min, self.s_max):
            w.setEnabled(s.fixed)
        self._show_auto()

    def set_auto(self, lim):
        """Limits of the automatic scale for the current models (shown, and
        used to pre-fill min / max when switching to Fixed)."""
        self._auto = lim
        self._show_auto()

    def auto_limits(self):
        return self._auto

    def _show_auto(self):
        lo, hi = self._auto
        self.l_auto.setText(f"    now: {lo:.0f} - {hi:.0f} m/s")
        self.l_auto.setEnabled(not self.scale.fixed)

    def set_outside(self, n_low, n_high, total, what):
        n = n_low+n_high
        self.l_out.setVisible(n > 0 and self.scale.fixed)
        if n:
            self.l_out.setText(
                f"{n} of {total} {what} ({100*n/max(total, 1):.0f} %) "
                f"outside the scale ({n_low} below: pink, {n_high} above: "
                "dark red).")

    def set_special_warning(self, text):
        self.l_special.setText(text)
        self.l_special.setVisible(bool(text))

# ------------------------------------------------------------------ edits
    def _edited(self, *_):
        s = self.scale
        was_fixed = s.fixed
        s.fixed = self.rb_fixed.isChecked()
        if s.fixed and not was_fixed:
            # switching to Fixed: start from the automatic limits
            lo, hi = self._auto
            for w, v in ((self.s_min, lo), (self.s_max, hi)):
                w.blockSignals(True)
                w.setValue(v)
                w.blockSignals(False)
        lo, hi = self.s_min.value(), self.s_max.value()
        if hi <= lo:                                   # keep min < max
            hi = lo+100.
            self.s_max.blockSignals(True)
            self.s_max.setValue(hi)
            self.s_max.blockSignals(False)
        s.vmin, s.vmax = lo, hi
        s.reverse = self.cb_rev.isChecked()
        for w in (self.s_min, self.s_max):
            w.setEnabled(s.fixed)
        self._show_auto()
        self.changed.emit()

    def _cmap_chosen(self, k):
        name = self.cb_cmap.itemData(k)
        if name == MORE:
            names = all_cmap_names()
            cur = self.scale.cmap if self.scale.cmap in names else "viridis"
            name, ok = QtWidgets.QInputDialog.getItem(
                self, "All colour maps [GGC5]", "matplotlib colour map (tick "
                "'Reverse' for the reversed one):", names, names.index(cur),
                False)
            if not ok:
                self._fill_cmaps()
                return
        self.scale.cmap = name
        self.scale.colors = []
        self._fill_cmaps()
        self._edited()
