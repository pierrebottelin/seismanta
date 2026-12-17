"""
The frequencies of the "Signal (FFT)" tab follow the sampling interval of the
traces shown, not the one of the first file read.
Run with: python -m pytest tests/test_fft_sampling_interval.py
"""

import numpy as np
from obspy import Stream, Trace

from seismanta.plotting.spectrum_tab import amplitude_spectra, gather_dt


def stream(delta, ntr=3, npts=512):
    st = Stream()
    for _ in range(ntr):
        tr = Trace(data=np.random.default_rng(0).normal(size=npts))
        tr.stats.delta = delta
        st.append(tr)
    return st


def test_dt_of_the_second_file():
    st = [stream(0.0005), stream(0.001)]
    # global dt (first file) is 0.5 ms, but the traces shown are in file 1
    dt, mixed = gather_dt(st, [1, 1, 1], [0, 1, 2], 0.0005)
    assert dt == 0.001 and not mixed
    freq, _ = amplitude_spectra(np.zeros((3, 512))+1., dt)
    assert abs(freq[-1]-500.) < 1e-9          # Nyquist of dt = 1 ms


def test_first_file_dt():
    st = [stream(0.0005), stream(0.001)]
    dt, mixed = gather_dt(st, [0, 0], [0, 1], 0.001)
    assert dt == 0.0005 and not mixed
    freq, _ = amplitude_spectra(np.ones((2, 512)), dt)
    assert abs(freq[-1]-1000.) < 1e-9


def test_mixed_gather_warns():
    st = [stream(0.0005), stream(0.001)]
    dt, mixed = gather_dt(st, [0, 0, 1], [0, 1, 0], 0.0005)
    assert dt == 0.0005 and mixed


def test_default_when_unreadable():
    dt, mixed = gather_dt([], [0, 0], [0, 1], 0.002)
    assert dt == 0.002 and not mixed
