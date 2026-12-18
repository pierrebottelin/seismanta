"""
Tau-p transform: a straight event gives a spot at (v, tau), an isolated
strong trace does not (semblance). Run with: python -m pytest tests/test_taup.py
"""

import numpy as np
import pytest

from seismanta.plotting.taup_tab import tau_p_transform

DT = 0.001
NS = 800


def linear_event(x, v, tau0, f0=40.):
    t = np.arange(NS)*DT
    tt = t[None, :]-tau0-np.abs(x)[:, None]/v
    a = (np.pi*f0*tt)**2
    return (1-2*a)*np.exp(-a)


@pytest.mark.parametrize("mode", ["Semblance", "Envelope stack", "Stack"])
def test_spot_at_velocity_and_intercept(mode):
    x = np.arange(1, 31)*2.
    d = linear_event(x, 800., 0.1)
    vel = np.arange(300., 2000., 20.)
    out = tau_p_transform(d, x, DT, vel, 400, mode=mode)
    iv, it = np.unravel_index(np.argmax(out), out.shape)
    assert vel[iv] == pytest.approx(800., abs=60.)
    assert it*DT == pytest.approx(0.1, abs=0.02)


def test_both_sides_of_the_shot_count():
    x = np.concatenate([-np.arange(1, 16)*2., np.arange(1, 16)*2.])
    d = linear_event(x, 800., 0.1)
    out = tau_p_transform(d, x, DT, np.arange(300., 2000., 20.), 400)
    iv, it = np.unravel_index(np.argmax(out), out.shape)
    assert out[iv, it] > 0.9


def test_semblance_ignores_one_strong_trace():
    x = np.arange(1, 31)*2.
    d = np.zeros((30, NS))
    d[3, 300:310] = np.hanning(10)*100.
    vel = np.arange(300., 2000., 20.)
    assert tau_p_transform(d, x, DT, vel, 400).max() < 0.2
    # the plain stack of the same data gives a curve of large values
    assert tau_p_transform(d, x, DT, vel, 400, mode="Stack").max() > 0.1
