"""
Files with different sampling intervals / lengths: the gather on the screen is
read with the values of its own file (time axis, zooms, interpolation of
traces of another file). Run with: python -m pytest tests/test_file_sampling.py
"""

from types import SimpleNamespace

import numpy as np
from obspy import Stream, Trace

from seismanta.data.data import Data
from seismanta.plotting.gathers import GatherMixin
from seismanta.plotting.zoom import ZoomMixin


def make_data():
    """File 0: 1 ms, 4000 samples; file 1: 0.5 ms, 4000 samples."""
    d = Data.__new__(Data)
    d.t0 = 0.
    d.file_dt = [0.001, 0.0005]
    d.file_nsamp = [4000, 4000]
    d.dt, d.nsamp = 0.0005, 4000            # smallest dt, largest nsamp
    d.tmax = d.dt*d.nsamp
    d.time = d.t0+d.dt*np.arange(d.nsamp)
    return d


class Window(ZoomMixin, GatherMixin):
    def __init__(self, data):
        self.data = data
        self.time_window = None
        self.i_zooms = 0
        self.zooms = [[0., 10., 0, 3999]]
        self.nt_mn, self.nt_mx = 0, 3999
        self.nt_0 = 0
        self.time = data.time


def test_set_sampling_switches_values():
    d = make_data()
    assert d.setSampling(0)
    assert d.dt == 0.001 and d.nsamp == 4000
    assert abs(d.time[-1]-3.999) < 1e-9 and abs(d.tmax-4.0) < 1e-9
    assert not d.setSampling(0)             # nothing changed
    assert d.setSampling(1) and d.dt == 0.0005
    assert not d.setSampling(None) and not d.setSampling(5)


def test_zoom_keeps_times():
    w = Window(make_data())
    w.zooms[0][2:4] = [1000, 3000]          # 0.5 s to 1.5 s at 0.5 ms
    w.nt_mn, w.nt_mx = 1000, 3000
    w.applyFileSampling(0)                  # file at 1 ms
    assert w.zooms[0][2:4] == [500, 1500]
    assert (w.nt_mn, w.nt_mx) == (500, 1500)
    assert abs(w.time_plt_max-1.5) < 1e-9
    assert w.time is w.data.time and w.data.dt == 0.001


def test_time_window_in_seconds_is_kept():
    w = Window(make_data())
    w.time_window = 0.8
    w.applyFileSampling(0)
    assert w.nt_mx == 800                   # 0.8 s at 1 ms


def test_trace_of_other_file_on_the_grid():
    d = make_data()
    st = Stream()
    for delta in (0.001, 0.0005):
        tr = Trace(data=np.sin(2*np.pi*10*np.arange(4000)*delta))
        tr.stats.delta = delta
        st.append(tr)
    d.st = [Stream([st[0]]), Stream([st[1]])]
    w = Window(d)
    w.applyFileSampling(0)                  # grid at 1 ms
    a = w.traceOnGrid(0, 0)
    b = w.traceOnGrid(1, 0)                 # 0.5 ms trace on the 1 ms grid
    assert len(a) == len(b) == 4000
    n = 1900                                # before the end of the short file
    assert np.allclose(a[:n], b[:n], atol=0.05)
    assert np.all(b[2100:] == 0.)           # file 1 only lasts 2 s
