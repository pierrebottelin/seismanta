"""
Generalized Reciprocal Method (GRM, Palmer 1980), two layers (no Qt).

Shots as for the plus-minus method: A (towards +x) and B (towards -x) with
hodochrones of 2 segments (direct wave, refraction), optional offset shots
A', B' (phantoming) and centre shot C (V1 check).

The plus-minus method adds the times of A and B at the same geophone G. The
GRM takes the time of A at Y and of B at X, XY apart, with G halfway:

    velocity analysis   t_V = (t_AY - t_BX + T_AB) / 2
    time-depth          t_G = (t_AY + t_BX - (T_AB + XY / V')) / 2

The slope of t_V against x is 1/V' (V': refractor velocity). With XY = 0
this is the plus-minus method. At the optimum XY the up-going rays to X and
to Y leave the refractor at the same point: t_V is then the simplest
(straightest) and t_G shows the most detail. The optimum XY also gives the
mean velocity above the refractor:

    V_bar = V' sqrt(XY / (XY + 2 t_G V'))

The coverage (G with a time of A at Y and of B at X) widens with XY as long
as XY is below the crossover distance: Y and X then reach the refracted
arrivals of A and B from closer to their own shot.

Depth below G:  h = t_G V V' / sqrt(V'**2 - V**2), with V = V1 (direct
waves) or V = V_bar (optimum XY); both are computed.

XY values: multiples of the geophone spacing (median spacing if irregular).
The times at X and Y are interpolated between the neighbouring geophones
where they fall between two of them (odd multiples, irregular spacing).

Suggested XY: the straightest t_V (smallest RMS about its line); between
nearly equally straight ones, the closest to the theoretical
XY = 2 h tan(i_c) from V1, V' and the plus-minus depths (XY = 0).
"""

from dataclasses import dataclass, field

import numpy as np

from ..version import APP_NAME

from .intercept_times import Section
from .plus_minus import (SOURCES, _overlap, centre_check, crossover_distance,
                         offset_shift, reciprocal_time, refracted_time,
                         segment_range)

N_XY = 10           # largest XY: N_XY geophone spacings
MIN_POINTS = 3      # XY kept while it has at least this many points
MAX_GAP = 2.5       # times interpolated across at most this many spacings
IRREGULAR = 0.05    # spacing irregular if its scatter exceeds 5 %
# t_V as straight as the straightest one (suggestion): within 25 % + 0.02 ms
RMS_FACTOR, RMS_ABS = 1.25, 2e-5


def _worst(*sources):
    """Least reliable of the sources (measured < phantom < line)."""
    rank = [SOURCES.index(s) for s in sources if s in SOURCES]
    return SOURCES[max(rank)] if rank else None


@dataclass
class TimeTable:
    """Refracted times of one end shot at the geophones (finite only)."""

    x: np.ndarray
    t: np.ndarray
    source: list

    def at(self, x, tol, max_gap):
        """(time, source) at x: the geophone time, or interpolated between
        the two neighbours if they are less than max_gap apart."""
        xs = self.x
        if not len(xs) or x < xs[0] - tol or x > xs[-1] + tol:
            return np.nan, None
        j = int(np.argmin(np.abs(xs - x)))
        if abs(xs[j] - x) <= tol:
            return float(self.t[j]), self.source[j]
        hi = int(np.searchsorted(xs, x))
        lo = hi - 1
        if lo < 0 or hi >= len(xs) or xs[hi] - xs[lo] > max_gap:
            return np.nan, None
        w = (x - xs[lo]) / (xs[hi] - xs[lo])
        return (float((1 - w) * self.t[lo] + w * self.t[hi]),
                _worst(self.source[lo], self.source[hi]))


@dataclass
class GRMPoint:
    """GRM values at one position G (a geophone), for one XY."""

    x: float                   # G
    x_x: float                 # X = G - XY/2 (time of B)
    x_y: float                 # Y = G + XY/2 (time of A)
    t_ay: float
    t_bx: float
    source_a: str = None
    source_b: str = None
    t_v: float = np.nan
    t_g: float = np.nan
    depth: float = np.nan      # with V1
    depth_vbar: float = np.nan  # with V_bar of this XY

    @property
    def source(self):
        return _worst(self.source_a, self.source_b)

    @property
    def measured(self):
        return self.source_a == "measured" and self.source_b == "measured"


@dataclass
class XYResult:
    """GRM functions for one XY."""

    xy: float
    points: list
    velocity: float = np.nan   # V' from the velocity analysis
    from_fit: bool = False
    fit_points: int = 0
    fit_rms: float = np.nan    # RMS of t_V about its line (s)
    fit_line: tuple = (np.nan, np.nan)   # t_V = slope x + intercept
    t_g_mean: float = np.nan
    v_bar: float = np.nan
    coverage: dict = field(default_factory=dict)  # "A", "B", "both" G ranges

    @property
    def valid(self):
        """Points with a time-depth."""
        return [p for p in self.points if np.isfinite(p.t_g)]

    @property
    def extent(self):
        val = [p for p in self.valid if np.isfinite(p.depth)]
        if not val:
            return None
        return min(p.x for p in val), max(p.x for p in val)

    @property
    def n_measured(self):
        return sum(p.measured for p in self.valid)


@dataclass
class GRMResult:
    branch_a: object
    branch_b: object
    v1: float
    t_ab: float
    t_ab_picks: tuple
    step: float                # XY increment: geophone spacing
    irregular: bool            # irregular geophone spacing
    results: list              # XYResult, XY = 0, step, 2 step...
    suggested: float           # suggested XY (m)
    xy_theory: float           # 2 h tan(i_c) from XY = 0
    offsets: dict = field(default_factory=dict)
    centre: dict = None

    @property
    def xys(self):
        return [r.xy for r in self.results]

    def at(self, xy=None):
        """XYResult nearest to xy (None: the suggested one)."""
        xy = self.suggested if xy is None else xy
        return min(self.results, key=lambda r: abs(r.xy - xy))

    def section(self, xy, x_min, x_max, n=300):
        """Two-layer Section of one XY (depths with V1), for drawing and
        rays; constant beyond the depths."""
        r = self.at(xy)
        x = np.linspace(x_min, x_max, n)
        val = [p for p in r.valid if np.isfinite(p.depth)]
        pts, dip = {}, np.nan
        if val:
            gx = np.array([p.x for p in val])
            gz = np.array([p.depth for p in val])
            z = np.maximum(np.interp(x, gx, gz), 0.)
            if len(gx) > 1:
                dip = float(np.degrees(np.arctan(np.polyfit(gx, gz, 1)[0])))
            pts[1] = list(zip(gx, gz))
        else:
            z = np.zeros_like(x)
        vels = [{"velocity": self.v1, "apparent": [], "pairs": 0,
                 "true": True},
                {"velocity": r.velocity, "apparent": [], "pairs": 1,
                 "true": r.from_fit}]
        return Section(x, [z], vels, pts, [dip])


def geophone_step(rec_x, tol):
    """Median geophone spacing and whether the spacing is irregular."""
    xs = np.unique(np.round(np.asarray(rec_x, dtype=float), 6))
    d = np.diff(xs)
    d = d[d > tol]
    if not len(d):
        return 1., False
    step = float(np.median(d))
    return step, bool(np.max(np.abs(d - step)) > IRREGULAR * step)


def _table(branch, xs, picks, tol, complete, offset, off_picks, x_other,
           t_ab, from_pick):
    """Times of an end shot on segment 1 at the geophones xs and at the
    other end shot (the reciprocal time)."""
    rows = []
    for x in xs:
        t, s = refracted_time(branch, x, picks, tol, complete, offset,
                              off_picks, 1)
        if np.isfinite(t):
            rows.append((x, t, s))
    if from_pick or complete:
        rows.append((x_other, t_ab, "measured" if from_pick else "line"))
    rows.sort(key=lambda r: r[0])
    return TimeTable(np.array([r[0] for r in rows]),
                     np.array([r[1] for r in rows]), [r[2] for r in rows])


def _velocity(points, v1, branch_a, branch_b):
    """V' from the line through t_V (measured points if at least 3)."""
    meas = [p for p in points if p.measured]
    fit_set = meas if len(meas) >= MIN_POINTS else points
    out = {"velocity": np.nan, "from_fit": False, "fit_points": len(fit_set),
           "fit_rms": np.nan, "fit_line": (np.nan, np.nan)}
    if len(fit_set) >= 2:
        gx = np.array([p.x for p in fit_set])
        tv = np.array([p.t_v for p in fit_set])
        slope, icpt = np.polyfit(gx, tv, 1)
        out["fit_line"] = (float(slope), float(icpt))
        out["fit_rms"] = float(np.sqrt(np.mean((tv - (slope * gx + icpt))**2)))
        if slope > 0 and 1. / slope > v1:
            out["velocity"], out["from_fit"] = 1. / slope, True
    if not out["from_fit"]:
        va, vb = branch_a.velocities()[1], branch_b.velocities()[1]
        out["velocity"] = 2 * va * vb / (va + vb)
    return out


def depth_factor(v, v_ref):
    """h / t_G for velocity v above a refractor of velocity v_ref."""
    if not (np.isfinite(v) and np.isfinite(v_ref)) or v_ref <= v or v <= 0:
        return np.nan
    return v * v_ref / np.sqrt(v_ref**2 - v**2)


def mean_velocity(xy, t_g, v_ref):
    """V_bar = V' sqrt(XY / (XY + 2 t_G V')); nan if not defined."""
    if xy <= 0 or not np.isfinite(t_g) or t_g <= 0 or \
            not np.isfinite(v_ref):
        return np.nan
    v = float(v_ref * np.sqrt(xy / (xy + 2 * t_g * v_ref)))
    return v if v < v_ref else np.nan


def optimum_xy(v1, v_ref, t_g):
    """Theoretical optimum XY = 2 h tan(i_c) of a plane refractor."""
    f = depth_factor(v1, v_ref)
    if not np.isfinite(f) or not np.isfinite(t_g):
        return np.nan
    return float(2 * t_g * f * v1 / np.sqrt(v_ref**2 - v1**2))


def _suggest(results, xy_theory):
    usable = [r for r in results if np.isfinite(r.fit_rms)
              and len(r.valid) >= MIN_POINTS]
    if not usable:
        return 0.
    best = min(r.fit_rms for r in usable)
    near = [r for r in usable if r.fit_rms <= RMS_FACTOR * best + RMS_ABS]
    if np.isfinite(xy_theory):
        return min(near, key=lambda r: abs(r.xy - xy_theory)).xy
    return min(near, key=lambda r: r.fit_rms).xy


def grm(branch_a, branch_b, picks_a, picks_b, tol=0.01, complete=False,
        offset_a=None, offset_b=None, centre=None, n_xy=N_XY, step=None):
    """
    GRM interpretation of a reciprocal pair (two layers), for XY = 0, step,
    ..., n_xy step (as long as at least MIN_POINTS positions have both
    times).

    branch_a, branch_b: Branch of A (towards +x) and B (towards -x,
    x_B > x_A) with at least 2 segments; picks_*: dicts with "x" (shot),
    "rec_x", "t"; offset_a, offset_b, centre: (shot number, picks) or None;
    complete: phantom / straight-line times where a refracted pick is
    missing (as for the plus-minus method). step: XY increment, default the
    geophone spacing.
    """
    if branch_a.n_segments < 2 or branch_b.n_segments < 2:
        raise ValueError("both hodochrones need 2 segments")
    ba, bb = branch_a.truncated(2), branch_b.truncated(2)
    xa, xb = ba.x_shot, bb.x_shot
    rec = np.r_[picks_a["rec_x"], picks_b["rec_x"]]
    spacing, irregular = geophone_step(rec, tol)
    step = spacing if step is None else float(step)
    xs = np.unique(rec)
    xs = xs[(xs > xa + tol) & (xs < xb - tol)]
    v1 = float(np.mean([ba.velocities()[0], bb.velocities()[0]]))
    offsets = {}
    for role, br, pk, off in (("A'", ba, picks_a, offset_a),
                              ("B'", bb, picks_b, offset_b)):
        if off is not None:
            offsets[role] = offset_shift(role, br, pk, off[1], off[0], tol, 1)
    t_ab, t_picks = reciprocal_time(ba, bb, picks_a, picks_b, tol, 1)
    tab_a = _table(ba, xs, picks_a, tol, complete, offsets.get("A'"),
                   offset_a[1] if offset_a else None, xb, t_ab,
                   np.isfinite(t_picks[0]) or np.isfinite(t_picks[1]))
    tab_b = _table(bb, xs, picks_b, tol, complete, offsets.get("B'"),
                   offset_b[1] if offset_b else None, xa, t_ab,
                   np.isfinite(t_picks[0]) or np.isfinite(t_picks[1]))
    gap = MAX_GAP * spacing
    cov_a, cov_b = segment_range(ba, 1, xa, xb), segment_range(bb, 1, xa, xb)
    results = []
    for n in range(n_xy + 1):
        xy = n * step
        pts = []
        for g in xs:
            xx, xy_ = g - 0.5 * xy, g + 0.5 * xy
            if xx < xa - tol or xy_ > xb + tol:
                continue
            ta, sa = tab_a.at(xy_, tol, gap)
            tb, sb = tab_b.at(xx, tol, gap)
            p = GRMPoint(float(g), float(xx), float(xy_), ta, tb, sa, sb)
            if np.isfinite(ta) and np.isfinite(tb):
                p.t_v = 0.5 * (ta - tb + t_ab)
            pts.append(p)
        have = [p for p in pts if np.isfinite(p.t_v)]
        if n and len(have) < MIN_POINTS:
            break
        r = XYResult(xy, pts, **_velocity(have, v1, ba, bb))
        for p in have:
            p.t_g = 0.5 * (p.t_ay + p.t_bx - (t_ab + xy / r.velocity))
        if have:
            r.t_g_mean = float(np.mean([p.t_g for p in have]))
        r.v_bar = mean_velocity(xy, r.t_g_mean, r.velocity)
        f1 = depth_factor(v1, r.velocity)
        fb = depth_factor(r.v_bar, r.velocity)
        for p in have:
            p.depth = p.t_g * f1
            p.depth_vbar = p.t_g * fb
        sa = None if cov_a is None else (cov_a[0] - 0.5 * xy,
                                         cov_a[1] - 0.5 * xy)
        sb = None if cov_b is None else (cov_b[0] + 0.5 * xy,
                                         cov_b[1] + 0.5 * xy)
        r.coverage = {"A": sa, "B": sb, "both": _overlap(sa, sb)}
        results.append(r)
    r0 = results[0]
    xy_th = optimum_xy(v1, r0.velocity, r0.t_g_mean)
    cen = None
    if centre is not None:
        x_dir = min(crossover_distance(ba), crossover_distance(bb))
        cen = {"shot": centre[0], "x": centre[1]["x"],
               **centre_check(centre[1], x_dir, tol)}
    return GRMResult(ba, bb, v1, t_ab, t_picks, step, irregular, results,
                     _suggest(results, xy_th), xy_th, offsets, cen)


def report(res, xy=None):
    """Text of a GRM interpretation (xy: the chosen XY, default the
    suggested one), as written to file."""
    a, b = res.branch_a, res.branch_b
    r = res.at(xy)
    lines = [f"{APP_NAME} GRM interpretation (Generalized Reciprocal "
             "Method, two layers)", "",
             f"Shot A: {a.shot+1} at x = {a.x_shot:.2f} m (towards +x)",
             f"Shot B: {b.shot+1} at x = {b.x_shot:.2f} m (towards -x)"]
    if res.centre:
        c = res.centre
        lines.append(f"Centre shot: {c['shot']+1} at x = {c['x']:.2f} m, "
                     f"direct waves: {c['left']:.0f} m/s (left), "
                     f"{c['right']:.0f} m/s (right)")
    for role in ("A'", "B'"):
        o = res.offsets.get(role)
        if o is not None:
            lines.append(f"Offset shot {role}: {o.shot+1} at x = {o.x:.2f} m"
                         + (f", delta = {o.delta*1000:.2f} ms" if o.usable
                            else ": not usable"))
    lines += [f"V1 = {res.v1:.0f} m/s (direct waves of A and B)",
              f"Reciprocal time T_AB = {res.t_ab*1000:.2f} ms",
              f"Geophone spacing (XY step) = {res.step:.2f} m"
              + (" (irregular: times interpolated)" if res.irregular else ""),
              f"Theoretical optimum XY (V1, plus-minus depths) = "
              f"{res.xy_theory:.2f} m",
              f"Suggested XY (straightest velocity analysis) = "
              f"{res.suggested:.2f} m",
              f"Chosen XY = {r.xy:.2f} m", "",
              "XY[m]  V'[m/s]  fit  rms_tV[ms]  points  mean_tG[ms]  "
              "V_bar[m/s]"]
    for q in res.results:
        lines.append(f"{q.xy:6.2f} {q.velocity:8.0f}  "
                     f"{'yes' if q.from_fit else 'no ':3}  "
                     f"{q.fit_rms*1000:9.3f}  {len(q.valid):6d}  "
                     f"{q.t_g_mean*1000:10.2f}  {q.v_bar:9.0f}")
    lines += ["", f"Chosen XY = {r.xy:.2f} m: V' = {r.velocity:.0f} m/s, "
              f"V_bar = {r.v_bar:.0f} m/s",
              "x_G[m]  x_X[m]  x_Y[m]  t_AY[s]  t_BX[s]  t_V[s]  t_G[s]  "
              "depth_V1[m]  depth_Vbar[m]  source A  source B"]
    for p in r.points:
        lines.append(
            (f"{p.x:7.2f} {p.x_x:7.2f} {p.x_y:7.2f} {p.t_ay:8.4f} "
             f"{p.t_bx:8.4f} {p.t_v:8.4f} {p.t_g:8.4f} {p.depth:8.2f} "
             f"{p.depth_vbar:8.2f}  {p.source_a or '-':8}  "
             f"{p.source_b or '-':8}").rstrip())
    return "\n".join(lines) + "\n"
