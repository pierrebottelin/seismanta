"""
The STA/LTA pick does not depend on the polarity of the first swing: a trace
and its mirror image (-trace) give the same pick.
Run with: python -m pytest tests/test_sta_lta_polarity.py
"""

from types import SimpleNamespace as NS

import numpy as np

from seismanta.plotting.picking_auto import AutoPickMixin


class Fake(AutoPickMixin):
    def __init__(self, v, dt):
        self.data = NS(dt=dt, time=np.arange(v.shape[1])*dt, t0=0.)
        self.v = v
        self.actual_traces = [0]
        self.tr = [0]
        self.picks = []
        self.traces = NS(npick=[0], offset=[10.],
                         set_pick=lambda t, a, b, c: self.picks.append(a))
        self.v_max_trigger = 2000
        self.sta_lta_fmin = self.sta_lta_fmax = 0.


def trace(seed):
    dt, n = 0.0005, 4000
    t = np.arange(n)*dt
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)*0.3
    k = (t >= 0.3) & (t < 0.45)
    x[k] += 4*np.sin(2*np.pi*40*(t[k]-0.3))*np.hanning(k.sum())
    return x, dt


def pick(x, dt, threshold):
    f = Fake(x[None, :].copy(), dt)
    f.staLtaGather(0.02, 0.2, threshold)
    return f.picks[0]


def test_same_pick_for_both_polarities():
    for seed in range(6):
        x, dt = trace(seed)
        for thr in (3.0, 0.5):
            assert abs(pick(x, dt, thr)-pick(-x, dt, thr)) <= 2*dt, (seed, thr)


def test_pick_close_to_the_onset():
    x, dt = trace(0)
    assert 0.28 < pick(x, dt, 3.0) < 0.40
