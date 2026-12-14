# -*- coding: utf-8 -*-
"""
Velocity colour scale of the tomography models (final and starting model),
as the resistivity colour scale of geoelec-ert, but LINEAR in velocity (m/s).

Automatic (default): from the models (1 - 99 % quantiles, rounded to
100 m/s). Fixed: min / max chosen by the user, to compare several profiles
with the same colours. A scale can be saved and read again in three formats:

  .json  SeisManta (everything: min, max, colour map, reversed, custom
         colours)
  .clr   Surfer colour map: colours only, positions 0-100 % of the range
         (set the Surfer colour scale limits to min and max).
  .txt   contour values: their number, then one velocity per line (limits
         only, equally spaced from min to max).

The "Special" colour maps put the cyan colour at 1500 m/s (P waves: water)
or at 500 m/s (S waves): their colour levels are not equally spaced.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

DEFAULT_CMAP = "specialP"
N_COLORS = 128                   # colour levels of the model plots
N_CONTOURS = 17                  # contour values written in a .txt file
N_SURFER = 21                    # colour nodes written in a Surfer .clr
UNDER, OVER = "pink", "darkred"  # velocities below / above the scale

# Colours of the "Special" maps; cyan at SPECIAL_CYAN m/s
SPECIAL_COLORS = ['violet', 'darkgreen', 'forestgreen', 'cyan', 'blue',
                  'springgreen', 'lime', 'greenyellow', 'yellow', 'yellow',
                  'gold', 'orange', 'orangered', 'red']
SPECIAL_CYAN = {"specialP": 1500., "specialS": 500.}

# short list for students: (name, menu text, tooltip)
CURATED = [
    ("specialP", "Special P (cyan = 1500 m/s)",
     "Cyan at the velocity of P waves in water (1500 m/s): saturated "
     "sediments are easy to spot. Needs a maximum above 1500 m/s."),
    ("specialS", "Special S (cyan = 500 m/s)",
     "Same idea for S waves: cyan at 500 m/s."),
    ("rainbow", "rainbow (colorcet rainbow4)",
     "Rainbow with perceptually uniform steps (colorcet)."),
    ("viridis", "viridis",
     "Perceptually uniform: equal velocity steps look equally different. "
     "Readable in grey and by colour-blind readers."),
    ("cividis", "cividis (colour-blind safe)",
     "Designed to be read the same by colour-blind readers."),
    ("turbo", "turbo (improved rainbow)",
     "A rainbow with smoother transitions than jet: bright, but fewer "
     "false boundaries."),
    ("seismic", "seismic (blue - white - red)",
     "Diverging map: white in the middle of the scale."),
    ("jet", "jet (rainbow: misleading)",
     "Classic rainbow. Its bright cyan and yellow bands create boundaries "
     "that are NOT in the data: avoid it for interpretation."),
]
CURATED_NAMES = [n for n, _, _ in CURATED]


def all_cmap_names():
    """Every matplotlib colour map (without the reversed '_r' copies)."""
    return sorted(n for n in matplotlib.colormaps if not n.endswith("_r"))


def known_cmap(name):
    return name in SPECIAL_CYAN or name == "rainbow" or \
        name in matplotlib.colormaps


def _base_cmap(name):
    if name in SPECIAL_CYAN:
        return LinearSegmentedColormap.from_list("velocities", SPECIAL_COLORS,
                                                 N=N_COLORS)
    if name == "rainbow":
        try:
            import colorcet as cc
            return cc.cm.rainbow4
        except ImportError:
            return matplotlib.colormaps["rainbow"]
    return matplotlib.colormaps[name]


@dataclass
class ColourScale:
    fixed: bool = False                  # False: automatic, from the models
    vmin: float = 300.0                  # m/s (fixed scale)
    vmax: float = 4000.0
    cmap: str = DEFAULT_CMAP             # name, or a label (custom colours)
    reverse: bool = False
    colors: list = field(default_factory=list)  # [[pos 0-1, r, g, b]] or []

# ---------------------------------------------------------------- colours
    def colormap(self):
        """The matplotlib colour map (reversed if asked), with the colours
        of the velocities below and above the scale."""
        if self.colors:
            cm = LinearSegmentedColormap.from_list(
                self.cmap, [(p, (r, g, b)) for p, r, g, b in self.colors])
        else:
            cm = _base_cmap(self.cmap)
        cm = cm.reversed() if self.reverse else cm
        return cm.with_extremes(under=UNDER, over=OVER)

    def special_ok(self, lim):
        """False if a Special map cannot be used with the limits `lim`
        (its cyan velocity is not inside the scale)."""
        cyan = SPECIAL_CYAN.get(self.cmap)
        return self.colors or cyan is None or lim[0] < cyan < lim[1]

    def levels(self, lim):
        """Colour levels from lim[0] to lim[1] (BoundaryNorm). Special maps:
        cyan (a quarter of the colours) at 1500 or 500 m/s."""
        lo, hi = lim
        cyan = SPECIAL_CYAN.get(self.cmap)
        if self.colors or cyan is None or not lo < cyan < hi:
            return np.linspace(lo, hi, N_COLORS)
        ncyan = N_COLORS//4
        return np.concatenate([np.linspace(lo, cyan, ncyan),
                               np.linspace(cyan+1., hi, N_COLORS-ncyan)])

    def describe(self):
        cm = self.cmap + (" (reversed)" if self.reverse else "")
        lim = (f"fixed {self.vmin:g} - {self.vmax:g} m/s" if self.fixed
               else "automatic")
        return f"{lim}, {cm}"

# ---------------------------------------------------------------- limits
    def limits(self, auto):
        """(min, max) in m/s: fixed, or the automatic limits `auto`."""
        return (self.vmin, self.vmax) if self.fixed else auto

# ---------------------------------------------------------------- files
    def to_dict(self):
        d = {"seismanta_colour_scale": 1, "scale": "linear",
             "min_m_s": self.vmin, "max_m_s": self.vmax,
             "colormap": self.cmap, "reverse": self.reverse}
        if self.colors:
            d["colors"] = self.colors
        return d

    def save(self, path):
        """Write the scale; the format follows the extension (.json, .clr,
        else contour values)."""
        path = Path(path)
        ext = path.suffix.lower()
        if ext == ".json":
            path.write_text(json.dumps(self.to_dict(), indent=1) + "\n",
                            encoding="utf-8")
        elif ext == ".clr":
            path.write_text(surfer_clr(self.colormap()), encoding="ascii")
        else:
            path.write_text(contour_values(self.vmin, self.vmax),
                            encoding="ascii")

    @classmethod
    def load(cls, path, current=None):
        """
        Read a scale file. A Surfer .clr has colours only (the limits of
        `current` are kept); a contour file has limits only (the colours of
        `current` are kept). The returned scale is always FIXED (a file is
        read to compare profiles).
        """
        path = Path(path)
        cur = current or cls()
        text = path.read_text(encoding="utf-8", errors="replace")
        ext = path.suffix.lower()
        if ext == ".json":
            d = json.loads(text)
            if "min_m_s" not in d or "max_m_s" not in d:
                raise ValueError("Not a SeisManta colour scale (no min_m_s / "
                                 "max_m_s).")
            s = cls(True, float(d["min_m_s"]), float(d["max_m_s"]),
                    str(d.get("colormap", DEFAULT_CMAP)),
                    bool(d.get("reverse", False)),
                    [list(map(float, c)) for c in d.get("colors", [])])
            if not s.colors and not known_cmap(s.cmap):
                raise ValueError(f"Unknown colour map '{s.cmap}'.")
        elif ext == ".clr":
            s = cls(True, cur.vmin, cur.vmax, f"Surfer {path.stem}", False,
                    read_surfer_clr(text))
        else:
            lo, hi = read_contour_values(text)
            s = cls(True, lo, hi, cur.cmap, cur.reverse, list(cur.colors))
        s.check()
        return s

    def check(self):
        if not (np.isfinite(self.vmin) and np.isfinite(self.vmax)
                and 0 <= self.vmin < self.vmax):
            raise ValueError(f"Invalid limits: min = {self.vmin:g}, max = "
                             f"{self.vmax:g} m/s (need 0 <= min < max).")


def auto_limits(*models):
    """
    Automatic limits: largest 1 % and 99 % quantiles of the models, rounded
    to 100 m/s (as the tomography always did).
    """
    q1, q2 = [], []
    for m in models:
        v = np.asarray(m, float)
        v = v[np.isfinite(v)]
        if len(v):
            q1.append(np.quantile(v, 0.01))
            q2.append(np.quantile(v, 0.99))
    if not q1:
        return 300., 4000.
    lo = float(np.round(max(q1)/100.)*100.)
    hi = float(np.round(max(q2)/100.)*100.)
    return lo, max(hi, lo+100.)


def outside(values, lim):
    """(number below, number above) the limits."""
    v = np.asarray(values, float)
    return int(np.sum(v < lim[0])), int(np.sum(v > lim[1]))


# ---------------------------------------------------------------- Surfer
def surfer_clr(cmap, n=N_SURFER):
    """Surfer colour map (.clr, version 2): 'position(0-100) R G B A' nodes,
    equally spaced in the colour scale."""
    lines = ["ColorMap 2 1"]
    for p in np.linspace(0.0, 1.0, n):
        r, g, b, _ = (int(round(255*c)) for c in cmap(p))
        lines.append(f"{100*p:10.6f} {r:4d} {g:4d} {b:4d} {255:4d}")
    return "\n".join(lines) + "\n"


def read_surfer_clr(text):
    """Nodes [[pos 0-1, r, g, b] 0-1] of a Surfer .clr ('ColorMap' header,
    then 'position R G B [A]' lines, position 0-100)."""
    rows = []
    for line in text.splitlines():
        f = line.replace(",", " ").split()
        if len(f) in (4, 5):
            try:
                p, r, g, b = (float(x) for x in f[:4])
            except ValueError:
                continue
            rows.append([p/100.0, r/255.0, g/255.0, b/255.0])
    if len(rows) < 2:
        raise ValueError("No colour nodes found: not a Surfer .clr file?")
    rows.sort(key=lambda c: c[0])
    p0, p1 = rows[0][0], rows[-1][0]
    if p1 <= p0:
        raise ValueError("Surfer .clr: the colour positions do not increase.")
    return [[(c[0]-p0)/(p1-p0)] + c[1:] for c in rows]   # rescaled to 0-1


# ---------------------------------------------------------------- contours
def contour_values(vmin, vmax, n=N_CONTOURS):
    """Contour values: their number, then one velocity per line, equally
    spaced from vmin to vmax."""
    vals = np.linspace(vmin, vmax, n)
    return f"{n}\n" + "\n".join(f"{v:.4g}" for v in vals) + "\n"


def read_contour_values(text):
    """(min, max) of a contour-values file (first number = count, if
    present)."""
    nums = []
    for line in text.splitlines():
        for tok in line.replace(",", " ").split():
            try:
                nums.append(float(tok))
            except ValueError:
                pass
    if len(nums) >= 3 and float(nums[0]).is_integer() and \
            int(nums[0]) == len(nums)-1:
        nums = nums[1:]                                   # leading count
    vals = [v for v in nums if v >= 0]
    if len(vals) < 2:
        raise ValueError("No contour values found: not a contour file?")
    return min(vals), max(vals)
