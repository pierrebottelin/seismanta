"""
Menu Revert (last menu): Revert to original (this shot / all shots), with a
warning; the old entries of the Display and Filter menus are gone.
Run with: python -m pytest tests/test_revert_menu.py
"""

from types import SimpleNamespace

from PyQt5 import QtWidgets

from seismanta.plotting.refraPlot import Ui_MainWindow, QMainWindow
from seismanta.plotting.trace_processing import ProcessingMixin

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class Fake(ProcessingMixin, QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.main = SimpleNamespace(test_function=lambda: True)
        self.calls = []

    def original(self):
        self.calls.append("all")

    def originalScreen(self):
        self.calls.append("shot")


def answer_with(monkeypatch, button):
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning",
                        staticmethod(lambda *a, **k: button))


def test_ok_reverts_the_right_scope(monkeypatch):
    answer_with(monkeypatch, QtWidgets.QMessageBox.Ok)
    w = Fake()
    w.revertThisShot()
    w.revertAllShots()
    assert w.calls == ["shot", "all"]


def test_cancel_does_nothing(monkeypatch):
    answer_with(monkeypatch, QtWidgets.QMessageBox.Cancel)
    w = Fake()
    w.revertThisShot()
    w.revertAllShots()
    assert w.calls == []


def test_old_entries_removed():
    class Window(QMainWindow, Ui_MainWindow):
        pass
    w = Window()
    w.setupUi(w)
    for name in ("originalDataScreen", "originalDataAll", "RevertOriginal"):
        assert not hasattr(w, name), name
    for menu in (w.plotMenu, w.Filter, w.Utilities):
        texts = [a.text().lower() for a in menu.actions()]
        assert not any("original" in t for t in texts), texts


def test_revert_this_shot_clears_filtered_all():
    from seismanta.plotting.trace_processing import ProcessingMixin
    import numpy as np
    from obspy import Stream, Trace

    class Win(ProcessingMixin):
        def __init__(self):
            tr = Trace(data=np.ones(4, dtype=np.float32))
            self.data = SimpleNamespace(st=[Stream([tr.copy()])],
                                        st_ori=[Stream([tr.copy()])])
            self.traces = SimpleNamespace(file=[0], trace=[0])
            self.actual_traces = [0]
            self.main = SimpleNamespace(
                test_function=lambda: True,
                utilities=SimpleNamespace(filtered=True, filtered_all=True))
            self.main_text = ""

        def drawNew(self, flag):
            pass

        def setHelp(self, text):
            pass

    w = Win()
    w.originalScreen()
    assert not w.main.utilities.filtered
    assert not w.main.utilities.filtered_all


def test_highlighted_menu_title():
    from seismanta.plotting.menu_style import highlight_menu_title
    plain = QtWidgets.QMenuBar()
    styled = QtWidgets.QMenuBar()
    for bar in (plain, styled):
        bar.addMenu("Mute")
        bar.addMenu("Interpret")
    highlight_menu_title(styled, "Interpret")
    for bar in (plain, styled):
        bar.resize(500, 30)
        bar.show()
    app.processEvents()
    w = [b.actionGeometry(b.actions()[i]).width()
         for b in (plain, styled) for i in (0, 1)]
    assert w[3] > w[1]                  # Interpret is wider (icon, bold)
    assert w[2] == w[0]                 # Mute is not changed
