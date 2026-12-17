"""GRM (two layers) on synthetic first arrivals: flat, dipping and stepped
refractors, regular and irregular geophone spacing."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np                                          # noqa: E402
import pytest                                               # noqa: E402
from matplotlib.backend_bases import MouseEvent             # noqa: E402
from PyQt5 import QtWidgets                                 # noqa: E402

from seismanta.utilities.grm import (depth_factor, grm,     # noqa: E402
                                     mean_velocity, optimum_xy, report)
from seismanta.utilities.intercept_times import Branch      # noqa: E402

V1, V2, L, DX = 500., 2000., 100., 2.
APP = []


def first_arrivals(x_shot, rec, depth, du=0.02):
    """
    First arrivals of a two-layer model with refractor depth(x): direct
    wave, or head wave down to p, along the refractor (its length) to q,
    up to the receiver (minimum over p and q on a fine grid).
    """
    u = np.arange(-10., L + 10. + du, du)
    z = depth(u)
    s = np.r_[0., np.cumsum(np.hypot(np.diff(u), np.diff(z)))]
    out = []
    for r in rec:
        direct = abs(r - x_shot) / V1
        if abs(r - x_shot) < 1e-9:
            out.append(0.)
            continue
        lo, hi = sorted((x_shot, r))
        m = (u >= lo) & (u <= hi)
        uu, zz, ss = u[m], z[m], s[m]
        down = np.hypot(uu - x_shot, zz) / V1
        up = np.hypot(r - uu, zz) / V1
        if r > x_shot:          # down at p <= up at q
            head = np.min(ss / V2 + up
                          + np.minimum.accumulate(down - ss / V2))
        else:                   # down at p >= up at q
            head = np.min(up - ss / V2 + np.minimum.accumulate(
                (down + ss / V2)[::-1])[::-1])
        out.append(min(direct, head))
    return np.array(out)


def picks(depth, rec=None):
    rec = np.arange(0., L + 0.1, DX) if rec is None else rec
    return {i: {"x": xs, "rec_x": rec, "t": first_arrivals(xs, rec, depth),
                "files": []}
            for i, xs in enumerate((0., L))}


def branch(shot, p, d, depth):
    """Hodochrone of 2 segments drawn from the exact flat-layer model of
    the depth below the shot (as a user would, approximately)."""
    x_shot = p["x"]
    h = float(depth(np.array([x_shot]))[0])
    tau = 2 * h * np.sqrt(1 / V1**2 - 1 / V2**2)
    xc = tau / (1 / V1 - 1 / V2)
    b = Branch(shot, x_shot, d, 0.)
    assert b.add_point(x_shot + d * xc, xc / V1) is None
    assert b.add_point(x_shot + d * L, tau + L / V2) is None
    return b


def run(depth, rec=None, **kw):
    pk = picks(depth, rec)
    return grm(branch(0, pk[0], 1, depth), branch(1, pk[1], -1, depth),
               pk[0], pk[1], tol=0.1, **kw)


def flat(h):
    return lambda x: np.full(np.shape(x), h)


def test_formulas():
    # flat layer: t_G = h cos(ic) / V1 and V_bar = V1 at the optimum XY
    h = 5.
    cos = np.sqrt(1 - (V1 / V2)**2)
    t_g = h * cos / V1
    xy = optimum_xy(V1, V2, t_g)
    assert xy == pytest.approx(2 * h * V1 / np.sqrt(V2**2 - V1**2))
    assert mean_velocity(xy, t_g, V2) == pytest.approx(V1)
    assert t_g * depth_factor(V1, V2) == pytest.approx(h)
    assert np.isnan(mean_velocity(0., t_g, V2))


def test_flat_refractor():
    h = 5.
    res = run(flat(h))
    assert not res.irregular and res.step == pytest.approx(DX)
    assert res.v1 == pytest.approx(V1, rel=1e-3)
    assert res.xys[:3] == pytest.approx([0., 2., 4.])
    assert res.xy_theory == pytest.approx(
        2 * h * V1 / np.sqrt(V2**2 - V1**2), rel=0.02)
    for r in res.results[:4]:
        assert r.from_fit and r.velocity == pytest.approx(V2, rel=0.01)
        for p in r.valid:
            assert p.depth == pytest.approx(h, rel=0.02)
    # flat: every t_V straight, the suggestion is the closest to theory
    assert res.suggested == pytest.approx(2.)
    # the coverage widens with XY (XY below the crossover distance)
    c0, c4 = res.at(0.).coverage["both"], res.at(4.).coverage["both"]
    assert c4[1] - c4[0] == pytest.approx(c0[1] - c0[0] + 4.)
    assert len(res.at(4.).valid) > len(res.at(0.).valid)
    text = report(res, 2.)
    assert "Chosen XY = 2.00 m" in text and "GRM" in text


def test_dipping_refractor():
    def dip(x):
        return 4. + 0.06 * np.asarray(x)
    res = run(dip)
    r = res.at(None)
    assert r.velocity == pytest.approx(V2, rel=0.03)
    for p in r.valid:
        # depth perpendicular to the refractor, as in plus-minus
        assert p.depth == pytest.approx(dip(p.x) * np.cos(np.arctan(0.06)),
                                        rel=0.05)


def test_step_refractor_optimum_xy_is_straighter():
    def step(x):
        return np.where(np.asarray(x) < 50., 4., 8.)
    res = run(step, complete=True)
    r0 = res.at(0.)
    best = min((r for r in res.results if len(r.valid) > 10),
               key=lambda r: r.fit_rms)
    assert best.xy > 0 and best.fit_rms < 0.7 * r0.fit_rms
    assert res.suggested > 0


def test_irregular_spacing():
    rng = np.random.default_rng(1)
    rec = np.arange(0., L + 0.1, DX)
    rec[1:-1] += rng.uniform(-0.4, 0.4, len(rec) - 2)
    res = run(flat(5.), rec)
    assert res.irregular
    for r in res.results[:4]:
        assert len(r.valid) > 20
        for p in r.valid:
            assert p.depth == pytest.approx(5., rel=0.03)


def test_two_segments_needed():
    b = Branch(0, 0., 1, 0.)
    b.add_point(10., 0.02)
    pk = {"x": 0., "rec_x": np.array([20.]), "t": np.array([0.03])}
    with pytest.raises(ValueError):
        grm(b, b, pk, pk)


# Window ----------------------------------------------------------------------

def _app():
    if not APP:
        APP.append(QtWidgets.QApplication.instance()
                   or QtWidgets.QApplication([]))
    return APP[0]


def _window():
    from seismanta.plotting.grm_window import GRMWindow
    _app()
    depth = flat(5.)
    pk = picks(depth)
    w = GRMWindow(pk, dx=DX)
    w.resize(1400, 1100)
    w.chosen = {"A": 0, "B": 1}
    for b in (branch(0, pk[0], 1, depth), branch(1, pk[1], -1, depth)):
        w.branches[(b.shot, b.direction)] = b
    w.set_shots([0, 1])
    return w


def test_window(tmp_path):
    w = _window()
    res = w.result
    assert res is not None and w.xy_box.count() == len(res.xys) + 1
    assert w.xy_result().xy == pytest.approx(res.suggested)
    text = w.summary.toPlainText()
    assert "OPTIMUM XY" in text and "V_bar" in text
    # choose XY = 0: the plus-minus
    w.xy_box.setCurrentIndex(w.xy_box.findData(0.))
    assert w.xy_choice == 0. and w.xy_result().xy == 0.
    # XY = 4 m, hover a geophone: rays to X and Y
    w.xy_box.setCurrentIndex(w.xy_box.findData(4.))
    val = w.xy_result().valid
    p = val[len(val) // 2]
    w.canvas.draw()
    px, py = w.ax_model.transData.transform((p.x, 0.))
    w.on_move(MouseEvent("motion_notify_event", w.canvas, px, py))
    assert w.hover_geo is p and w.ray_artists
    assert p.x_y - p.x_x == pytest.approx(4.)
    fname = w.save(str(tmp_path / "grm.txt"))
    assert "Chosen XY = 4.00 m" in open(fname, encoding="utf-8").read()
    assert os.path.exists(tmp_path / "grm.png")


def test_window_without_hodochrone():
    from seismanta.plotting.grm_window import GRMWindow
    _app()
    w = GRMWindow(picks(flat(5.)), dx=DX)
    w.chosen = {"A": 0, "B": 1}
    w.set_shots([0, 1])
    assert w.result is None and "hodochrones of A and B" in w.missing
    assert not w.xy_box.isEnabled()


def test_dialog_without_layer_choice():
    from seismanta.plotting.plus_minus_window import PairDialog
    _app()
    dlg = PairDialog(picks(flat(5.)), 0.5, layer_choices=(2,),
                     title="GRM: shots")
    assert dlg.n_layers() == 2 and not dlg.layers.isVisible()
