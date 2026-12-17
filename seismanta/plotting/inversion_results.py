# -*- coding: utf-8 -*-
"""
Tomography window, opened when the inversion starts. Left column (as in
geoelec-ert), each step greyed until it is available:

    Data      observed travel times per shot; after the inversion also the
              calculated times, misfit matrix (shot position vs receiver
              position) and mean misfit per shot and per receiver.
    Inversion settings of the inversion in boxes (no dialog), button "Run
              the inversion", progress and what pyGIMLi prints (mini-
              terminal, as in geoelec-ert); data misfit chi2 after every
              iteration, drawn live while the inversion runs, on coloured
              zones (good fit, under-fitting, over-fitting, data not
              explained).
    Model     three tabs at the same scale: final model (rays, mesh cells,
              faded where the coverage is below a cut-off chosen with a
              slider, misfit statistics as a legend), ray coverage, starting
              model. Available at the end of the inversion. Velocity colour
              scale (automatic / fixed limits, colour map, import / export)
              as in geoelec-ert, see colour_scale.py.

Menu File: save the figures (into the folder of the results), save the model
for full-waveform inversion (SOFI2D, ShaVi).

The window does not do any calculation on the inversion itself: everything
is passed in an InversionData (picks, at the start) and an InversionResult
object (at the end) built by Utilities.inversion.

Contains the following Classes:
    InversionResult
    InversionData
    InversionResultsWindow
Contains the following functions:
    misfit_statistics
    coverage_alpha
    add_crosses
    chi2_bands
"""

import os
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from matplotlib.backends.backend_qt5agg import (
    FigureCanvasQTAgg as FigureCanvas,
    NavigationToolbar2QT as NavigationToolbar)
from matplotlib.cm import ScalarMappable
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.colors import BoundaryNorm, Normalize
from matplotlib.figure import Figure
from matplotlib.offsetbox import AnchoredText
from matplotlib.ticker import MaxNLocator
from PyQt5 import QtCore, QtGui, QtWidgets

from ..colour_scale import (DEFAULT_CMAP, ColourScale, auto_limits,
                            known_cmap, outside)
from .colour_scale_box import ColourScaleBox

SCALE_FILTERS = ("SeisManta colour scale (*.json);;Surfer colour map (*.clr);;"
                 "Contour values (*.txt)")

# Width (in decades of coverage) over which the shading fades below cut-off
FADE_DECADES = 0.5
# Positions of the cut-off slider: 0 = cut-off 0 (no shading), 1 to
# SLIDER_STEPS = smallest to largest coverage of the cells (log10)
SLIDER_STEPS = 200
# Space around the model panels, in points: axis labels on the left and the
# bottom, colour bars with their labels on the right, titles above
MODEL_MARGINS = {"left": 62., "right": 92., "top": 52., "bottom": 46.,
                 "gap": 32., "cbar_pad": 8., "cbar_width": 14.}
# Same for the data page; the right margin holds the legend and colour bar
DATA_MARGINS = {"left": 70., "right": 175., "top": 50., "bottom": 46.,
                "gap": 46., "cbar_pad": 8., "cbar_width": 14.}
# Relative heights of the three panels of the data page
DATA_HEIGHTS = (1.7, 1.2, 1.)
# Colours of the curves (blue of the start screen, orange): sober and
# distinguishable for colour-blind readers
SERIES_COLORS = ("#2b5c8a", "#d9822b")


@dataclass
class InversionResult:
    """Everything the results window needs (velocities in m/s, times in ms)."""
    cells: list                 # list of (n, 2) arrays: cell polygons (x, z)
    start_model: Any            # velocity of every cell, starting model
    final_model: Any            # velocity of every cell, final model
    coverage: Any               # summed ray length in every cell [m]
    rays: list                  # list of (n, 2) arrays: ray paths
    cmap: Any                   # velocity colormap
    levels: Any                 # velocity color levels
    xlim: tuple                 # horizontal extent [m]
    zmax: float                 # maximum plotted depth [m]
    shot_x: Any                 # shot position of every pick [m]
    rec_x: Any                  # receiver position of every pick [m]
    t_obs: Any                  # measured travel times [ms]
    t_calc: Any                 # calculated travel times [ms]
    chi2: float = np.nan
    chi2_history: Any = field(default_factory=list)
    iterations: int = 0
    smoothing: str = ""
    sensors: Any = None         # (n, 2) array of shot/receiver positions
    title: str = ""
    dir_start: str = ""
    dir_end: str = ""
    show_rays: bool = False
    show_mesh: bool = False
    constraint_lines: list = field(default_factory=list)  # a priori lines
# Function without argument returning ray paths traced in the smoothed final
# model (display only, see utilities/smooth_rays.py), or None
    smooth_rays_fn: Any = None
# Shot and receiver point numbers (as in PyRefra, counting from 1) of every
# pick, shown when hovering the data page; None: not known
    shot_nr: Any = None
    rec_nr: Any = None
# Misfit after each iteration (0 = starting model): list of dicts of
# misfit_statistics (rms and l1 in ms, rrms in %)
    misfit_history: list = field(default_factory=list)
# Name of the velocity colour map (see colour_scale.py) and whether the
# limits of the colour scale were given by the user (else automatic)
    cmap_name: str = ""
    scale_fixed: bool = False


def misfit_statistics(t_obs, t_calc):
    """
    Misfit of calculated vs observed times.

    Returns
    -------
    dict with n, rms (L2 norm: sqrt(mean(dt**2))), l1 (mean |dt|) and
    mean (mean dt), dt = t_calc - t_obs, same unit as the input, and
    rrms, relative RMS in %: sqrt(mean((dt/t_obs)**2))*100, over the picks
    with t_obs > 0 (as pyGIMLi's rrms): short travel times weigh most.
    """
    t_obs = np.asarray(t_obs, dtype=float)
    dt = np.asarray(t_calc, dtype=float)-t_obs
    if len(dt) == 0:
        return {"n": 0, "rms": np.nan, "l1": np.nan, "mean": np.nan,
                "rrms": np.nan}
    pos = t_obs > 0
    rrms = float(np.sqrt(np.mean((dt[pos]/t_obs[pos])**2))*100.) \
        if pos.any() else np.nan
    return {"n": len(dt), "rms": float(np.sqrt(np.mean(dt**2))),
            "l1": float(np.mean(np.abs(dt))), "mean": float(np.mean(dt)),
            "rrms": rrms}


def coverage_alpha(log_cov, cutoff, fade=FADE_DECADES):
    """
    Opacity of every cell for shading by coverage: 1 at and above the cut-off
    (log10 of coverage), decreasing linearly to 0 at cutoff-fade. Cells
    without coverage (nan) get 0.
    """
    log_cov = np.asarray(log_cov, dtype=float)
    alpha = np.clip(1.-(cutoff-log_cov)/fade, 0., 1.)
    alpha[~np.isfinite(log_cov)] = 0.
    return alpha


def polygon_area(xy):
    """Area of a polygon given by its (n, 2) corner coordinates."""
    xy = np.asarray(xy, dtype=float)
    if len(xy) < 3:
        return 0.
    x, y = xy[:, 0], xy[:, 1]
    return 0.5*abs(np.dot(x, np.roll(y, -1))-np.dot(y, np.roll(x, -1)))


def add_crosses(ax):
    """
    Replace the grid of ax by small crosses at the intersections of the major
    ticks (as on maps).
    """
    ax.grid(False)
    x0, x1 = sorted(ax.get_xlim())
    z0, z1 = sorted(ax.get_ylim())
    xt = [x for x in ax.get_xticks() if x0 < x < x1]
    zt = [z for z in ax.get_yticks() if z0 < z < z1]
    if not xt or not zt:
        return None
    xx, zz = np.meshgrid(xt, zt)
    line, = ax.plot(xx.ravel(), zz.ravel(), "+", color="k", ms=8, mew=0.7,
                    zorder=6)
    return line


def draw_constraint_lines(ax, lines):
    """
    Draw the a priori lines (see utilities/constraints.py): interfaces as
    dashed black lines with a white halo, borehole layer boundaries as short
    thick lines on a thin vertical line showing the hole, with its name.
    """
    if not lines:
        return
    halo = dict(color="white", lw=3.2, zorder=8, solid_capstyle="butt")
    holes = {}
    for line in lines:
        xz = np.asarray(line["xz"])
        if line["kind"] == "interface":
            ax.plot(xz[:, 0], xz[:, 1], **halo)
            ax.plot(xz[:, 0], xz[:, 1], color="black", lw=1.6, ls="--",
                    zorder=9)
        else:
            ax.plot(xz[:, 0], xz[:, 1], **halo)
            ax.plot(xz[:, 0], xz[:, 1], color="black", lw=2.2, zorder=9,
                    solid_capstyle="butt")
            h = holes.setdefault(line["name"], [line["x"], line["surface"],
                                                line["depth"]])
            h[2] = max(h[2], line["depth"])
    for name, (x, z0, dmax) in holes.items():
        ax.plot([x, x], [z0, z0-dmax], color="black", lw=0.8, ls=":",
                zorder=9)
        ax.text(x, z0-dmax, f" {name}", ha="left", va="top", fontsize=8,
                zorder=9, bbox=dict(facecolor="white", alpha=0.7, lw=0,
                                    pad=0.5))


# chi2 quality (as in geoelec-ert): < 0.8 over-fitting (the noise is fitted),
# 0.8 - 1.5 good, 1.5 - 10 under-fitting, > 10 the model does not explain the
# data
CHI2_GOOD = (0.8, 1.5)
CHI2_BAD = 10.
CHI2_GREEN, CHI2_ORANGE, CHI2_RED = "#2e8b3d", "#d9822b", "#c0392b"
ACCENT = SERIES_COLORS[0]
TODO, DONE, RUN = "○", "✔", "⧗"
# Steps of the left column: (name, help text)
STEPS = [
    ("Data", "Measured travel times (picks) of every shot. After the "
     "inversion: calculated times, misfit of every pick and mean misfit per "
     "shot and receiver. Click a curve to highlight its shot."),
    ("Inversion", "Settings of the inversion, then Run. On the right, the "
     "data misfit chi² after each iteration: the coloured zones tell whether "
     "the fit is reasonable (green), too poor (orange, red) or too good "
     "(orange, below 0.8: the noise is fitted)."),
    ("Model", "Final velocity model, ray coverage and starting model, in "
     "tabs at the same scale (zoom in one tab, the others follow). The "
     "final model is faded where the rays hardly pass."),
]
# Left column as in geoelec-ert: boxes with a blue title, main button green
# (as its "Invert" button)
LINE = "#c3ccd5"
RUN_GREEN = "#2e8b3d"
SIDE_STYLE = (
    f"QGroupBox {{ border: 1px solid {LINE}; border-radius: 4px; "
    "margin-top: 1.4em; padding-top: 4px; }"
    "QGroupBox::title { subcontrol-origin: margin; left: 8px; "
    f"padding: 0 4px; color: {ACCENT}; font-weight: bold; }}"
    f"QPushButton#primary {{ background: {RUN_GREEN}; color: white; "
    "font-weight: bold; border: 1px solid #256f32; border-radius: 3px; "
    "padding: 5px 12px; }"
    "QPushButton#primary:hover { background: #256f32; }"
    "QPushButton#primary:disabled { background: #9fb3c6; "
    "border-color: #9fb3c6; }")
# Mini-terminal with what pyGIMLi prints (as in geoelec-ert)
TERM_STYLE = ("QPlainTextEdit {{ background: #1e2329; color: #d8dee9; "
              "border: 1px solid #3b4252; font-family: '{mono}', Consolas, "
              "monospace; font-size: 7.5pt; }}")
# Default settings of the inversion (see utilities.Utilities._tomo_settings)
DEFAULT_SETTINGS = {"zmax": 20., "max_cell": 0., "lam": 200.,
                    "optimize_lam": False, "lam_factor": 0.8, "zweight": 0.2,
                    "max_iter": 10, "v_top": 200., "v_bottom": 4000.,
                    "v_min": 150., "v_max": 6000., "constraints_file": "",
                    "interface_weight": 0.05}
MODEL_TABS = ["Model", "Ray coverage", "Starting model"]
MODEL_FILES = ["model", "coverage", "start_model"]


@dataclass
class InversionData:
    """Picks shown in the Data step, before the inversion result exists."""
    shot_x: Any                 # shot position of every pick [m]
    rec_x: Any                  # receiver position of every pick [m]
    t_obs: Any                  # measured travel times [ms]
    title: str = ""
    shot_nr: Any = None
    rec_nr: Any = None


def data_of(result):
    """InversionData of an InversionResult."""
    return InversionData(shot_x=result.shot_x, rec_x=result.rec_x,
                         t_obs=result.t_obs, title=result.title,
                         shot_nr=result.shot_nr, rec_nr=result.rec_nr)


def chi2_style(chi2):
    """
    Text properties for a chi2 value: plain black when 0.8 - 1.5, bold
    orange below 0.8 or 1.5 - 10, bold red above 10.
    """
    if not np.isfinite(chi2) or CHI2_GOOD[0] <= chi2 <= CHI2_GOOD[1]:
        return {"color": "black", "fontweight": "normal"}
    if chi2 > CHI2_BAD:
        return {"color": CHI2_RED, "fontweight": "bold"}
    return {"color": CHI2_ORANGE, "fontweight": "bold"}


def chi2_html(chi2):
    """chi² = value, as Qt rich text in the colours of chi2_style()."""
    st = chi2_style(chi2)
    txt = f"chi² = {chi2:.2f}"
    if st["fontweight"] != "bold":
        return txt
    return f"<b><span style='color:{st['color']}'>{txt}</span></b>"


def styled_title(ax, lines, fontsize=10):
    """
    Axes title of several lines, each a str or a list of (text, textprops)
    segments (so that one word can be bold / coloured).
    """
    from matplotlib.offsetbox import (AnchoredOffsetbox, HPacker, TextArea,
                                      VPacker)
    rows = []
    for line in lines:
        segs = [(line, {})] if isinstance(line, str) else line
        rows.append(HPacker(children=[
            TextArea(t, textprops={"fontsize": fontsize, **p})
            for t, p in segs if t], align="baseline", pad=0, sep=0))
    box = AnchoredOffsetbox(loc="lower center",
                            child=VPacker(children=rows, align="center",
                                          pad=0, sep=3),
                            pad=0., frameon=False,
                            bbox_to_anchor=(0.5, 1.02),
                            bbox_transform=ax.transAxes, borderpad=0.)
    ax.add_artist(box)


def chi2_bands(ax):
    """
    Coloured chi2 zones (log axis): orange < 0.8 over-fitting, green 0.8 -
    1.5, orange 1.5 - 10 under-fitting, red > 10. Call after plotting (uses
    the limits).
    """
    lo, hi = ax.get_ylim()
    lo, hi = min(lo, 0.5), max(hi, 20.)
    zones = [(lo, CHI2_GOOD[0], CHI2_ORANGE, 0.16, "over-fitting"),
             (CHI2_GOOD[0], CHI2_GOOD[1], CHI2_GREEN, 0.22, None),
             (CHI2_GOOD[1], CHI2_BAD, CHI2_ORANGE, 0.16, "under-fitting"),
             (CHI2_BAD, hi, CHI2_RED, 0.22, None)]
    for a, b, c, alpha, name in zones:
        ax.axhspan(a, b, color=c, alpha=alpha, lw=0, zorder=0)
        if name:
            y = np.sqrt(a*b) if name == "under-fitting" else \
                np.sqrt(CHI2_GOOD[0]*max(lo, 0.3))
            ax.text(0.99, y, name, transform=ax.get_yaxis_transform(),
                    ha="right", va="center", color=CHI2_ORANGE,
                    fontweight="bold", fontsize=9, zorder=1)
    ax.text(0.01, np.sqrt(CHI2_GOOD[0]*CHI2_GOOD[1]),
            "reasonable fit of the picks, within their uncertainties",
            transform=ax.get_yaxis_transform(), ha="left", va="center",
            color=CHI2_GREEN, fontweight="bold", fontsize=9, zorder=1,
            bbox=dict(boxstyle="square,pad=0.15", fc="#d4e9d6", ec="none",
                      alpha=0.85))
    ax.text(0.99, np.sqrt(CHI2_BAD*min(hi, 100.)), "data not explained",
            transform=ax.get_yaxis_transform(), ha="right", va="center",
            color=CHI2_RED, fontweight="bold", fontsize=9, zorder=1)
    ax.set_ylim(lo, hi)


class _Page(QtWidgets.QWidget):
    """Page with a matplotlib figure, its toolbar and an optional top bar."""

    def __init__(self, top=None):
        super().__init__()
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        if top is not None:
            layout.addWidget(top)
        self.fig = Figure()
        self.canvas = FigureCanvas(self.fig)
        layout.addWidget(self.canvas, stretch=1)
        layout.addWidget(NavigationToolbar(self.canvas, self))


class _RunGuard(QtCore.QObject):
    """
    Event filter of the application while the inversion runs.

    The inversion runs in the main thread and processEvents() is called after
    every iteration: without the guard, a click (open the tomography again,
    other menu of SeisManta, quit) or a window close could delete or rebuild
    widgets used by the running inversion, and Qt crashes (access violation).
    Blocked: closing any window, clicks and keys outside the tomography
    window and outside dialogs (message boxes stay usable). The tomography
    window itself stays usable (steps, mini-terminal): its run buttons and
    settings are disabled and its own close is refused (closeEvent).
    """
    INPUT = {QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease,
             QtCore.QEvent.MouseButtonDblClick, QtCore.QEvent.KeyPress,
             QtCore.QEvent.KeyRelease, QtCore.QEvent.Wheel,
             QtCore.QEvent.Shortcut, QtCore.QEvent.ShortcutOverride}

    def __init__(self, window):
        super().__init__()
        self.window = window

    def _allowed(self, obj):
        w = obj if isinstance(obj, QtWidgets.QWidget) else None
        while w is not None:
            if w is self.window or isinstance(w, QtWidgets.QDialog):
                return True
            w = w.parentWidget()
        return False

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QtCore.QEvent.Close and event.spontaneous() and \
                isinstance(obj, QtWidgets.QWidget) and obj.isWindow() and \
                not isinstance(obj, QtWidgets.QDialog):
            event.ignore()
            self.window.busy_message()
            return True
        if kind in self.INPUT and isinstance(obj, QtWidgets.QWidget) and \
                not self._allowed(obj):
            if kind == QtCore.QEvent.MouseButtonPress:
                self.window.busy_message()
            return True
        return False


class InversionResultsWindow(QtWidgets.QMainWindow):
    """
    Tomography window, opened when the inversion starts.

    Left column (as in geoelec-ert): the steps Data, Inversion progress and
    Model, with their status; Model is greyed until the inversion has
    finished. Below them the help and the controls of the current step.
    Right: the figure of the step. Menu File: save the figures, save the
    model for full-waveform inversion.

    While the inversion runs, step() is the post-step function of pyGIMLi
    and message() shows the other phases. set_result() gives the result.
    """
    continue_requested = QtCore.pyqtSignal(int)  # signal: number of additional iterations

    def __init__(self, data=None, result=None, max_iter=0, fwi=None,
                 save_dir="", settings=None, run=None):
        """
        data: InversionData (picks); taken from result if None
        result: InversionResult, if the inversion is already done
        max_iter: maximum number of iterations (0: automatic stop)
        fwi: dict format name -> function writing the model for a full-
             waveform inversion program (menu File)
        save_dir: folder of the results (figures)
        settings: dict of the inversion settings shown in the left column
             (keys of DEFAULT_SETTINGS)
        run: function(settings) running the inversion (button "Run the
             inversion"); None: no settings, no button (results only)
        """
        super().__init__()
        self.data = data if data is not None else data_of(result)
        self.run_fn = run
        self.settings0 = {**DEFAULT_SETTINGS, **(settings or {})}
        self.poll_output = None     # reads pyGIMLi's output (OutputCapture)
        self.res = None
        self.max_iter = int(max_iter) if max_iter and max_iter < 1000 else 0
        self.fwi = fwi or {}
        self.save_dir = save_dir
        self.chi2_0 = None
        self.history = []
        self.misfits = []           # misfit_statistics of every iteration
        self.running = False
        self.guard = None           # _RunGuard while the inversion runs
        self.diff = None
        self.density = True
        self.scale = ColourScale()  # velocity colour scale (models)
        self.auto_lim = (self.scale.vmin, self.scale.vmax)
        self.scale_edited = False   # True once changed in the colour box
        self._more_ok = False       # True: can run additional iterations
        self.setWindowTitle("Tomography")
        self.resize(1600, 1000)
        self._build_menu()
        self._build_central()
        self.draw_data_page()
        self.draw_progress_page()
        self._set_step_status()
        self.show_step(0)
        if result is not None:
            self.set_result(result)

# ----------------------------------------------------------------- layout
    def _build_menu(self):
        menu = self.menuBar().addMenu("&File")
        self.act_save = menu.addAction("&Save figures (PNG)",
                                       self.save_figures_here)
        self.act_save.setShortcut("Ctrl+S")
        self.act_save.setToolTip("Figures of the three steps into the "
                                 "folder of the results")
        sub = menu.addMenu("Save model for full-waveform inversion")
        self.fwi_actions = []
        for name, fun in self.fwi.items():
            act = sub.addAction(f"{name}...", fun)
            self.fwi_actions.append(act)
        sub.setEnabled(bool(self.fwi))
        self.fwi_menu = sub
        menu.addSeparator()
        menu.addAction("&Close", self.close).setShortcut("Ctrl+W")
        for act in [self.act_save] + self.fwi_actions:
            act.setEnabled(False)

    def _build_central(self):
        split = QtWidgets.QSplitter()
        left = QtWidgets.QWidget()
        left.setStyleSheet(SIDE_STYLE)
        ll = QtWidgets.QVBoxLayout(left)
        ll.addWidget(QtWidgets.QLabel("<b>Tomography</b>"))
        self.steps = QtWidgets.QListWidget()
        for name, _ in STEPS:
            self.steps.addItem(name)
        font = self.steps.font()
        font.setPointSizeF(font.pointSizeF()*1.15)
        self.steps.setFont(font)
# Row height: font + the padding of the style sheet (not yet applied when
# sizeHintForRow is asked)
        row = max(self.steps.sizeHintForRow(0),
                  QtGui.QFontMetrics(font).height()+14)
        self.steps.setFixedHeight(row*len(STEPS)
                                  + 2*self.steps.frameWidth()+6)
        self.steps.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.steps.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.steps.setStyleSheet(
            f"QListWidget::item {{ padding: 4px; }}"
            f"QListWidget::item:selected {{ background: {ACCENT}; "
            "color: white; }")
        self.steps.currentRowChanged.connect(self.show_step)
        ll.addWidget(self.steps)
        self.side = QtWidgets.QStackedWidget()
        self.side.addWidget(self._side_page(STEPS[0][1]))
        self.side.addWidget(self._progress_side())
        self.side.addWidget(self._model_side())
        ll.addWidget(self.side, stretch=1)
        left.setMinimumWidth(300)
        left.setMaximumWidth(380)
        split.addWidget(left)

        self.pages = QtWidgets.QStackedWidget()
        self.data_page = _Page()
        self.progress_page = _Page()
        self.model_tabs = QtWidgets.QTabBar()
        for name in MODEL_TABS:
            self.model_tabs.addTab(name)
        self.model_tabs.setExpanding(False)
        self.model_tabs.setDrawBase(False)
        self.model_tabs.currentChanged.connect(self.show_model_tab)
        self.model_page = _Page(self.model_tabs)
        for page in (self.data_page, self.progress_page, self.model_page):
            self.pages.addWidget(page)
        split.addWidget(self.pages)
        split.setStretchFactor(1, 4)
        self.setCentralWidget(split)
        self.statusBar()

    @staticmethod
    def _hint(text):
        label = QtWidgets.QLabel(text)
        label.setWordWrap(True)
        label.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
        label.setStyleSheet("color: #333333;")
        return label

    def _side_page(self, text):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.addWidget(self._hint(text))
        lay.addStretch(1)
        return w

    @staticmethod
    def _dspin(lo, hi, value, decimals=0, step=1., suffix="", tip=""):
        s = QtWidgets.QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(decimals)
        s.setSingleStep(step)
        s.setSuffix(suffix)
        s.setValue(float(value))
        s.setToolTip(tip)
        return s

    def _settings_boxes(self, lay):
        """Boxes of the settings of the inversion (left column)."""
        s = self.settings0
        self.settings_boxes = []

        box = QtWidgets.QGroupBox("Mesh")
        form = QtWidgets.QFormLayout(box)
        self.s_zmax = self._dspin(1., 1e4, s["zmax"], 1, 1., " m",
                                  "Depth of the model (positive down). "
                                  "Default: a third of the largest offset.")
        form.addRow("Maximum depth:", self.s_zmax)
        self.s_cell = self._dspin(0., 1e5, s["max_cell"], 1, 1., " m²",
                                  "Largest area of a mesh cell (triangle): "
                                  "smaller = finer model, much slower. "
                                  "No limit: pyGIMLi's mesh, finer near "
                                  "the geophones.")
        self.s_cell.setSpecialValueText("no limit")
        form.addRow("Max. cell size:", self.s_cell)
        self.settings_boxes.append(box)

        box = QtWidgets.QGroupBox("Starting model")
        form = QtWidgets.QFormLayout(box)
        tip = ("The starting model has a vertical velocity gradient, from "
               "the velocity at the surface to the velocity at the bottom.")
        self.s_vtop = self._dspin(1., 2e4, s["v_top"], 0, 50., " m/s", tip)
        self.s_vbot = self._dspin(1., 2e4, s["v_bottom"], 0, 100., " m/s",
                                  tip)
        form.addRow("Velocity at surface:", self.s_vtop)
        form.addRow("Velocity at bottom:", self.s_vbot)
        self.settings_boxes.append(box)

        box = QtWidgets.QGroupBox("Smoothing (regularisation)")
        form = QtWidgets.QFormLayout(box)
        self.s_lam = self._dspin(0.01, 1e6, s["lam"], 2, 10., "",
                                 "λ: weight of the smoothness of the model "
                                 "against the fit of the data. Large: smooth "
                                 "model, poorer fit.")
        form.addRow("Initial λ:", self.s_lam)
        self.cb_opt_lam = QtWidgets.QCheckBox("Optimize λ (L-curve)")
        self.cb_opt_lam.setChecked(bool(s["optimize_lam"]))
        self.cb_opt_lam.setToolTip("pyGIMLi chooses λ at each iteration.")
        form.addRow(self.cb_opt_lam)
        self.s_lamf = self._dspin(0.05, 1., s["lam_factor"], 2, 0.05, "",
                                  "λ is multiplied by this factor after each "
                                  "iteration (1: constant).")
        form.addRow("λ factor / iteration:", self.s_lamf)
        self.s_zw = self._dspin(0., 1., s["zweight"], 2, 0.05, "",
                                "Vertical / horizontal smoothness (0...1). "
                                "Small: horizontal layers favoured.")
        form.addRow("z weight:", self.s_zw)
        self.settings_boxes.append(box)

        box = QtWidgets.QGroupBox("Iterations and velocity limits")
        form = QtWidgets.QFormLayout(box)
        self.s_iter = QtWidgets.QSpinBox()
        self.s_iter.setRange(0, 200)
        self.s_iter.setValue(int(s["max_iter"]))
        self.s_iter.setSpecialValueText("automatic")
        self.s_iter.setToolTip("automatic: stop when chi² < 1 or when it "
                               "decreases by less than 1 %.")
        form.addRow("Max. iterations:", self.s_iter)
        tip = "Velocities the model may never go below / above."
        self.s_vmin = self._dspin(0., 2e4, s["v_min"], 0, 50., " m/s", tip)
        self.s_vmax = self._dspin(0., 5e4, s["v_max"], 0, 100., " m/s", tip)
        form.addRow("Minimum velocity:", self.s_vmin)
        form.addRow("Maximum velocity:", self.s_vmax)
        self.settings_boxes.append(box)

        box = QtWidgets.QGroupBox("A priori information (advanced)")
        box.setToolTip("Interfaces and borehole layer boundaries (CSV file, "
                       "see the PyRefra documentation): the mesh follows "
                       "them and the smoothing across them is reduced.")
        form = QtWidgets.QFormLayout(box)
        row = QtWidgets.QHBoxLayout()
        self.e_constraints = QtWidgets.QLineEdit(str(s["constraints_file"]
                                                     or ""))
        self.e_constraints.setPlaceholderText("none")
        b = QtWidgets.QPushButton("...")
        b.setFixedWidth(28)
        b.setToolTip("Choose the constraints file (CSV)")
        b.clicked.connect(self._browse_constraints)
        row.addWidget(self.e_constraints, 1)
        row.addWidget(b)
        form.addRow("File:", row)
        self.s_iw = self._dspin(0., 1., s["interface_weight"], 2, 0.05, "",
                                "Smoothing across these lines: 0 none, "
                                "1 normal.")
        form.addRow("Smoothing across:", self.s_iw)
        self.settings_boxes.append(box)
        for box in self.settings_boxes:
            lay.addWidget(box)

    def _browse_constraints(self):
        fn, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Constraints file", self.e_constraints.text(),
            "CSV files (*.csv);;All files (*)")
        if fn:
            self.e_constraints.setText(fn)

    def settings_values(self):
        """Settings chosen in the left column (dict, keys of
        DEFAULT_SETTINGS)."""
        return {"zmax": self.s_zmax.value(), "max_cell": self.s_cell.value(),
                "lam": self.s_lam.value(),
                "optimize_lam": self.cb_opt_lam.isChecked(),
                "lam_factor": self.s_lamf.value(), "zweight": self.s_zw.value(),
                "max_iter": self.s_iter.value(), "v_top": self.s_vtop.value(),
                "v_bottom": self.s_vbot.value(), "v_min": self.s_vmin.value(),
                "v_max": self.s_vmax.value(),
                "constraints_file": self.e_constraints.text().strip(),
                "interface_weight": self.s_iw.value()}

    def _progress_side(self):
        inner = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(inner)
        lay.setContentsMargins(0, 6, 0, 0)
        # Run button at the top
        if self.run_fn is not None:
            self.b_run = QtWidgets.QPushButton("▶  Run the inversion")
            self.b_run.setObjectName("primary")
            self.b_run.setToolTip("The picks are read again (changes made "
                                  "in the data window are taken into "
                                  "account), then the inversion runs.")
            self.b_run.clicked.connect(self._run_clicked)
            lay.addWidget(self.b_run)
        # Progress bar
        self.prog_bar = QtWidgets.QProgressBar()
        self.prog_bar.setRange(0, 1000)
        self.prog_bar.setTextVisible(False)
        lay.addWidget(self.prog_bar)
        # Add more iterations widget
        self.w_more = QtWidgets.QWidget()
        hl = QtWidgets.QHBoxLayout(self.w_more)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(QtWidgets.QLabel("Add:"))
        self.s_more = QtWidgets.QSpinBox()
        self.s_more.setRange(1, 20)
        self.s_more.setValue(5)
        self.s_more.setFixedWidth(52)
        self.s_more.setToolTip("Number of additional iterations. They start from "
                               "the final model of the last inversion (same data, "
                               "same λ and norms); the stop criteria apply.")
        hl.addWidget(self.s_more)
        self.b_more = QtWidgets.QPushButton("Run additional iterations")
        self.b_more.setObjectName("primary")
        self.b_more.setMinimumWidth(10)
        self.b_more.clicked.connect(self._more_clicked)
        hl.addWidget(self.b_more, 1)
        self.w_more.setVisible(False)
        lay.addWidget(self.w_more)
        # Progress label and settings
        self.prog_label = self._hint("")
        self.prog_label.setTextFormat(QtCore.Qt.RichText)
        lay.addWidget(self.prog_label)
        lay.addWidget(self._hint(STEPS[1][1]))
        if self.run_fn is not None:
            self._settings_boxes(lay)
# What pyGIMLi prints while it works (its terminal output), last run
        self.l_term = QtWidgets.QLabel("pyGIMLi output:")
        self.l_term.setStyleSheet("color: #52606d;")
        self.term = QtWidgets.QPlainTextEdit()
        self.term.setReadOnly(True)
        self.term.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.term.setMaximumBlockCount(5000)
        self.term.setMinimumHeight(170)
        mono = QtGui.QFontDatabase.systemFont(
            QtGui.QFontDatabase.FixedFont).family()
        self.term.setStyleSheet(TERM_STYLE.format(mono=mono))
        self.term.setToolTip(
            "pyGIMLi's own messages: mesh, forward calculations, chi² of "
            "each iteration, stop criterion.")
        for w in (self.l_term, self.term):
            w.setVisible(False)
            lay.addWidget(w)
        self.chi2_help = self._hint(
            "<b>chi²</b> (chi-square) is the mean of the squared misfits "
            "weighted by the pick uncertainties: "
            "chi² = 1/N Σ ((t<sub>calc</sub> − t<sub>obs</sub>)/σ)².<br>"
            "<b>chi² ≈ 1</b>: the model explains the picks within their "
            "uncertainties.<br><b>chi² ≫ 1</b>: data not fitted (more "
            "iterations, less smoothing, or picking errors).<br>"
            "<b>chi² ≪ 1</b>: over-fitting (uncertainties too large, the "
            "model may contain artefacts).<br><br>"
            "Below, misfits dt = t<sub>calc</sub> − t<sub>obs</sub> without "
            "the uncertainties (pyGIMLi minimises the L2 norm of dt "
            "divided by the uncertainties, i.e. chi², with smoothing):<br>"
            "<b>RMS</b> = √(mean dt²) in ms;<br>"
            "<b>mean |dt|</b> (L1) in ms: less sensitive to a few bad picks "
            "(RMS ≫ L1: some large misfits);<br>"
            "<b>RRMS</b> = √(mean (dt/t<sub>obs</sub>)²) in %: each misfit "
            "relative to its travel time. A misfit of 0.5 ms is 25 % of a "
            "2 ms travel time near the shot, but 1 % of a 50 ms one: the "
            "short times dominate the RRMS.")
        self.chi2_help.setTextFormat(QtCore.Qt.RichText)
        lay.addWidget(self.chi2_help)
        self.smooth_label = self._hint("")
        lay.addWidget(self.smooth_label)
        lay.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(inner)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        return scroll

# ------------------------------------------------------------------- run
    def term_clear(self):
        self.term.clear()
        for w in (self.l_term, self.term):
            w.setVisible(True)

    def term_append(self, text):
        """Add lines at the end; keep the end visible unless the user
        scrolled up."""
        bar = self.term.verticalScrollBar()
        at_end = bar.value() >= bar.maximum()-2
        self.term.appendPlainText(text)
        if at_end:
            bar.setValue(bar.maximum())

    def _poll(self):
        if self.poll_output is not None:
            try:
                self.poll_output()
            except Exception as error:                   # noqa: BLE001
                self.poll_output = None
                print(f"pyGIMLi output not shown: {error}")

    def _set_running(self, on):
        self.running = bool(on)
        self._set_guard(self.running)
        for w in getattr(self, "settings_boxes", []):
            w.setEnabled(not on)
        if hasattr(self, "b_run"):
            self.b_run.setEnabled(not on)
            self.b_run.setText("⧗  Inversion running..." if on else
                               "▶  Run the inversion")
        if hasattr(self, "b_more"):
            self.b_more.setEnabled(not on and self._more_ok)
        self._set_step_status()

    def _set_guard(self, on):
        """Install / remove the event filter blocking closes and clicks
        elsewhere while the inversion runs (see _RunGuard)."""
        app = QtWidgets.QApplication.instance()
        if on and self.guard is None and app is not None:
            self.guard = _RunGuard(self)
            app.installEventFilter(self.guard)
        elif not on and self.guard is not None:
            if app is not None:
                app.removeEventFilter(self.guard)
            self.guard = None

    def busy_message(self):
        self.statusBar().showMessage(
            "Inversion running: wait until it has finished", 4000)

    def closeEvent(self, event):
        if self.running:
            event.ignore()
            self.busy_message()
            return
        self._set_guard(False)
        super().closeEvent(event)

    def _run_clicked(self):
        if self.running or self.run_fn is None:
            return
        s = self.settings_values()
        if s["v_bottom"] < s["v_top"]:
            QtWidgets.QMessageBox.warning(
                self, "Tomography", "The velocity at the bottom of the "
                "starting model is smaller than at the surface.")
            return
        self._call_run(self.run_fn, s)

    def _more_clicked(self):
        if self.running:
            return
        self._call_run(self.continue_requested.emit, self.s_more.value())

    def _call_run(self, fun, arg):
        """Run the inversion; on error: message, window usable again."""
        try:
            fun(arg)
        except Exception as error:                       # noqa: BLE001
            import traceback
            traceback.print_exc()
            self._set_running(False)
            text = f"Inversion stopped: {error}"
            self.prog_label.setText(f"<b style='color:{CHI2_RED}'>{text}</b>")
            self.statusBar().showMessage(text)
            if self.term.isVisible():
                self.term_append(text)
# Ended without result (early return, or an error in a slot of
# continue_requested: PyQt does not pass it on to emit): unlock the window
        if self.running:
            self._set_running(False)

    def start_run(self, data, max_iter=0):
        """A new inversion starts: picks read again, no result any more."""
        self.data = data
        self.res = None
        self.max_iter = int(max_iter) if max_iter and max_iter < 1000 else 0
        self.chi2_0 = None
        self.history = []
        self.misfits = []
        self.diff = None
        for act in [self.act_save] + self.fwi_actions:
            act.setEnabled(False)
        self.prog_bar.setValue(0)
        self.smooth_label.setText("")
        self.term_clear()
        self._more_ok = False
        if hasattr(self, "w_more"):
            self.w_more.setVisible(False)
        self._set_running(True)
        self.draw_data_page()
        self.draw_progress_page()
        self.show_step(1)
        self._refresh()

    def _model_side(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.addWidget(self._hint(STEPS[2][1]))
        box = QtWidgets.QGroupBox("Display")
        bl = QtWidgets.QVBoxLayout(box)
        self.cb_rays = QtWidgets.QCheckBox("Rays")
        self.cb_smooth = QtWidgets.QCheckBox("smooth rays")
        self.cb_smooth.setToolTip(
            "Rays traced again in the final model interpolated linearly "
            "between cell centres (fine mesh): they bend continuously "
            "instead of at the cell edges.\nDisplay only: travel times, "
            "coverage and inversion are those of the pyGIMLi rays.")
        self.smooth_rays = None
        self.cb_mesh = QtWidgets.QCheckBox("Mesh cells")
        self.cb_true = QtWidgets.QCheckBox("True scale")
        self.cb_true.setToolTip("Same scale for distance and depth (no "
                                "vertical exaggeration)")
        self.cb_true.setChecked(True)
        rays = QtWidgets.QHBoxLayout()
        rays.addWidget(self.cb_rays)
        rays.addWidget(self.cb_smooth)
        rays.addStretch(1)
        bl.addLayout(rays)
        for cb in (self.cb_mesh, self.cb_true):
            bl.addWidget(cb)
        lay.addWidget(box)
        box = QtWidgets.QGroupBox("Coverage")
        bl = QtWidgets.QVBoxLayout(box)
        self.cb_shade = QtWidgets.QCheckBox("Fade the model by coverage")
        self.cb_shade.setToolTip("Final model faded where the coverage is "
                                 "below the cut-off")
        self.cb_shade.setChecked(True)
        bl.addWidget(self.cb_shade)
        self.cov_kind = QtWidgets.QComboBox()
        self.cov_kind.addItems(["per m² of cell", "per cell"])
        self.cov_kind.setToolTip(
            "Coverage of every cell:\n"
            "per m²: summed length of the rays in the cell divided by its "
            "area [m/m²]; small cells near the surface are not penalized.\n"
            "per cell: summed length of the rays in the cell [m].")
        bl.addWidget(self.cov_kind)
        bl.addWidget(QtWidgets.QLabel("Cut-off:"))
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, SLIDER_STEPS)
        self.slider.setToolTip("Left end: cut-off 0, no shading (even the "
                               "cells without rays are shown)")
        bl.addWidget(self.slider)
        self.cut_label = self._hint("")
        bl.addWidget(self.cut_label)
        lay.addWidget(box)
        self.scale_box = ColourScaleBox(self.scale)
        self.scale_box.changed.connect(self._scale_changed)
        self.scale_box.import_requested.connect(self.import_scale)
        self.scale_box.export_requested.connect(self.export_scale)
        lay.addWidget(self.scale_box)
        lay.addStretch(1)
        self.cb_rays.toggled.connect(self.update_model_page)
        self.cb_smooth.toggled.connect(self.update_model_page)
        self.cb_mesh.toggled.connect(self.update_model_page)
        self.cb_shade.toggled.connect(self.update_model_page)
        self.cb_true.toggled.connect(self._model_resize_draw)
        self.cov_kind.currentIndexChanged.connect(self._change_coverage)
        self.slider.valueChanged.connect(self.update_model_page)
# The controls may be higher than the window: scroll
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(w)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        return scroll

# ------------------------------------------------------------------ steps
    def step_open(self, i):
        """Model only when the inversion has finished."""
        return i < 2 or (self.res is not None and not self.running)

    def _set_step_status(self):
        done = self.res is not None and not self.running
        status = [DONE, RUN if self.running else (DONE if done else TODO),
                  DONE if done else TODO]
        for i, (name, _) in enumerate(STEPS):
            item = self.steps.item(i)
            item.setText(f"{status[i]}  {name}")
            flags = item.flags() | QtCore.Qt.ItemIsEnabled | \
                QtCore.Qt.ItemIsSelectable
            item.setFlags(flags if self.step_open(i) else
                          flags & ~(QtCore.Qt.ItemIsEnabled
                                    | QtCore.Qt.ItemIsSelectable))
            item.setToolTip("" if self.step_open(i) else
                            "Available at the end of the inversion")

    def show_step(self, i):
        """Show step i (0 Data, 1 Inversion progress, 2 Model)."""
        if i < 0:
            return
        if not self.step_open(i):
            self.steps.blockSignals(True)
            self.steps.setCurrentRow(self.pages.currentIndex())
            self.steps.blockSignals(False)
            self.statusBar().showMessage(
                "The model is available at the end of the inversion", 4000)
            return
        if self.steps.currentRow() != i:
            self.steps.setCurrentRow(i)
            return
        self.pages.setCurrentIndex(i)
        self.side.setCurrentIndex(i)

# --------------------------------------------------------------- progress
    @staticmethod
    def _refresh():
        QtWidgets.QApplication.processEvents()

    def message(self, text):
        """Phase of the inversion (status bar and left column)."""
        if not self.running:
            self._set_running(True)
        self._poll()
        self.prog_label.setText(text)
        self.statusBar().showMessage(text)
        self._refresh()

    def step(self, iteration, inv):
        """Post-step function of the pyGIMLi inversion."""
        if not self.running:
            self._set_running(True)
            self.show_step(1)
        try:
            chi2 = float(inv.chi2())
        except Exception:
            chi2 = np.nan
# RMS, RRMS, L1 of this iteration (pyGIMLi travel times in s)
        try:
            mis = misfit_statistics(np.asarray(inv.dataVals)*1000.,
                                    np.asarray(inv.response)*1000.)
        except Exception:
            mis = misfit_statistics([], [])
        if iteration == 0 or self.chi2_0 is None:
            self.chi2_0 = chi2
            self.history = [chi2]
            self.misfits = [mis]
            text = (f"Starting model: {chi2_html(chi2)}<br>"
                    "Iteration 1 running...")
        else:
            self.history.append(chi2)
            self.misfits.append(mis)
            of = f" of {self.max_iter}" if self.max_iter else ""
            if chi2 <= 1. or (self.max_iter and iteration >= self.max_iter):
                nxt = "Finished: calculating rays, preparing the plots..."
            else:
                nxt = (f"Iteration {iteration+1} running (unless the misfit "
                       "does not decrease any more)...")
            text = (f"Iteration {iteration}{of} done: {chi2_html(chi2)} "
                    f"(target: 1)<br>Starting model: chi² = "
                    f"{self.chi2_0:.2f}<br>{nxt}")
        text += (f"<br>RMS = {mis['rms']:.2f} ms, RRMS = {mis['rrms']:.1f} "
                 f"%, mean |calc − obs| = {mis['l1']:.2f} ms")
        self.prog_label.setText(text)
        self.statusBar().showMessage(
            f"Inversion: iteration {iteration}, chi² = {chi2:.2f}")
        self.prog_bar.setValue(int(round(1000*self._fraction(iteration,
                                                               chi2))))
        self.draw_progress_page()
        self._poll()
        self._refresh()

    def _fraction(self, iteration, chi2):
        frac = iteration/self.max_iter if self.max_iter else 0.
        c0 = self.chi2_0
        if c0 is not None and np.isfinite(chi2) and c0 > 1. and chi2 > 0:
            frac = max(frac, np.log(c0/chi2)/np.log(c0))
        return float(np.clip(frac, 0., 1.))

    def inversion_done(self):
        """End of the iterations (the result follows with set_result)."""
        self.prog_bar.setValue(1000)
        self.statusBar().showMessage("Inversion finished: rays and plots...")
        self._more_ok = True
        if hasattr(self, "w_more"):
            self.w_more.setVisible(True)
            self.b_more.setEnabled(True)
        self._refresh()

    def draw_progress_page(self):
        """
        chi2 after each iteration (0 = starting model) on coloured zones;
        below: RMS and mean |calc - obs| in ms, then RRMS in %.
        """
        fig = self.progress_page.fig
        fig.clear()
        gs = fig.add_gridspec(3, 1, height_ratios=[3., 1.3, 1.3],
                              hspace=0.12)
        ax = fig.add_subplot(gs[0])
        ax_ms = fig.add_subplot(gs[1], sharex=ax)
        ax_pc = fig.add_subplot(gs[2], sharex=ax)
        hist = np.asarray(self.res.chi2_history if self.res is not None
                          else self.history, dtype=float)
        if len(hist):
            it = np.arange(len(hist))
            ax.semilogy(it, hist, "o-", color=ACCENT, lw=1.6, ms=6, zorder=3)
        ax.axhline(1., color=CHI2_GREEN, ls="--", zorder=2,
                   label="chi² = 1 (fit within the pick uncertainties)")
        ax.set_yscale("log")
        n = len(hist)-1
        ax.set_xlim(-0.3, max(n+1, min(self.max_iter or 5, 5))+0.3)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        chi2_bands(ax)
        ax.set_ylabel("chi² (misfit / uncertainty)")
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8, loc="upper center")
        ax.tick_params(labelbottom=False)
# Misfits in ms and in % (no zones: they depend on the pick uncertainties)
        mis = self.misfits
        it = np.arange(len(mis))
        if len(mis):
            ax_ms.plot(it, [m["rms"] for m in mis], "o-", color=ACCENT,
                       lw=1.6, ms=5, label="RMS (L2)")
            ax_ms.plot(it, [m["l1"] for m in mis], "s--",
                       color=SERIES_COLORS[1], lw=1.2, ms=4,
                       label="mean |calc − obs| (L1)")
            ax_pc.plot(it, [m["rrms"] for m in mis], "o-", color="#7b3294",
                       lw=1.6, ms=5, label="RRMS: RMS of (calc − obs)/obs")
            ax_ms.legend(fontsize=8, loc="upper right")
            ax_pc.legend(fontsize=8, loc="upper right")
        ax_pc.text(0.01, 0.04, "relative to each travel time: the short "
                   "times (near the shots) weigh most",
                   transform=ax_pc.transAxes, ha="left", va="bottom",
                   fontsize=8, color="0.35")
        ax_ms.set_ylabel("Misfit [ms]")
        ax_pc.set_ylabel("RRMS [%]")
        for a in (ax_ms, ax_pc):
            a.set_ylim(bottom=0.)
            a.grid(True, alpha=0.3)
        ax_ms.tick_params(labelbottom=False)
        ax_pc.set_xlabel("Iteration  (0 = starting model)")
        if self.res is not None and not self.running:
            head = "Convergence of the inversion"
            last = [("final ", {}),
                    (f"chi² = {self.res.chi2:.2f}",
                     chi2_style(self.res.chi2))]
        elif len(hist):
            head = "Inversion running: chi² after each iteration"
            last = [("current ", {}),
                    (f"chi² = {hist[-1]:.2f}", chi2_style(hist[-1]))]
        else:
            head = "Inversion progress"
            last = "waiting for the first forward calculation..."
        styled_title(ax, [head, last], fontsize=11)
        fig.subplots_adjust(left=0.08, right=0.97, bottom=0.07, top=0.9)
        self.progress_page.canvas.draw_idle()

# ----------------------------------------------------------------- result
    def set_result(self, result, save_dir=None):
        """Result of the inversion: draw everything, open the Model step."""
        self.res = result
        self._set_running(False)
        if save_dir is not None:
            self.save_dir = save_dir
        self.data = data_of(result)
        if result.misfit_history:
            self.misfits = list(result.misfit_history)
        self.diff = np.asarray(result.t_calc)-np.asarray(result.t_obs)
        self.stats = misfit_statistics(result.t_obs, result.t_calc)
        self.cell_area = np.array([polygon_area(c) for c in result.cells])
        self.smooth_rays = None
        self._set_coverage()
        for cb, on in ((self.cb_rays, result.show_rays),
                       (self.cb_mesh, result.show_mesh)):
            cb.blockSignals(True)
            cb.setChecked(on)
            cb.blockSignals(False)
        self._default_cut()
        self._init_scale(result)
        self.smooth_label.setText(f"Smoothing: {result.smoothing}")
        self.prog_bar.setValue(1000)
        self.prog_label.setText(
            f"Finished after {result.iterations} iterations: "
            f"{chi2_html(result.chi2)}<br>RMS (L2) = "
            f"{self.stats['rms']:.2f} ms, RRMS = {self.stats['rrms']:.1f} %, "
            f"mean |calc − obs| (L1) = {self.stats['l1']:.2f} ms, "
            f"{self.stats['n']} picks")
        self.statusBar().showMessage(
            f"Inversion finished: chi² = {result.chi2:.2f}")
        for act in [self.act_save] + self.fwi_actions:
            act.setEnabled(True)
        self.draw_model_page()
        self.draw_progress_page()
        self.draw_data_page()
        self._set_step_status()
        self.show_step(2)

# ----------------------------------------------------- velocity colour scale
    def _init_scale(self, result):
        """
        Colour scale of the result: colour map and limits chosen in the
        dialog of the tomography (fixed if given there, else automatic).
        """
        cov = np.asarray(result.coverage, dtype=float)
        final = np.asarray(result.final_model, dtype=float)
        covered = final[cov > 0] if np.any(cov > 0) else final
        self.auto_lim = auto_limits(result.start_model, covered)
# Kept as it is once changed by the user (new runs: same colours)
        if self.scale_edited:
            self.scale_box.refresh()
            return
        s = self.scale
        name = result.cmap_name or DEFAULT_CMAP
        s.cmap = name if known_cmap(name) else DEFAULT_CMAP
        s.colors, s.reverse = [], False
        s.fixed = bool(result.scale_fixed)
        levels = np.asarray(result.levels, dtype=float)
        if len(levels) > 1:
            s.vmin, s.vmax = float(levels[0]), float(levels[-1])
        else:
            s.vmin, s.vmax = self.auto_lim
        self.scale_box.refresh()

    def _velocity_colours(self):
        """Colour map and norm of the velocities, from the colour scale."""
        s = self.scale
        lim = s.limits(self.auto_lim)
        self.vcmap = s.colormap()
# Values outside the levels get the "under" and "over" colors of the colormap
        self.vnorm = BoundaryNorm(s.levels(lim), self.vcmap.N, clip=False)
        box = self.scale_box
        box.set_auto(self.auto_lim)
        n_lo, n_hi = outside(self.res.final_model, lim)
        box.set_outside(n_lo, n_hi, len(self.res.final_model), "model cells")
        box.set_special_warning(
            "" if s.special_ok(lim) else
            "The cyan of this map is outside the scale: colours spread "
            "evenly instead.")

    def _scale_changed(self):
        """The colour scale was edited: redraw the models (same zoom)."""
        self.scale_edited = True
        self.scale_box.refresh()
        if self.res is None or not hasattr(self, "ax_final"):
            return
        xlim, ylim = self.ax_final.get_xlim(), self.ax_final.get_ylim()
        self.draw_model_page()
        self.ax_final.set_xlim(xlim)
        self.ax_final.set_ylim(ylim)
        self.model_page.canvas.draw_idle()
        self.statusBar().showMessage(
            f"Colour scale: {self.scale.describe()}")

    def import_scale(self):
        fn, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Import a colour scale", self.save_dir, SCALE_FILTERS)
        if not fn:
            return
        try:
            new = ColourScale.load(fn, self.scale)
        except Exception as e:                                  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Colour scale",
                                          f"Cannot read {fn}:\n\n{e}")
            return
        self.scale.__dict__.update(new.__dict__)   # same object as the box
        self._scale_changed()
        self.statusBar().showMessage(
            f"Colour scale imported: {self.scale.describe()}")

    def export_scale(self):
        fn, flt = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export the colour scale", self.save_dir, SCALE_FILTERS)
        if not fn:
            return
        if not os.path.splitext(fn)[1]:   # extension from the chosen filter
            fn += {"Surfer": ".clr", "Contour": ".txt"}.get(flt.split()[0],
                                                            ".json")
        s = self.scale
        if not s.fixed:                   # save the limits shown now
            s = ColourScale(**{**s.__dict__, "fixed": True})
            s.vmin, s.vmax = self.auto_lim
        try:
            s.save(fn)
        except Exception as e:                                  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Colour scale",
                                          f"Cannot write {fn}:\n\n{e}")
            return
        self.statusBar().showMessage(f"Colour scale exported to {fn}")

# ------------------------------------------------------------------ model
    def _set_coverage(self):
        """
        log10 of the coverage of every cell: ray length per cell area
        (self.density True) or per cell, and its range.
        """
        cov = np.asarray(self.res.coverage, dtype=float)
        if self.density:
            with np.errstate(divide="ignore", invalid="ignore"):
                cov = np.where(self.cell_area > 0, cov/self.cell_area, 0.)
        with np.errstate(divide="ignore"):
            self.log_cov = np.where(cov > 0, np.log10(cov), np.nan)
        finite = self.log_cov[np.isfinite(self.log_cov)]
        self.lc_min = float(finite.min()) if len(finite) else 0.
        self.lc_max = float(finite.max()) if len(finite) else 1.
        if self.lc_max <= self.lc_min:
            self.lc_max = self.lc_min+1.

    def _default_cut(self):
        """Default cut-off: 10% quantile of the (non zero) coverage."""
        finite = self.log_cov[np.isfinite(self.log_cov)]
        cut0 = np.quantile(finite, 0.1) if len(finite) else self.lc_min
        self.slider.blockSignals(True)
        self.slider.setValue(self._cut_to_slider(cut0))
        self.slider.blockSignals(False)

    def _change_coverage(self, index):
        if self.res is None:
            return
        self.density = index == 0
        self._set_coverage()
        self._default_cut()
        self.draw_model_page()

    def _model_resize_draw(self, *args):
        if self.res is None:
            return
        self._model_resize()
        self.model_page.canvas.draw_idle()

    def _slider_to_cut(self, value):
        """log10 of the cut-off; None at the left end (cut-off 0)."""
        if value <= 0:
            return None
        return self.lc_min+(self.lc_max-self.lc_min)*(value-1)/(
            SLIDER_STEPS-1.)

    def _cut_to_slider(self, cut):
        if cut is None:
            return 0
        v = (cut-self.lc_min)/(self.lc_max-self.lc_min)*(SLIDER_STEPS-1.)+1
        return int(np.clip(round(v), 1, SLIDER_STEPS))

    def cutoff(self):
        """
        Actual coverage cut-off, log10 of the coverage (ray length per cell
        or per m²); None: cut-off 0, no shading.
        """
        return self._slider_to_cut(self.slider.value())

    def _model_axes_setup(self, ax, title):
        res = self.res
        ax.set_xlim(*res.xlim)
        ax.set_ylim(-res.zmax, max(0., self._top()))
        ax.set_aspect("auto")
        ax.set_title(title, fontsize=12)
        ax.set_ylabel("Depth [m]")
        ax.set_xlabel("Distance [m]")
        ax.xaxis.set_major_locator(MaxNLocator(nbins=12, steps=[1, 2, 5, 10]))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 5, 10]))
        if res.sensors is not None and len(res.sensors):
            s = np.asarray(res.sensors)
            ax.plot(s[:, 0], s[:, 1], "v", color="k", ms=4, zorder=7,
                    clip_on=False)

    def _top(self):
        s = self.res.sensors
        if s is None or len(s) == 0:
            return 0.
        return float(np.max(np.asarray(s)[:, 1]))

    def draw_model_page(self):
        """
        Final model, ray coverage and starting model: three axes at the same
        place, sharing their limits; the tab shows one of them.
        """
        res = self.res
        fig = self.model_page.fig
        fig.clear()
        self.ax_final = fig.add_subplot()
        self.ax_cov = fig.add_axes(self.ax_final.get_position(),
                                   sharex=self.ax_final,
                                   sharey=self.ax_final)
        self.ax_start = fig.add_axes(self.ax_final.get_position(),
                                     sharex=self.ax_final,
                                     sharey=self.ax_final)
        axs = [self.ax_final, self.ax_cov, self.ax_start]
        self._velocity_colours()

# Final model: faces coloured "by hand" so that they can be shaded
        self.pc_final = PolyCollection(res.cells, edgecolors="none",
                                       linewidths=0.)
        self.ax_final.add_collection(self.pc_final)
        self._model_axes_setup(self.ax_final, "Final model")
        self.rays_lc = LineCollection(res.rays, colors="k", linewidths=0.3,
                                      alpha=0.5, zorder=4)
        self.ax_final.add_collection(self.rays_lc)
        self.mesh_pc = PolyCollection(res.cells, facecolors="none",
                                      edgecolors=(0.3, 0.3, 0.3, 0.8),
                                      linewidths=0.2, zorder=3)
        self.ax_final.add_collection(self.mesh_pc)
        s = self.stats
        legend = (f"$\\chi^2$ = {res.chi2:.2f}\n"
                  f"RMS (L2) = {s['rms']:.2f} ms\n"
                  f"mean |calc-obs| (L1) = {s['l1']:.2f} ms\n"
                  f"{s['n']} picks, {res.iterations} iterations")
        box = AnchoredText(legend, loc="lower right", prop=dict(size=9),
                           frameon=True)
        box.patch.set_facecolor("white")
        box.patch.set_alpha(0.8)
        box.set_zorder(10)
        self.ax_final.add_artist(box)

# Coverage
        cov_norm = Normalize(self.lc_min, self.lc_max)
        lc = np.ma.masked_invalid(self.log_cov)
        pc_cov = PolyCollection(res.cells, array=lc, cmap=_coverage_cmap(),
                                norm=cov_norm, edgecolors="face",
                                linewidths=0.)
        self.ax_cov.add_collection(pc_cov)
        self._model_axes_setup(self.ax_cov, "Ray coverage")

# Starting model
        pc = PolyCollection(res.cells, array=np.asarray(res.start_model),
                            cmap=self.vcmap, norm=self.vnorm,
                            edgecolors="face",
                            linewidths=0.)
        self.ax_start.add_collection(pc)
        self._model_axes_setup(self.ax_start, "Starting model")

        for ax in axs:
            add_crosses(ax)
            draw_constraint_lines(ax, res.constraint_lines)
        if res.dir_start:
            for ax in axs:
                ax.text(0., 1.01, res.dir_start, transform=ax.transAxes,
                        ha="left", va="bottom", fontsize=11)
                ax.text(1., 1.01, res.dir_end, transform=ax.transAxes,
                        ha="right", va="bottom", fontsize=11)
        sm = ScalarMappable(norm=self.vnorm, cmap=self.vcmap)
# Colour bars in axes of their own, placed by _layout_model
        self.model_axes = axs
        self.model_caxes = [fig.add_axes([0.9, 0.1, 0.01, 0.2])
                            for _ in axs]
        fig.colorbar(sm, cax=self.model_caxes[0], label="Velocity [m/s]",
                     extend="both")
        label = ("log10(ray length per area [m/m²])" if self.density
                 else "log10(ray length [m])")
        cb = fig.colorbar(pc_cov, cax=self.model_caxes[1], label=label)
        cut = self.cutoff()
        self.cut_line = cb.ax.axhline(self.lc_min if cut is None else cut,
                                      color=ACCENT, lw=2)
        fig.colorbar(sm, cax=self.model_caxes[2], label="Velocity [m/s]",
                     extend="both")
        if res.title:
            fig.suptitle(res.title, fontsize=14, fontweight="bold",
                         y=0.995, va="top")
        self.ve_text = fig.text(0.995, 0.005, "", ha="right", va="bottom",
                                fontsize=10)
        if getattr(self, "_ve_cid", None) is None:
            self._ve_cid = fig.canvas.mpl_connect(
                "resize_event", self._model_resize)
        self._model_resize()
        self.show_model_tab(self.model_tabs.currentIndex(), draw=False)
        self.update_model_page()

    def show_model_tab(self, k, draw=True):
        """Tab k: 0 final model, 1 ray coverage, 2 starting model."""
        if self.res is None or not hasattr(self, "model_axes"):
            return
        k = max(int(k), 0)
        for i, (ax, cax) in enumerate(zip(self.model_axes,
                                          self.model_caxes)):
            ax.set_visible(i == k)
            ax.set_navigate(i == k)
            cax.set_visible(i == k)
        if draw:
            self.model_page.canvas.draw_idle()

    def _model_resize(self, *args):
        if self.res is None:
            return
        self._layout_model()
        self._update_exaggeration()

    def _layout_model(self):
        """
        Model panel as large as possible: the margins around it are fixed in
        points (room for labels and colour bar only).
        """
        fig = self.model_page.fig
        w_pt, h_pt = fig.get_size_inches()*72.
        if w_pt <= 0 or h_pt <= 0:
            return
        m = MODEL_MARGINS
        top = m["top"] if self.res.title else m["top"]-18.
        width = w_pt-m["left"]-m["right"]
        height = h_pt-top-m["bottom"]
        if width <= 10 or height <= 10:
            return
        left = m["left"]
# True scale: height/width of the panel = depth range/distance range. If the
# panel would be too high, it is made narrower (and centred)
        if self.cb_true.isChecked():
            ratio = self._depth_to_distance()
            if width*ratio <= height:
                height = width*ratio
            else:
                w_new = height/ratio
                left += (width-w_new)/2.
                width = w_new
        y_top = h_pt-top
        for ax, cax in zip(self.model_axes, self.model_caxes):
            ax.set_position([left/w_pt, (y_top-height)/h_pt,
                             width/w_pt, height/h_pt])
            cax.set_position([(left+width+m["cbar_pad"])/w_pt,
                              (y_top-height)/h_pt, m["cbar_width"]/w_pt,
                              height/h_pt])

    def _depth_to_distance(self):
        """Depth range / distance range of the model panel."""
        x0, x1 = self.res.xlim
        dz = max(0., self._top())+self.res.zmax
        return dz/abs(x1-x0) if x1 != x0 and dz > 0 else 0.3

    def model_figure_size(self, width_in=16.):
        """
        Figure size (inches) for saving a model tab: with true scale, the
        height follows from the width so that the panel is not reduced.
        """
        m = MODEL_MARGINS
        top = m["top"] if self.res.title else m["top"]-18.
        w_pt = width_in*72.
        if self.cb_true.isChecked():
            h_ax = (w_pt-m["left"]-m["right"])*self._depth_to_distance()
            h_ax = min(max(h_ax, 72.), 6.*72.)
        else:
            h_ax = 5.*72.
        return width_in, (top+m["bottom"]+h_ax)/72.

    def _update_exaggeration(self, *args):
        """Write the vertical exaggeration of the model panel."""
        ax = self.ax_final
        bb = ax.get_window_extent()
        x0, x1 = ax.get_xlim()
        z0, z1 = ax.get_ylim()
        if bb.width <= 0 or bb.height <= 0 or x1 == x0 or z1 == z0:
            return
        ve = (bb.height/abs(z1-z0))/(bb.width/abs(x1-x0))
        self.ve_text.set_text(f"Vertical exaggeration: x {ve:.2f}")

    def _ray_paths(self):
        """
        Rays to draw: those of the inversion, or, if "smooth rays" is
        checked, those traced in the smoothed model (calculated at the first
        use only, which takes a few seconds).
        """
        if not (self.cb_smooth.isChecked() and self.cb_rays.isChecked()):
            return self.res.rays
        if self.smooth_rays is None:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.smooth_rays = self.res.smooth_rays_fn()
            except Exception as error:
                print(f"Smooth rays could not be calculated: {error}")
                self.smooth_rays = []
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        if len(self.smooth_rays) == 0:
            self.cb_smooth.blockSignals(True)
            self.cb_smooth.setChecked(False)
            self.cb_smooth.blockSignals(False)
            return self.res.rays
        return self.smooth_rays

    def update_model_page(self, *args):
        res = self.res
        if res is None or not hasattr(self, "pc_final"):
            return
        cut = self.cutoff()
        rgba = self.vcmap(self.vnorm(np.asarray(res.final_model)))
        if self.cb_shade.isChecked():
            per = "per m² of cell" if self.density else "per cell"
            if cut is None:
                self.cut_label.setText("0: no shading")
            else:
                rgba[:, 3] = coverage_alpha(self.log_cov, cut)
                self.cut_label.setText(
                    f"10^{cut:.2f} = {10**cut:.3g} m of rays {per}")
        else:
            self.cut_label.setText("(fading off)")
        self.slider.setEnabled(self.cb_shade.isChecked())
        self.pc_final.set_facecolor(rgba)
        self.rays_lc.set_segments(self._ray_paths())
        self.cb_smooth.setEnabled(self.cb_rays.isChecked()
                                  and self.res.smooth_rays_fn is not None)
        self.rays_lc.set_visible(self.cb_rays.isChecked())
        self.mesh_pc.set_visible(self.cb_mesh.isChecked())
        if cut is not None:
            self.cut_line.set_ydata([cut, cut])
        self.cut_line.set_visible(self.cb_shade.isChecked()
                                  and cut is not None)
        self.model_page.canvas.draw_idle()

# ------------------------------------------------------------------- data
    def draw_data_page(self):
        """
        Travel times per shot; after the inversion also the calculated
        times, the misfit matrix and the mean misfit per shot and receiver.
        """
        res = self.res
        d = self.data
        fig = self.data_page.fig
        fig.clear()
        ax_h = fig.add_subplot(3, 1, 1)
        ax_m = fig.add_subplot(3, 1, 2, sharex=ax_h)
        ax_a = fig.add_subplot(3, 1, 3, sharex=ax_h)
        self.data_axes = (ax_h, ax_m, ax_a)
        self.data_cax = fig.add_axes([0.9, 0.4, 0.01, 0.2])
        self.shot_cax = fig.add_axes([0.9, 0.7, 0.01, 0.2])
        sx = np.asarray(d.shot_x, dtype=float)
        gx = np.asarray(d.rec_x, dtype=float)
        tobs = np.asarray(d.t_obs, dtype=float)
        tcal = None if res is None else np.asarray(res.t_calc, dtype=float)
        diff = self.diff
        self._data_numbers(sx, gx)

# Travel time curves: observed (dots) and calculated (lines), one colour per
# shot. The calculated curve starts at t = 0 at the shot position (there is
# usually no receiver exactly there).
# The colour of a shot gives its position (continuous colour scale with a
# colour bar), so that neighbouring shots have similar colours
        shots = np.unique(sx)
        shot_norm = Normalize(shots.min(), shots.max()
                              if shots.max() > shots.min() else shots.min()+1)
        shot_cmap = _shot_cmap()
        self.shot_artists = {}
        for s in shots:
            col = shot_cmap(shot_norm(s))
            k = np.where(sx == s)[0]
            k = k[np.argsort(gx[k])]
            dots, = ax_h.plot(gx[k], tobs[k], "o", ms=3.5, color=col)
            artists = [dots]
            if tcal is not None:
                xc = np.append(gx[k], s)
                tc = np.append(tcal[k], 0.)
                o = np.argsort(xc, kind="stable")
                line, = ax_h.plot(xc[o], tc[o], "-", lw=1.1, color=col)
                artists.append(line)
            star, = ax_h.plot([s], [0.], "*", ms=8, color=col,
                              mec="k", mew=0.4, clip_on=False, zorder=5)
            artists.append(star)
            self.shot_artists[s] = artists
        ax_h.plot([], [], "o", color="0.3", ms=3.5, label="observed")
        if tcal is not None:
            ax_h.plot([], [], "-", color="0.3", label="calculated")
        ax_h.plot([], [], "*", color="0.3", mec="k", mew=0.4, ms=8,
                  label="shot (t = 0)")
        ax_h.set_ylabel("Travel time [ms]")
        ax_h.set_ylim(bottom=0.)
        ax_h.set_title("Travel times per shot: observed (dots)"
                       + (" and calculated (lines)" if tcal is not None
                          else "") + ".  Click a curve to highlight it",
                       fontsize=11)
        ax_h.grid(True, color="0.88")
        fig.colorbar(ScalarMappable(norm=shot_norm, cmap=shot_cmap),
                     cax=self.shot_cax, label="Shot position [m]")
        ax_h.legend(fontsize=8, loc="lower left", bbox_to_anchor=(1.01, 0.),
                    borderaxespad=0., handlelength=1.4)
        x_all = np.concatenate([gx, sx]) if len(gx) else np.array([0., 1.])
        pad = 0.02*max(np.ptp(x_all), 1.)
        ax_h.set_xlim(x_all.min()-pad, x_all.max()+pad)

        if tcal is None:
# Before the result: misfit panels empty
            for ax in (ax_m, ax_a):
                ax.set_yticks([])
                ax.text(0.5, 0.5, "Misfit: available at the end of the "
                        "inversion", transform=ax.transAxes, ha="center",
                        va="center", fontsize=11, color="0.45")
            self.data_cax.set_visible(False)
            ax_a.set_xlabel("Position [m]")
            ax_m.tick_params(labelbottom=False)
        else:
# Misfit matrix: receiver position (x) vs shot position (y)
            ext = np.quantile(np.abs(diff), 0.99) if len(diff) else 1.
            ext = ext if ext > 0 else 1.
            ug, us = np.unique(gx), np.unique(sx)
            mat = np.full((len(us), len(ug)), np.nan)
            mat[np.searchsorted(us, sx), np.searchsorted(ug, gx)] = diff
            mesh = ax_m.pcolormesh(_edges(ug), _edges(us),
                                   np.ma.masked_invalid(mat), cmap="RdBu_r",
                                   vmin=-ext, vmax=ext, shading="flat")
            fig.colorbar(mesh, cax=self.data_cax, label="calc - obs [ms]")
            ax_m.set_ylabel("Shot position [m]")
            s = self.stats
            ax_m.set_title(f"Misfit per pick (receiver position "
                           f"horizontally): $\\chi^2$ = {res.chi2:.2f}, "
                           f"RMS = {s['rms']:.2f} ms", fontsize=11)
# Mean misfit per shot and per receiver
            self.mean_shot = np.array([diff[sx == v].mean() for v in us])
            self.mean_rec = np.array([diff[gx == v].mean() for v in ug])
            self.n_shot = np.array([np.sum(sx == v) for v in us])
            self.n_rec = np.array([np.sum(gx == v) for v in ug])
            ax_a.plot(us, self.mean_shot, "o-", color=SERIES_COLORS[0], ms=5,
                      lw=1.4, label="per shot")
            ax_a.plot(ug, self.mean_rec, "s-", color=SERIES_COLORS[1], ms=3,
                      lw=1.1, label="per receiver")
            ax_a.axhline(0., color="k", lw=0.8)
            ax_a.set_xlabel("Position [m]")
            ax_a.set_ylabel("Mean calc - obs [ms]")
            ax_a.set_title("Mean misfit per shot and per receiver (hover "
                           "the points for their numbers)", fontsize=11)
            ax_a.grid(True, color="0.88")
            ax_a.legend(fontsize=8, loc="upper left",
                        bbox_to_anchor=(1.01, 1.), borderaxespad=0.)
            for ax in (ax_h, ax_m):
                ax.tick_params(labelbottom=False)
        if d.title:
            fig.suptitle(d.title, fontsize=14, fontweight="bold",
                         y=0.995, va="top")

        self.data_ann = None
        canvas = self.data_page.canvas
        for cid in getattr(self, "_data_cids", []):
            canvas.mpl_disconnect(cid)
        self._data_cids = [
            canvas.mpl_connect("motion_notify_event", self._data_hover),
            canvas.mpl_connect("button_press_event", self._data_click),
            canvas.mpl_connect("resize_event", self._layout_data)]
        self._layout_data()
        canvas.draw_idle()

    def _layout_data(self, *args):
        """
        Three panels of the data page with the same width (same distance
        axis), margins fixed in points; legends and colour bar on the right.
        """
        fig = self.data_page.fig
        w_pt, h_pt = fig.get_size_inches()*72.
        m = DATA_MARGINS
        top = m["top"] if self.data.title else m["top"]-18.
        width = w_pt-m["left"]-m["right"]
        free = h_pt-top-m["bottom"]-2*m["gap"]
        if width <= 10 or free <= 30:
            return
        heights = [free*r/sum(DATA_HEIGHTS) for r in DATA_HEIGHTS]
        y_top = h_pt-top
        for ax, h in zip(self.data_axes, heights):
            ax.set_position([m["left"]/w_pt, (y_top-h)/h_pt, width/w_pt,
                             h/h_pt])
# Shot colour bar: upper part of the right margin of the first panel (the
# legend of the symbols is below it)
            if ax is self.data_axes[0]:
                hc = 0.6*h
                self.shot_cax.set_position(
                    [(m["left"]+width+m["cbar_pad"])/w_pt, (y_top-hc)/h_pt,
                     m["cbar_width"]/w_pt, hc/h_pt])
            if ax is self.data_axes[1]:
                self.data_cax.set_position(
                    [(m["left"]+width+m["cbar_pad"])/w_pt, (y_top-h)/h_pt,
                     m["cbar_width"]/w_pt, h/h_pt])
            y_top -= h+m["gap"]

    def _data_numbers(self, sx, gx):
        """Shot and receiver numbers of every position (if known)."""
        self.shot_numbers = {}
        self.rec_numbers = {}
        d = self.data
        if d.shot_nr is not None and len(d.shot_nr) == len(sx):
            self.shot_numbers = {float(x): int(n)
                                 for x, n in zip(sx, d.shot_nr)}
        if d.rec_nr is not None and len(d.rec_nr) == len(gx):
            self.rec_numbers = {float(x): int(n)
                                for x, n in zip(gx, d.rec_nr)}

    def _shot_name(self, x):
        n = self.shot_numbers.get(float(x))
        return f"{n} (x = {x:g} m)" if n is not None else f"x = {x:g} m"

    def _rec_name(self, x):
        n = self.rec_numbers.get(float(x))
        return f"{n} (x = {x:g} m)" if n is not None else f"x = {x:g} m"

    def _data_pick(self, event, radius=8.):
        """
        Object under the mouse on the data page: (text, shot position or
        None, xy) or None.
        """
        ax_h, ax_m, ax_a = self.data_axes
        ax = event.inaxes
        if ax is None or event.x is None:
            return None
        d = self.data
        sx = np.asarray(d.shot_x, dtype=float)
        gx = np.asarray(d.rec_x, dtype=float)
        tobs = np.asarray(d.t_obs, dtype=float)

        def nearest(x, y):
            pts = ax.transData.transform(np.column_stack([x, y]))
            dist = np.hypot(pts[:, 0]-event.x, pts[:, 1]-event.y)
            if len(dist) == 0:
                return None
            i = int(np.argmin(dist))
            return i if dist[i] <= radius else None

        if ax is ax_h:
            i = nearest(gx, tobs)
            if i is None:
                return None
            calc = "" if self.res is None else \
                f", calc {self.res.t_calc[i]:.2f} ms"
            return (f"shot {self._shot_name(sx[i])}\n"
                    f"receiver {self._rec_name(gx[i])}\n"
                    f"obs {tobs[i]:.2f} ms{calc}", sx[i], (gx[i], tobs[i]))
        if self.res is None:
            return None
        if ax is ax_m:
            i = nearest(gx, sx)
            if i is None:
                return None
            return (f"shot {self._shot_name(sx[i])}\n"
                    f"receiver {self._rec_name(gx[i])}\n"
                    f"calc - obs = {self.diff[i]:+.2f} ms", sx[i],
                    (gx[i], sx[i]))
        if ax is ax_a:
            us, ug = np.unique(sx), np.unique(gx)
            i = nearest(us, self.mean_shot)
            if i is not None:
                return (f"shot {self._shot_name(us[i])}\n"
                        f"mean calc - obs = {self.mean_shot[i]:+.2f} ms\n"
                        f"{self.n_shot[i]} picks", us[i],
                        (us[i], self.mean_shot[i]))
            i = nearest(ug, self.mean_rec)
            if i is not None:
                return (f"receiver {self._rec_name(ug[i])}\n"
                        f"mean calc - obs = {self.mean_rec[i]:+.2f} ms\n"
                        f"{self.n_rec[i]} picks", None,
                        (ug[i], self.mean_rec[i]))
        return None

    def _data_hover(self, event):
        hit = self._data_pick(event)
        ann = self.data_ann
        if hit is None:
            if ann is not None and ann.get_visible():
                ann.set_visible(False)
                self.data_page.canvas.draw_idle()
            return
        text, _, xy = hit
        if ann is None or ann.axes is not event.inaxes:
            if ann is not None:
                ann.remove()
            ann = event.inaxes.annotate(
                "", xy=(0, 0), xytext=(12, 12), textcoords="offset points",
                fontsize=9, zorder=20,
                bbox=dict(boxstyle="round", fc="lightyellow", ec="k"))
            self.data_ann = ann
# Box on the left of the point in the right half of the panel
        right = event.x > event.inaxes.bbox.x0+0.5*event.inaxes.bbox.width
        ann.set_horizontalalignment("right" if right else "left")
        ann.xyann = (-12 if right else 12, 12)
        ann.xy = xy
        ann.set_text(text)
        ann.set_visible(True)
        self.data_page.canvas.draw_idle()

    def _data_click(self, event):
        """Click on a shot: highlight its curves; elsewhere: all normal."""
        hit = self._data_pick(event)
        shot = hit[1] if hit is not None else None
        for s, artists in self.shot_artists.items():
            alpha = 1. if shot is None or s == shot else 0.12
            for a in artists:
                a.set_alpha(alpha)
        self.data_page.canvas.draw_idle()

# ------------------------------------------------------------------- save
    def save_figures_here(self):
        """Menu File > Save figures: into the folder of the results."""
        if self.res is None:
            return
        import os
        prefix = os.path.join(self.save_dir or os.getcwd(),
                              "inversion_results")
        files = self.save_figures(prefix)
        self.statusBar().showMessage(
            f"{len(files)} figures saved: {prefix}_*.png", 10000)
        print("Figures saved:\n    " + "\n    ".join(files))

    def save_figures(self, prefix):
        """
        Save the pages as prefix_data.png, _progress, _model, _coverage and
        _start_model (the three model tabs), with a fixed size (independent
        of the size of the window on the screen). Returns the file names.
        """
        files = []
        jobs = [(self.data_page, "data", (16., 14.), None),
                (self.progress_page, "progress", (13., 11.), None)]
        if self.res is not None:
            size = self.model_figure_size()
            jobs += [(self.model_page, name, size, k)
                     for k, name in enumerate(MODEL_FILES)]
        tab = self.model_tabs.currentIndex()
        for page, name, size, k in jobs:
            fig = page.fig
            old = fig.get_size_inches().copy()
            fig.set_size_inches(*size, forward=False)
            if k is not None:
                self.show_model_tab(k, draw=False)
                self._model_resize()
            elif page is self.data_page:
                self._layout_data()
            fname = f"{prefix}_{name}.png"
            fig.savefig(fname, dpi=120)
            files.append(fname)
            fig.set_size_inches(*old, forward=False)
            if k is not None:
                self._model_resize()
            elif page is self.data_page:
                self._layout_data()
        if self.res is not None:
            self.show_model_tab(tab, draw=False)
        for page in (self.data_page, self.progress_page, self.model_page):
            page.canvas.draw_idle()
        return files


def _coverage_cmap():
    try:
        import colorcet as cc
        return cc.cm.fire_r
    except ImportError:
        from matplotlib import colormaps
        return colormaps["inferno_r"]


def _shot_cmap():
    """
    Colour scale of the shot positions: viridis without its pale yellow end
    (hardly visible on white).
    """
    from matplotlib import colormaps
    from matplotlib.colors import ListedColormap
    return ListedColormap(colormaps["viridis"](np.linspace(0., 0.85, 256)),
                          name="viridis_shots")



def _edges(values):
    """Cell edges around sorted unique positions (midpoints between them)."""
    v = np.asarray(values, dtype=float)
    if len(v) == 1:
        return np.array([v[0]-0.5, v[0]+0.5])
    mid = 0.5*(v[1:]+v[:-1])
    return np.concatenate([[v[0]-(mid[0]-v[0])], mid,
                           [v[-1]+(v[-1]-mid[-1])]])


def _marker_size(gx, sx):
    """Square marker size so that neighbouring cells about touch."""
    n = max(len(np.unique(gx)), len(np.unique(sx)), 1)
    return max(4., min(60., 4000./n**1.5))
