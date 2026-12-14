import numpy as np
import pytest

from seismanta.colour_scale import (ColourScale, auto_limits, known_cmap,
                                    outside)


def test_auto_limits_rounded_to_100():
    start = np.linspace(310., 3990., 500)
    final = np.linspace(250., 4420., 500)
    lo, hi = auto_limits(start, final)
    assert lo % 100 == 0 and hi % 100 == 0
    assert lo < hi


def test_special_levels_cyan_at_1500():
    s = ColourScale(cmap="specialP")
    lev = s.levels((300., 4000.))
    assert len(lev) == 128
    assert np.isclose(lev[127//4], 1500.) or 1500. in lev
    assert np.all(np.diff(lev) > 0)
    # cyan outside the scale: evenly spaced levels, flagged
    assert not s.special_ok((200., 1200.))
    assert np.allclose(np.diff(s.levels((200., 1200.))),
                       1000./127.)


def test_colormap_under_over_and_reverse():
    s = ColourScale(cmap="viridis", reverse=True)
    cm = s.colormap()
    assert np.allclose(cm(0.), ColourScale(cmap="viridis").colormap()(1.))
    assert cm.get_under()[0] > 0.9          # pink
    assert known_cmap("rainbow") and known_cmap("specialS")
    assert not known_cmap("no_such_map")


@pytest.mark.parametrize("ext", [".json", ".clr", ".txt"])
def test_save_load_round_trip(tmp_path, ext):
    s = ColourScale(True, 500., 3500., "turbo", True)
    f = tmp_path / f"scale{ext}"
    s.save(f)
    cur = ColourScale(True, 100., 900., "viridis")
    r = ColourScale.load(f, cur)
    assert r.fixed
    if ext == ".json":
        assert (r.vmin, r.vmax, r.cmap, r.reverse) == (500., 3500., "turbo",
                                                       True)
    elif ext == ".clr":      # colours only: limits of the current scale
        assert (r.vmin, r.vmax) == (100., 900.)
        assert np.allclose(r.colormap()(0.)[:3], s.colormap()(0.)[:3],
                           atol=0.01)
    else:                    # limits only: colours of the current scale
        assert (r.vmin, r.vmax, r.cmap) == (500., 3500., "viridis")


def test_load_rejects_bad_json(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text('{"min_m_s": 10, "max_m_s": 5}')
    with pytest.raises(ValueError):
        ColourScale.load(f)


def test_outside():
    assert outside([100, 500, 5000], (300, 4000)) == (1, 1)
