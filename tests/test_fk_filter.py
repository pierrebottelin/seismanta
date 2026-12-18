"""
f-k filter: velocity band rejection, signed offsets, gaps and irregular
spacing. Run with: python -m pytest tests/test_fk_filter.py
"""

import numpy as np
import pytest

from seismanta.plotting.fk_filter import (FKFilter, FKGeometryError,
                                          regular_grid)

DT = 0.001
NS = 600


def event(x, v, t0=0.05, f0=40.):
    """Ricker-like wavelet travelling at v from x = 0 (both directions)."""
    t = np.arange(NS)*DT
    tt = t[None, :]-t0-np.abs(x)[:, None]/v
    a = (np.pi*f0*tt)**2
    return (1-2*a)*np.exp(-a)


def rms(a):
    return np.sqrt(np.mean(a**2))


def test_regular_grid_with_gap():
    x = np.arange(24)*2.
    keep = np.delete(np.arange(24), [5, 6])
    dx, pos, n = regular_grid(x[keep])
    assert dx == pytest.approx(2.) and n == 24
    assert list(pos) == list(keep)


def test_irregular_spacing_refused():
    x = np.arange(24)*2.
    x[10] += 0.8
    with pytest.raises(FKGeometryError, match="irregular"):
        regular_grid(x)
    with pytest.raises(FKGeometryError):
        regular_grid(np.arange(4)*2.)
    with pytest.raises(FKGeometryError, match="same position"):
        regular_grid(np.repeat(np.arange(12)*2., 2))


@pytest.mark.parametrize("x", [np.arange(1, 25)*2.,          # shot at the end
                               (np.arange(24)-12)*2.+1.,     # shot inside
                               -np.arange(1, 25)*2.])        # negative side
def test_ground_roll_removed_fast_wave_kept(x):
    fast, slow = event(x, 1500.), event(x, 200., f0=25.)
    flt = FKFilter(fast+slow, x, DT)
    out = flt.filtered(0., 300.)
    assert rms(out-fast) < 0.35*rms(slow)
    assert rms(out-fast) < 0.35*rms(fast)


def test_air_wave_band_keeps_slower_and_faster():
    # the wavenumber resolution is 1/aperture: a 24 m long line cannot
    # separate a narrow band around the air wave, a longer one can
    x = (np.arange(48)-24)*2.+1.
    air, rest = event(x, 340., f0=25.), event(x, 1200., f0=25.)
    ground = event(x, 150., f0=20.)
    flt = FKFilter(air+rest+ground, x, DT)
    out = flt.filtered(250., 450.)
    assert rms(out-rest-ground) < 0.3*rms(air)


def test_nothing_rejected_gives_input_back():
    x = np.arange(24)*2.
    d = event(x, 800.)
    flt = FKFilter(d, x, DT)
    assert np.allclose(flt.filtered(5e5, 6e5, 0.02), d, atol=1e-3*rms(d))
    # same with a dead trace interpolated for the transform
    keep = np.delete(np.arange(24), 7)
    flt = FKFilter(d[keep], x[keep], DT)
    assert flt.nmissing == 1
    assert flt.filtered(5e5, 6e5, 0.02).shape == d[keep].shape


def test_trace_order_does_not_matter():
    x = np.arange(24)*2.-10.
    d = event(x, 200.)+event(x, 1500.)
    order = np.random.RandomState(0).permutation(24)
    a = FKFilter(d, x, DT).filtered(0., 300.)
    b = FKFilter(d[order], x[order], DT).filtered(0., 300.)
    assert np.allclose(a[order], b, atol=1e-9)


@pytest.mark.parametrize("sign", [1., -1.])
def test_display_sign_towards_plus_x_is_positive_k(sign):
    x = sign*np.arange(1, 49)*2.
    flt = FKFilter(event(x, 400., f0=30.), x, DT)
    k, freq, amp = flt.spectrum(flt.grid)
    i, j = np.unravel_index(np.argmax(amp), amp.shape)
# waves go towards +x if the line is at x > 0 (shot at 0), towards -x else
    assert np.sign(k[j]) == sign
    assert abs(freq[i]/k[j]) == pytest.approx(400., rel=0.25)
