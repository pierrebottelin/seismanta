"""Plus-minus window with 2 and 3 layers (offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np                                          # noqa: E402
import pytest                                               # noqa: E402
from matplotlib.backend_bases import MouseEvent             # noqa: E402
from PyQt5 import QtWidgets                                 # noqa: E402

from seismanta.plotting.plus_minus_window import (            # noqa: E402
    PairDialog, PlusMinusWindow)
from test_plus_minus_3_layers import branch, times          # noqa: E402

H1, H2, L = 3., 8., 120.


APP = []


def _app():
    # kept alive for the whole session (else Qt crashes at the next window)
    if not APP:
        APP.append(QtWidgets.QApplication.instance()
                   or QtWidgets.QApplication([]))
    return APP[0]


def _picks():
    x = np.arange(0., L + 0.1, 2.)
    return {i: {"x": xs, "rec_x": x, "t": times(xs, x, H1, H2), "files": []}
            for i, xs in enumerate((0., L))}


def _window(n_layers, tmp=None):
    _app()
    w = PlusMinusWindow(_picks(), dx=2.)
    w.resize(1400, 1000)
    w.set_layers(n_layers)
    w.chosen = {"A": 0, "B": 1}
    for b in (branch(0, 0., 1, L, H1, H2), branch(1, L, -1, L, H1, H2)):
        w.branches[(b.shot, b.direction)] = b.truncated(n_layers)
    w.set_shots([0, 1])
    return w


def test_dialog_asks_the_layers():
    _app()
    dlg = PairDialog(_picks(), 0.5, n_layers=3)
    assert dlg.n_layers() == 3
    dlg.layers.setCurrentIndex(0)
    assert dlg.n_layers() == 2
    assert dlg.choice()["A"] == 0 and dlg.choice()["B"] == 1


def test_three_layers_window(tmp_path):
    w = _window(3)
    res = w.result
    assert res is not None and res.n_layers == 3
    assert w.term_box.isEnabled() and w.term_box.count() == 2
    assert res.interfaces[1].valid and not res.interfaces[0].valid
    text = w.summary.toPlainText()
    assert "INTERFACE 2" in text and "h1 interpolated" in text
    # coverage panel: one row per interface
    assert len(w.ax_cov.get_yticks()) == 2
    # terms of interface 2, hover a geophone: triangle drawn
    w.term_box.setCurrentIndex(1)
    assert w.term_k == 2
    val = w.result.interfaces[1].valid          # result computed again
    g = val[len(val) // 2]
    w.canvas.draw()
    px, py = w.ax_model.transData.transform((g.x, 0.))
    w.on_move(MouseEvent("motion_notify_event", w.canvas, px, py))
    assert w.hover_geo is g and w.ray_artists
    fname = w.save(str(tmp_path / "pm.txt"))
    assert "three layers" in open(fname, encoding="utf-8").read()
    assert os.path.exists(tmp_path / "pm.png")
    # back to 2 layers: hodochrones truncated, one interface
    w.set_layers(2)
    w.redraw()
    assert w.result.n_layers == 2 and not w.term_box.isEnabled()
    assert all(b.n_segments == 2 for b in w.branches.values())


def test_three_layers_need_three_segments():
    w = _window(2)
    w.set_layers(3)
    w.redraw()
    assert w.result is None
    assert "3 segments" in w.missing


@pytest.mark.parametrize("complete", [False, True])
def test_two_layers_window(complete):
    w = _window(2)
    w.complete_box.setChecked(complete)
    assert w.result.n_layers == 2
    assert "INTERFACE 1" in w.summary.toPlainText()


def _mouse(w, name, x, t):
    w.canvas.draw()
    px, py = w.ax_data.transData.transform((x, t))
    return MouseEvent(name, w.canvas, px, py, button=1)


def test_edit_hodochrone_updates_the_interpretation():
    w = _window(3)
    assert w.edit_button.isEnabled()
    start = w.result.interfaces[1].coverage["A"][0]
    w.start_edit((0, 1))
    assert w.editing and w.result is not None       # live, not "missing"
    # breakpoint 2 of A (start of segment 3) moved along segment 2, to 40 m
    x, t = w.current.points[2]
    t40 = w.current.predict(np.array([40.]))[0]
    w.on_press(_mouse(w, "button_press_event", x, t))
    assert w.drag == 2
    w.on_move(_mouse(w, "motion_notify_event", 40., t40))
    w.on_release(_mouse(w, "button_release_event", 40., t40))
    assert w.result.interfaces[1].coverage["A"][0] == pytest.approx(40.,
                                                                    abs=0.5)
    assert "Editing shot 1" in w.status.text()
    w.validate()
    assert not w.editing and w.branches[(0, 1)].n_segments == 3
    # Esc while editing: hodochrone and interpretation as before
    before = list(w.branches[(0, 1)].points)
    w.start_edit((0, 1))
    x, t = w.current.points[2]
    w.on_press(_mouse(w, "button_press_event", x, t))
    w.on_move(_mouse(w, "motion_notify_event", start, t - 0.005))
    w.on_release(_mouse(w, "button_release_event", start, t - 0.005))
    w.cancel_branch()
    assert w.branches[(0, 1)].points == before
    assert w.result.interfaces[1].coverage["A"][0] == pytest.approx(40.,
                                                                    abs=0.5)