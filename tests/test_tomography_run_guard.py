# -*- coding: utf-8 -*-
"""
While the inversion runs (in the main thread, with processEvents), the
tomography window blocks window closes and clicks elsewhere, and unlocks
everything at the end, also when the inversion fails.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np                                          # noqa: E402
from PyQt5 import QtCore, QtTest, QtWidgets                 # noqa: E402

from seismanta.plotting.inversion_results import (          # noqa: E402
    InversionData, InversionResultsWindow)


def _app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _data():
    sx = np.repeat([0., 50.], 5)
    gx = np.tile(np.arange(5)*10.+5., 2)
    return InversionData(shot_x=sx, rec_x=gx, t_obs=np.abs(gx-sx)/2.)


def _click(widget):
    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton)


def test_guard_during_run():
    app = _app()
    seen = {}
    other = QtWidgets.QPushButton("other window")
    clicked = []
    other.clicked.connect(lambda: clicked.append(1))
    other.show()
    dialog = QtWidgets.QDialog()
    dialog_button = QtWidgets.QPushButton("ok", dialog)
    dialog_clicked = []
    dialog_button.clicked.connect(lambda: dialog_clicked.append(1))

    def run(settings):
        w.start_run(_data())
        seen["guard"] = w.guard is not None
# click in another window: blocked; in a dialog: let through
        _click(other)
        _click(dialog_button)
# the tomography window cannot be closed
        w.close()
        seen["visible"] = w.isVisible()
        raise RuntimeError("test failure")

    w = InversionResultsWindow(data=_data(), settings={}, run=run)
    w.show()
    w._run_clicked()
    assert seen["guard"]
    assert seen["visible"]
    assert not clicked
    assert dialog_clicked
# failure: window usable again, guard removed, can be closed
    assert not w.running
    assert w.guard is None
    w.close()
    assert not w.isVisible()
    other.close()


def test_more_unlocks_on_failing_slot():
    _app()
    w = InversionResultsWindow(data=_data(), settings={}, run=lambda s: None)

    def fail(n):
        w.start_run(_data())
        raise RuntimeError("slot failure")

    w.continue_requested.connect(fail)
    hook = __import__("sys").excepthook
    try:
        __import__("sys").excepthook = lambda *a: None
        w._more_clicked()
    finally:
        __import__("sys").excepthook = hook
    assert not w.running
    assert w.guard is None
    w.close()
