"""
Time 0 of the shots from the picks of co-located geophones.

At a geophone placed at the shot point the first arrival should be at
t = 0. If its pick is clearly different from 0 (trigger delay, cable...),
the time of the whole file can be corrected: the pick of that geophone
becomes the new time 0.

    - colocation(): nearest geophone of every file and whether it is
      co-located with the shot (|offset| <= tolerance x geophone spacing)
    - t0_warning_files(): files whose co-located pick is far from 0 (orange
      background in the list of the data window)
    - T0Dialog: table of all files; the correction is only possible for
      files with a co-located geophone that has a pick
    - T0CorrectionMixin.t0FromPicks(): menu entry; the data and the picks
      of the file are shifted in memory and the correction is written into
      file_corrections.dat (column 5, merged with the existing lines), so it
      is applied again at the next start

Contains the following classes:
    T0Dialog
    T0CorrectionMixin
"""

import os
import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets

CORRECTION_FILE = "file_corrections.dat"
# Co-located: |offset| <= COLOC_FACTOR * geophone spacing
COLOC_FACTOR = 0.2
# Warning: |pick| > max(WARN_MS ms, WARN_SAMPLES samples)
WARN_MS = 2.
WARN_SAMPLES = 3
WARN_COLOR = "#ffb74d"             # orange
GREY = "#9e9e9e"


def geophone_spacing(traces):
    """Typical distance between neighbouring geophones (m)."""
    x = np.unique(np.round(np.asarray(traces.receiver_pos, dtype=float), 3))
    steps = np.diff(x)
    steps = steps[steps > 1e-6]
    return float(np.median(steps)) if len(steps) else 1.


def warn_threshold(dt, ms=WARN_MS, samples=WARN_SAMPLES):
    """Threshold of the warning (s): the larger of ms and samples*dt."""
    return max(ms*1e-3, samples*dt)


def colocation(traces, factor=COLOC_FACTOR):
    """
    For every file (index nf): its traces sorted by |offset| and whether
    the nearest geophone is co-located with the shot.

    Returns
    -------
    dict nf -> {"traces": trace indices sorted by |offset|,
                "colocated": bool, "tol": tolerance (m)}
    """
    tol = factor*geophone_spacing(traces)
    files = np.asarray(traces.file)
    off = np.abs(np.asarray(traces.offset, dtype=float))
    result = {}
    for nf in np.unique(files):
        idx = np.where(files == nf)[0]
        idx = idx[np.argsort(off[idx], kind="stable")]
        result[int(nf)] = {"traces": idx,
                           "colocated": bool(off[idx[0]] <= tol),
                           "tol": tol}
    return result


def first_pick(traces, itr):
    """First pick of trace itr (s), None if the trace has no pick."""
    if traces.npick[itr] > 0:
        return float(traces.pick_times[itr][0])
    return None


def t0_warning_files(traces, dt, factor=COLOC_FACTOR, threshold=None):
    """
    Files (indices) whose co-located geophone has a pick with
    |pick| > threshold.
    """
    if threshold is None:
        threshold = warn_threshold(dt)
    warn = set()
    for nf, c in colocation(traces, factor).items():
        if not c["colocated"]:
            continue
        t = first_pick(traces, c["traces"][0])
        if t is not None and abs(t) > threshold:
            warn.add(nf)
    return warn


def read_corrections(filename=CORRECTION_FILE):
    """Lines of file_corrections.dat: dict file number -> list of 6 str."""
    lines = {}
    if not os.path.isfile(filename):
        return lines
    with open(filename, "r") as f:
        for line in f:
            nums = line.split()
            try:
                nfile = int(nums[0])
            except (IndexError, ValueError):
                continue
# Lines with less than 3 columns are ignored when the data are read
            if len(nums) < 3:
                nums = [nums[0]]
# Missing columns: no change of shot, receivers, time, sampling
            cols = nums[:6] + ["0", "0", "0", "0.", "1"][len(nums)-1:]
            lines[nfile] = cols[:6]
    return lines


def write_time_corrections(add, filename=CORRECTION_FILE):
    """
    Add time corrections to file_corrections.dat.

    add: dict file number -> time to add (s). Added to the time correction
    of an existing line of this file (the data read at start were already
    corrected by it), other columns are kept.
    """
    lines = read_corrections(filename)
    for nfile, t_add in add.items():
        cols = lines.get(nfile, [str(nfile), "0", "0", "0", "0.", "1"])
        cols[4] = f"{float(cols[4]) + t_add:.9f}".rstrip("0")
        lines[nfile] = cols
    with open(filename, "w") as f:
        for nfile in sorted(lines):
            f.write(" ".join(lines[nfile]) + "\n")


class T0Dialog(QtWidgets.QDialog):
    """
    Table of all files: shot, geophone whose pick becomes the new time 0
    (nearest one preselected), its offset and pick, correction, apply box.
    Only files with a co-located geophone (|offset| <= tolerance) that has
    a pick can be corrected; the other rows are greyed out.
    """

    COLS = ["File", "Shot", "Geophone (new t = 0)", "Offset (m)",
            "Pick (ms)", "Correction (ms)", "Apply"]

    def __init__(self, traces, files, dt, factor=COLOC_FACTOR,
                 warn_ms=WARN_MS, parent=None):
        super().__init__(parent)
        self.traces = traces
        self.files = files
        self.dt = dt
        self.setWindowTitle("Time 0 from co-located geophones")
        self.resize(760, 520)
        lay = QtWidgets.QVBoxLayout(self)
        info = QtWidgets.QLabel(
            "The pick of the chosen geophone becomes the new time 0 of the "
            "file (data and picks of the file are shifted).\nOnly possible "
            "if the geophone is co-located with the shot; the correction "
            "is written into file_corrections.dat.")
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QtWidgets.QHBoxLayout()
        form.addWidget(QtWidgets.QLabel("Co-located if |offset| <="))
        self.factor = QtWidgets.QDoubleSpinBox()
        self.factor.setRange(0., 2.)
        self.factor.setSingleStep(0.05)
        self.factor.setDecimals(2)
        self.factor.setValue(factor)
        self.spacing = geophone_spacing(traces)
        form.addWidget(self.factor)
        form.addWidget(QtWidgets.QLabel(
            f"x geophone spacing ({self.spacing:.2f} m)"))
        form.addSpacing(20)
        form.addWidget(QtWidgets.QLabel("Warning if |pick| >"))
        self.warn = QtWidgets.QDoubleSpinBox()
        self.warn.setRange(0., 1000.)
        self.warn.setDecimals(2)
        self.warn.setSuffix(" ms")
        self.warn.setValue(warn_ms)
        form.addWidget(self.warn)
        form.addWidget(QtWidgets.QLabel(
            f"(at least {WARN_SAMPLES} samples)"))
        form.addStretch(1)
        lay.addLayout(form)
        self.table = QtWidgets.QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.table, stretch=1)
        buttons = QtWidgets.QHBoxLayout()
        b_warn = QtWidgets.QPushButton("Check rows with a warning")
        b_all = QtWidgets.QPushButton("Check all possible")
        b_none = QtWidgets.QPushButton("Uncheck all")
        for b in (b_warn, b_all, b_none):
            buttons.addWidget(b)
        buttons.addStretch(1)
        box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok
                                         | QtWidgets.QDialogButtonBox.Cancel)
        box.button(QtWidgets.QDialogButtonBox.Ok).setText("Apply")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        buttons.addWidget(box)
        lay.addLayout(buttons)
        b_warn.clicked.connect(lambda: self.checkRows("warn"))
        b_all.clicked.connect(lambda: self.checkRows("all"))
        b_none.clicked.connect(lambda: self.checkRows("none"))
        self.fillTable()
        self.factor.valueChanged.connect(self.refreshAll)
        self.warn.valueChanged.connect(self.refreshAll)
        self.checkRows("warn")

    def threshold(self):
        """Warning threshold (s)."""
        return warn_threshold(self.dt, self.warn.value())

    def fillTable(self):
        """One row per file, geophones of the file sorted by |offset|."""
        tr = self.traces
        coloc = colocation(tr, self.factor.value())
        self.rows = []
        self.table.setRowCount(len(coloc))
        for row, nf in enumerate(sorted(coloc)):
            idx = coloc[nf]["traces"]
            nfile = self.files.numbers[nf]
            shot = int(tr.shot[idx[0]]) + 1
            self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(
                str(nfile)))
            self.table.setItem(row, 1, QtWidgets.QTableWidgetItem(
                f"{shot}  (x = {tr.shot_pos[idx[0]]:.2f} m)"))
            combo = QtWidgets.QComboBox()
            for itr in idx:
                combo.addItem(f"Receiver {int(tr.receiver[itr])+1}  "
                              f"(x = {tr.receiver_pos[itr]:.2f} m)", int(itr))
            combo.setCurrentIndex(0)
            self.table.setCellWidget(row, 2, combo)
            for col in (3, 4, 5):
                self.table.setItem(row, col, QtWidgets.QTableWidgetItem(""))
            check = QtWidgets.QTableWidgetItem("")
            check.setFlags(QtCore.Qt.ItemIsUserCheckable
                           | QtCore.Qt.ItemIsEnabled)
            check.setCheckState(QtCore.Qt.Unchecked)
            self.table.setItem(row, 6, check)
            self.rows.append({"nf": nf, "nfile": nfile, "combo": combo})
            combo.currentIndexChanged.connect(
                lambda _, r=row: self.refreshRow(r))
            self.refreshRow(row)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)

    def rowState(self, row):
        """Chosen trace, its |offset|, pick, possible, warning."""
        r = self.rows[row]
        itr = r["combo"].currentData()
        off = abs(float(self.traces.offset[itr]))
        tol = self.factor.value()*self.spacing
        pick = first_pick(self.traces, itr)
        possible = off <= tol and pick is not None and \
            int(round(pick/self.dt)) != 0
        warn = possible and abs(pick) > self.threshold()
        return itr, off, pick, possible, warn

    def refreshRow(self, row):
        """Offset, pick, correction, enabled state and colour of a row."""
        itr, off, pick, possible, warn = self.rowState(row)
        coloc = off <= self.factor.value()*self.spacing
        self.table.item(row, 3).setText(f"{off:.2f}")
        self.table.item(row, 4).setText(
            "no pick" if pick is None else f"{pick*1000:.2f}")
        shift = 0. if pick is None else -round(pick/self.dt)*self.dt
        self.table.item(row, 5).setText(
            f"{shift*1000:+.2f}" if possible else
            ("not co-located" if not coloc else "-"))
        check = self.table.item(row, 6)
        if possible:
            check.setFlags(QtCore.Qt.ItemIsUserCheckable
                           | QtCore.Qt.ItemIsEnabled)
        else:
            check.setCheckState(QtCore.Qt.Unchecked)
            check.setFlags(QtCore.Qt.ItemIsUserCheckable)
        color = QtGui.QColor(GREY if not possible else "black")
        back = QtGui.QBrush(QtGui.QColor(WARN_COLOR)) if warn \
            else QtGui.QBrush()
        for col in (0, 1, 3, 4, 5, 6):
            item = self.table.item(row, col)
            item.setForeground(color)
            item.setBackground(back)

    def refreshAll(self):
        """Tolerance or threshold changed."""
        for row in range(len(self.rows)):
            self.refreshRow(row)

    def checkRows(self, which):
        """Check the rows with a warning, all possible rows or none."""
        for row in range(len(self.rows)):
            _, _, _, possible, warn = self.rowState(row)
            on = possible and (which == "all" or
                               (which == "warn" and warn))
            self.table.item(row, 6).setCheckState(
                QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)

    def corrections(self):
        """List of (file index nf, file number, time shift in samples)."""
        out = []
        for row, r in enumerate(self.rows):
            itr, _, pick, possible, _ = self.rowState(row)
            if possible and \
                    self.table.item(row, 6).checkState() == QtCore.Qt.Checked:
                out.append((r["nf"], r["nfile"], int(round(pick/self.dt))))
        return out


class T0CorrectionMixin:
    """Time 0 of the shots from co-located geophones (data window)."""

    def t0Settings(self):
        """Tolerance factor and warning threshold (ms) of the session."""
        return (getattr(self, "t0_coloc_factor", COLOC_FACTOR),
                getattr(self, "t0_warn_ms", WARN_MS))

    def t0WarningFiles(self):
        """File indices with a co-located pick far from 0."""
        traces = getattr(self.main, "traces", None)
        if traces is None or not getattr(traces, "number_of_traces", 0):
            return set()
        factor, warn_ms = self.t0Settings()
        dt = self.main.data.dt
        return t0_warning_files(traces, dt, factor,
                                warn_threshold(dt, warn_ms))

    def t0FromPicks(self):
        """
        Menu entry: dialog with all files; the checked ones get the pick of
        their co-located geophone as new time 0.
        """
        answer = self.main.test_function()
        if not answer:
            return
        traces = self.main.traces
        factor, warn_ms = self.t0Settings()
        dlg = T0Dialog(traces, self.main.files, self.main.data.dt, factor,
                       warn_ms, self)
        ok = dlg.exec_()
        self.t0_coloc_factor = dlg.factor.value()
        self.t0_warn_ms = dlg.warn.value()
        if ok:
            corr = dlg.corrections()
            if corr:
                self.applyT0(corr)
        self.updatePickProgress()

    def applyT0(self, corrections):
        """
        Shift data and picks of files in memory and write the corrections.

        corrections: list of (file index, file number, n) where n samples
        (the pick of the co-located geophone) become the new time 0: the
        data move n samples earlier, the picks of the file by -n*dt.
        """
        data = self.main.data
        traces = self.main.traces
        dt = data.dt
        written = {}
        for nf, nfile, n in corrections:
            if n == 0:
                continue
            for st in (data.st, getattr(data, "st_ori", None)):
                if st is None or nf >= len(st):
                    continue
                for tr in st[nf]:
                    d = tr.data
                    if abs(n) >= len(d):
                        d[:] = 0
                    elif n > 0:
                        d[:-n] = d[n:].copy()
                        d[-n:] = 0
                    else:
                        d[-n:] = d[:n].copy()
                        d[:-n] = 0
            shift = -n*dt
            for itr in np.where(np.asarray(traces.file) == nf)[0]:
                for lst in (traces.pick_times, traces.pick_times_min,
                            traces.pick_times_max):
                    lst[itr] = [t + shift for t in lst[itr]]
            written[nfile] = shift
            print(f"File {nfile}: time 0 moved by {-shift*1000:.2f} ms "
                  f"(time correction {shift*1000:+.2f} ms)")
        if not written:
            return
        write_time_corrections(written)
        traces.storePicks()
        self.v_set = False
        self.drawNew(True)
        self.v_set = True
        QtWidgets.QMessageBox.information(
            self, "Time 0",
            f"Time 0 corrected for {len(written)} file(s).\n"
            f"Corrections written into {CORRECTION_FILE} (applied again "
            "at the next start).")
