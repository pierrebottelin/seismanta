"""
Automatic picking of several shots at once.

Picking > "Automatic picking on several shots...": STA/LTA on every trace of
the chosen shots, optionally followed by correlation picking from the best
STA/LTA pick of each shot (the trace with the largest STA/LTA ratio is the
reference). Existing picks are kept (default) or replaced; before replacing,
picks.dat is copied to picks_backup_<date>.dat.

Shots picked automatically are marked "to validate" (dot in the list of
the data window) until they are marked as checked (right click on the list).
The marks are kept in pick_status.dat (shot numbers, one per line).

Contains the following classes:
    BatchPickDialog
    BatchPickMixin
"""

import os
import shutil
import time
import numpy as np
from PyQt5 import QtCore, QtWidgets

STATUS_FILE = "pick_status.dat"
METHODS = ["STA/LTA",
           "STA/LTA, then correlation from the best STA/LTA pick"]


def read_status(filename=STATUS_FILE):
    """Shot numbers (as in the list, from 1) marked "to validate"."""
    shots = set()
    if os.path.isfile(filename):
        with open(filename, "r") as f:
            for line in f:
                nums = line.split()
                if nums and nums[0].lstrip("-").isdigit():
                    shots.add(int(nums[0]))
    return shots


def write_status(shots, filename=STATUS_FILE):
    """Write the shots to validate (file removed if there is none)."""
    if not shots:
        if os.path.isfile(filename):
            os.remove(filename)
        return
    with open(filename, "w") as f:
        f.write("# shots with automatic picks to be checked visually\n")
        for s in sorted(shots):
            f.write(f"{s} to_validate\n")


class BatchPickDialog(QtWidgets.QDialog):
    """Method, parameters, shots and treatment of existing picks."""

    def __init__(self, shots, n_picked, n_traces, selected, threshold,
                 parent=None, sta=20., lta=200., fmin=0., fmax=0.):
        """
        shots: shot numbers (from 1) in the order of the list
        n_picked, n_traces: picked traces and traces of every shot
        selected: shots preselected
        """
        super().__init__(parent)
        self.setWindowTitle("Automatic picking on several shots")
        self.shots = shots
        self.n_picked = n_picked
        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.method = QtWidgets.QComboBox()
        self.method.addItems(METHODS)
        form.addRow("Method", self.method)
        self.sta = QtWidgets.QDoubleSpinBox()
        self.sta.setRange(0.1, 1000.)
        self.sta.setValue(sta)
        self.sta.setSuffix(" ms")
        form.addRow("STA length", self.sta)
        self.lta = QtWidgets.QDoubleSpinBox()
        self.lta.setRange(1., 10000.)
        self.lta.setValue(lta)
        self.lta.setSuffix(" ms")
        form.addRow("LTA length", self.lta)
        self.threshold = QtWidgets.QDoubleSpinBox()
        self.threshold.setRange(0.01, 1000.)
        self.threshold.setDecimals(2)
        self.threshold.setValue(threshold)
        self.threshold.setToolTip("> 1: STA/LTA ratio (e.g. 3)\n<= 1: "
                                  "fraction of the maximum ratio of each "
                                  "trace")
        form.addRow("Trigger threshold", self.threshold)
        self.fmin = QtWidgets.QDoubleSpinBox()
        self.fmin.setRange(0., 10000.)
        self.fmin.setValue(fmin)
        self.fmin.setSuffix(" Hz")
        self.fmin.setToolTip("Band-pass before picking; 0: no low cut")
        form.addRow("Band-pass low cut (0: none)", self.fmin)
        self.fmax = QtWidgets.QDoubleSpinBox()
        self.fmax.setRange(0., 10000.)
        self.fmax.setValue(fmax)
        self.fmax.setSuffix(" Hz")
        self.fmax.setToolTip("Band-pass before picking; 0: no high cut")
        form.addRow("Band-pass high cut (0: none)", self.fmax)
        lay.addLayout(form)
        lay.addWidget(QtWidgets.QLabel("Shots"))
        self.list = QtWidgets.QListWidget()
        for s, n, nt in zip(shots, n_picked, n_traces):
            item = QtWidgets.QListWidgetItem(
                f"Shot {s}   ({n} / {nt} traces picked)")
            item.setFlags(QtCore.Qt.ItemIsUserCheckable
                          | QtCore.Qt.ItemIsEnabled)
            item.setCheckState(QtCore.Qt.Checked if s in selected
                               else QtCore.Qt.Unchecked)
            self.list.addItem(item)
        lay.addWidget(self.list, stretch=1)
        row = QtWidgets.QHBoxLayout()
        for text, which in (("All", "all"), ("None", "none"),
                            ("Not fully picked", "todo")):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(lambda _, w=which: self.checkShots(w))
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        box = QtWidgets.QGroupBox("Traces that already have a pick")
        bl = QtWidgets.QVBoxLayout(box)
        self.keep = QtWidgets.QRadioButton("Keep their picks (default)")
        self.replace = QtWidgets.QRadioButton("Replace their picks")
        self.keep.setChecked(True)
        bl.addWidget(self.keep)
        bl.addWidget(self.replace)
        self.warning = QtWidgets.QLabel("")
        self.warning.setStyleSheet("color: #c62828;")
        self.warning.setWordWrap(True)
        bl.addWidget(self.warning)
        lay.addWidget(box)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Start")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.replace.toggled.connect(self.updateWarning)
        self.list.itemChanged.connect(self.updateWarning)
        self.resize(460, 560)
        self.updateWarning()

    def checkShots(self, which):
        """Check all shots, none, or those not fully picked."""
        for i in range(self.list.count()):
            item = self.list.item(i)
            text = item.text()
            done = text.split("(")[1].split(" traces")[0].split(" / ")
            on = which == "all" or (which == "todo" and done[0] != done[1])
            item.setCheckState(QtCore.Qt.Checked if on
                               else QtCore.Qt.Unchecked)

    def selectedShots(self):
        """Shot numbers of the checked shots."""
        return [s for i, s in enumerate(self.shots)
                if self.list.item(i).checkState() == QtCore.Qt.Checked]

    def updateWarning(self, *args):
        """Number of picks that will be replaced."""
        if not self.replace.isChecked():
            self.warning.setText("")
            return
        n = sum(self.n_picked[i] for i, s in enumerate(self.shots)
                if self.list.item(i).checkState() == QtCore.Qt.Checked)
        self.warning.setText(
            f"The picks of {n} traces of the checked shots will be "
            "replaced (manual picks too). A copy of picks.dat is saved "
            "first as picks_backup_<date>.dat.")


class BatchPickMixin:
    """Automatic picking of several shots and "to validate" marks."""

    def toValidate(self):
        """Shots to validate (set of shot numbers), read once from file."""
        if not hasattr(self, "to_validate"):
            self.to_validate = read_status()
        return self.to_validate

    def setValidated(self, shots, validated=True):
        """Mark shots as checked (validated) or as to validate."""
        status = self.toValidate()
        if validated:
            status.difference_update(shots)
        else:
            status.update(shots)
        write_status(status)
        self.updatePickProgress()

    def itemShot(self, text, row):
        """Shot number (from 1) of a list entry Shot N or File N."""
        kind, _, num = text.partition(" ")
        traces = self.main.traces
        if kind == "Shot":
            return int(num)
        if kind == "File":
            idx = np.where(np.asarray(traces.file) == row)[0]
            if len(idx):
                return int(traces.shot[idx[0]]) + 1
        return None

    def gatherListMenu(self, pos):
        """Right click on the list of gathers: mark shot as checked."""
        lst = self.mplfigs
        item = lst.itemAt(pos)
        if item is None:
            return
        shot = self.itemShot(item.text(), lst.row(item))
        if shot is None:
            return
        menu = QtWidgets.QMenu(lst)
        status = self.toValidate()
        if shot in status:
            act = menu.addAction(f"Mark shot {shot} as checked")
            act.triggered.connect(lambda: self.setValidated([shot], True))
            if len(status) > 1:
                act = menu.addAction("Mark all shots as checked")
                act.triggered.connect(
                    lambda: self.setValidated(list(status), True))
        else:
            act = menu.addAction(f"Mark shot {shot} as to validate")
            act.triggered.connect(lambda: self.setValidated([shot], False))
        menu.exec_(lst.viewport().mapToGlobal(pos))

    def batchPicking(self):
        """
        Menu entry "Automatic picking on several shots...": dialog, then
        automatic picking of the chosen shots, one after the other.
        """
        answer = self.main.test_function()
        if not answer:
            return
        traces = self.main.traces
        if not self.sg_flag:
            self.plotSG()
        shots = [int(sh) + 1 for sh in self.sh_plot]
        picked = np.asarray(traces.npick)[:traces.number_of_traces] > 0
        sht = np.asarray(traces.shot)
        n_picked = [int(picked[sht == s-1].sum()) for s in shots]
        n_traces = [int((sht == s-1).sum()) for s in shots]
        selected = {s for s in shots}
        dlg = BatchPickDialog(shots, n_picked, n_traces, selected,
                              getattr(self, "sta_lta_threshold", 3.), self,
                              sta=getattr(self, "sta_lta_sta", 20.),
                              lta=getattr(self, "sta_lta_lta", 200.),
                              fmin=getattr(self, "sta_lta_fmin", 0.),
                              fmax=getattr(self, "sta_lta_fmax", 0.))
        if not dlg.exec_():
            return
        todo = dlg.selectedShots()
        if not todo:
            return
        replace = dlg.replace.isChecked()
        corr = dlg.method.currentIndex() == 1
        S_time = dlg.sta.value()/1000.
        L_time = dlg.lta.value()/1000.
        threshold = dlg.threshold.value()
        self.sta_lta_threshold = threshold
        self.sta_lta_sta = dlg.sta.value()
        self.sta_lta_lta = dlg.lta.value()
        self.sta_lta_fmin = dlg.fmin.value()
        self.sta_lta_fmax = dlg.fmax.value()
        if replace:
            traces.storePicks()
            if os.path.isfile("picks.dat"):
                backup = "picks_backup_" + \
                    time.strftime("%Y%m%d-%H%M%S") + ".dat"
                shutil.copy("picks.dat", backup)
                print(f"Picks saved into {backup}")
        row0 = self.fig_plotted
        progress = QtWidgets.QProgressDialog(
            "Automatic picking...", "Stop", 0, len(todo), self)
        progress.setWindowTitle("Automatic picking")
        progress.setWindowModality(QtCore.Qt.WindowModal)
        progress.setMinimumDuration(0)
        self.main.function = "batch_pick"
        done = []
        n_new = 0
        try:
            for k, shot in enumerate(todo):
                progress.setValue(k)
                progress.setLabelText(f"Shot {shot} ({k+1} / {len(todo)})")
                QtCore.QCoreApplication.processEvents()
                if progress.wasCanceled():
                    break
                n = self.autoPickShot(shots.index(shot), S_time, L_time,
                                      threshold, replace, corr)
                if n > 0:
                    done.append(shot)
                    n_new += n
            progress.setValue(len(todo))
        finally:
            self.main.function = "main"
            progress.close()
        traces.storePicks()
        if done:
            self.setValidated(done, validated=False)
        self.changeFig(self.mplfigs.item(row0))
        self.setHelp(self.main_text)
        print(f"Automatic picking: {n_new} picks on {len(done)} shots")
        QtWidgets.QMessageBox.information(
            self, "Automatic picking",
            f"{n_new} traces picked on {len(done)} shot(s).\n"
            "These shots are marked with a dot in the list: check them "
            "visually, then right click > Mark as checked.")

    def autoPickShot(self, row, S_time, L_time, threshold, replace, corr):
        """
        Automatic picking of the shot gather of row `row` of the list.

        Returns the number of traces that got a new pick.
        """
        traces = self.main.traces
        self.changeFig(self.mplfigs.item(row))
        gather = [int(t) for t in self.actual_traces]
        before = {t: (list(traces.pick_times[t]),
                      list(traces.pick_times_min[t]),
                      list(traces.pick_times_max[t]))
                  for t in gather if traces.npick[t] > 0}
        if replace:
            for t in before:
                traces.npick[t] = 0
                traces.pick_times[t] = []
                traces.pick_times_min[t] = []
                traces.pick_times_max[t] = []
        _, _, peaks = self.staLtaGather(S_time, L_time, threshold, False)
        if corr and peaks:
# Reference: the STA/LTA pick with the largest ratio of this shot
            n_ref = max(peaks, key=peaks.get)
            t_ref = traces.pick_times[self.actual_traces[n_ref]][0]
            self.x_pk_help, self.t_pk_help, self.i_tr_help = \
                self.searchNearPicks()
            self.corrFromReference(n_ref, t_ref)
# Keep mode: the correlation picks every trace, put the old picks back
            if not replace:
                for t, (p, pmin, pmax) in before.items():
                    traces.npick[t] = len(p)
                    traces.pick_times[t] = p
                    traces.pick_times_min[t] = pmin
                    traces.pick_times_max[t] = pmax
        new = 0
        for t in gather:
            if traces.npick[t] > 0 and (replace or t not in before):
                new += 1
        return new
