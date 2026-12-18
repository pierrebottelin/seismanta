"""
File > Save table (CSV) and removal of Utilities > Wave animation.
Run with: python -m pytest tests/test_save_table.py
"""

import csv
from types import SimpleNamespace

import numpy as np
from PyQt5 import QtWidgets

from seismanta.plotting.refraPlot import Ui_MainWindow, QMainWindow
from seismanta.plotting.trace_table import TraceTableMixin, COLUMNS

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class Fake(TraceTableMixin):
    def __init__(self):
        self.main = SimpleNamespace(test_function=lambda: True)
        n = 4
        self.traces = SimpleNamespace(
            shot=np.array([0, 0, 1, 1]), receiver=np.array([0, 1, 0, 1]),
            offset=np.array([0., 5., 5., 0.]),
            npick=np.array([1, 0, 1, 0]),
            pick_times=[[0.01], [], [0.02], []],
            pick_times_min=[[0.009], [], [0.019], []],
            pick_times_max=[[0.011], [], [0.021], []],
            amplitudes=np.ones(n), file=np.zeros(n, dtype=int),
            trace=np.arange(n), t0_trace=np.zeros(n), dt_trace=np.full(n, .001),
            nsample_trace=np.full(n, 100), component=["Z"]*n)
        self.geom = SimpleNamespace(
            sht_dict={0: {"x": 0, "y": 0, "z": 0}, 1: {"x": 5, "y": 0, "z": 0}},
            rec_dict={0: {"x": 0, "y": 0, "z": 0}, 1: {"x": 5, "y": 0, "z": 0}})
        self.data = SimpleNamespace(general_sign=1)
        self.files = SimpleNamespace(names=["a.dat"])
        self.actual_traces = [0, 1]
        self.x = np.array([0., 5.])


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_scopes(tmp_path):
    w = Fake()
    for scope, n in ((0, 2), (1, 4), (2, 2)):
        out = tmp_path/f"t{scope}.csv"
        w.saveTable(str(out), scope)
        r = rows(out)
        assert r[0] == COLUMNS
        assert len(r) == n+1


def test_no_wave_animation_entry():
    class Window(QMainWindow, Ui_MainWindow):
        pass
    w = Window()
    w.setupUi(w)
    assert not hasattr(w, "Animation")
    assert hasattr(w, "Save_table")
    assert not hasattr(w, "animateLine")
