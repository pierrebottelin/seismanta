# -*- coding: utf-8 -*-
"""
Filter > f-k filter: rejection of a band of apparent velocities [v1, v2] in
the frequency-wavenumber (f-k) plane, to suppress the ground roll (everything
slower than v2: v1 = 0) or the air wave (a band around 340 m/s).

The filter is a mask applied to the 2D Fourier transform of the gather, with
the SIGNED position along the line as space axis. A wave travelling away from
the shot towards positive x and one travelling towards negative x have
opposite wavenumbers but the same |f/k|: the mask is symmetric in k, so
traces on both sides of the shot (and shots inside the spread) are treated in
one go, without splitting the gather.

The traces must lie on a regular grid. Dead or missing traces (gaps of
integer multiples of the spacing) are interpolated for the transform and
dropped afterwards; an irregular spacing is refused with an explanation.

Contains the following:
    FKGeometryError, regular_grid, fk_mask, FKFilter  (pure numpy)
    FKFilterMixin   (tab of the data window)
"""

import numpy as np
import matplotlib
from matplotlib.backends.backend_qt5agg import (
    FigureCanvasQTAgg as FigureCanvas,
    NavigationToolbar2QT as NavigationToolbar)
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from PyQt5 import QtCore, QtWidgets
from scipy.fft import next_fast_len
from scipy.signal.windows import tukey

from .canvas_manager import HelpLabel
from .spectrum_tab import gather_dt

MIN_TRACES = 6
SPACING_TOLERANCE = 0.1      # [fraction of the spacing]
MAX_MISSING = 0.5            # [fraction of the grid]
DB_RANGE = 60.
PRESETS = {"Ground roll": (0., 250.), "Air wave": (250., 450.)}


class FKGeometryError(ValueError):
    """Trace positions are not usable for an f-k filter."""


def regular_grid(x, tol=SPACING_TOLERANCE, max_missing=MAX_MISSING):
    """
    Place traces on a regular grid.

    Parameters
    ----------
    x : 1D array
        Position of every trace along the line [m], signed, any order
    tol : float
        Largest accepted distance of a trace to its grid position, as a
        fraction of the spacing
    max_missing : float
        Largest accepted fraction of grid positions without trace

    Returns
    -------
    dx : float
        Grid spacing [m]
    pos : 1D int array
        Grid index of every trace (same order as x)
    ngrid : int
        Number of grid positions

    Raises
    ------
    FKGeometryError with an explanation if the spacing is not regular.
    """
    x = np.asarray(x, dtype=float)
    if len(x) < MIN_TRACES:
        raise FKGeometryError(
            f"At least {MIN_TRACES} traces are needed ({len(x)} here).")
    order = np.argsort(x, kind="stable")
    xs = x[order]
    d = np.diff(xs)
    dx = float(np.median(d))
    if dx <= 0 or np.min(d) < 0.2*dx:
        raise FKGeometryError(
            "Some traces are at (almost) the same position (e.g. several "
            "components or repeated receivers): select one component or "
            "one trace per position first.")
    pos = np.rint((xs-xs[0])/dx).astype(int)
# Spacing refined with the whole line, then positions again
    if pos[-1] > 0:
        dx = float((xs[-1]-xs[0])/pos[-1])
        pos = np.rint((xs-xs[0])/dx).astype(int)
    dev = np.abs((xs-xs[0])/dx-pos)
    if np.any(np.diff(pos) < 1) or dev.max() > tol:
        raise FKGeometryError(
            "The trace spacing is too irregular for an f-k filter: "
            f"typical spacing {dx:.3g} m, but some traces are up to "
            f"{dev.max()*dx:.3g} m ({dev.max()*100:.0f}% of the spacing) "
            "away from the regular grid.")
    ngrid = int(pos[-1])+1
    missing = (ngrid-len(xs))/ngrid
    if missing > max_missing:
        raise FKGeometryError(
            f"{missing*100:.0f}% of the grid positions have no trace: "
            "too many gaps to interpolate.")
    out = np.empty(len(x), dtype=int)
    out[order] = pos
    return dx, out, ngrid


def to_grid(data, pos, ngrid):
    """
    Traces [ntraces, nsamples] to a grid array [nsamples, ngrid]; empty grid
    positions are linearly interpolated between their neighbours.
    """
    grid = np.zeros((data.shape[1], ngrid))
    present = np.zeros(ngrid, dtype=bool)
    grid[:, pos] = np.asarray(data, dtype=float).T
    present[pos] = True
    idx = np.nonzero(present)[0]
    for j in np.nonzero(~present)[0]:
        b = idx[np.searchsorted(idx, j)]
        a = idx[np.searchsorted(idx, j)-1]
        grid[:, j] = ((b-j)*grid[:, a]+(j-a)*grid[:, b])/(b-a)
    return grid


def _smooth_step(u):
    u = np.clip(u, 0., 1.)
    return 0.5-0.5*np.cos(np.pi*u)


def fk_mask(freq, k, v1, v2, taper=0.15):
    """
    Pass mask in the f-k plane: 0 for apparent velocities |f/k| between v1 and
    v2, 1 elsewhere, with smooth edges (half-width: taper*v) around v1 and v2.

    Parameters
    ----------
    freq : 1D array [nf] (columns of the transform are k, rows are f)
    k : 1D array [nk]
    v1, v2 : float
        Lower and upper velocity of the rejected band [m/s], 0 <= v1 < v2
    taper : float
        Edge half-width, fraction of the velocity

    Returns
    -------
    2D array [nf, nk] with values from 0 to 1
    """
    f = np.abs(np.asarray(freq, dtype=float))[:, None]
    kk = np.abs(np.asarray(k, dtype=float))[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        v = np.where(kk > 0, f/kk, np.inf)
    lo = np.ones_like(v)
    if v1 > 0:
        lo = _smooth_step((v-v1*(1-taper))/(2*taper*v1))
    hi = 1.-_smooth_step((v-v2*(1-taper))/(2*taper*v2))
    return 1.-lo*hi


class FKFilter:
    """
    f-k transform of one gather, filtered with any velocity band.

    Parameters
    ----------
    data : 2D array [ntraces, nsamples]
    x : 1D array [ntraces]
        Signed position of the traces along the line [m]
    dt : float
        Sampling interval [s]
    """

    def __init__(self, data, x, dt):
        self.dt = float(dt)
        self.dx, self.pos, self.ngrid = regular_grid(x)
        self.nsamp = np.shape(data)[1]
        self.grid = to_grid(np.asarray(data), self.pos, self.ngrid)
        self.nt2 = next_fast_len(2*self.nsamp, real=True)
        self.nx2 = next_fast_len(2*self.ngrid)
        self.F = np.fft.fft(np.fft.rfft(self.grid, n=self.nt2, axis=0),
                            n=self.nx2, axis=1)
        self.freq = np.fft.rfftfreq(self.nt2, self.dt)
        self.k = np.fft.fftfreq(self.nx2, self.dx)
        self.nmissing = self.ngrid-len(self.pos)
        self.scale = None

    def mask(self, v1, v2, taper=0.15):
        return fk_mask(self.freq, self.k, v1, v2, taper)

    def removed_grid(self, v1, v2, taper=0.15):
        """Part of the data in the rejected band, grid [nsamp, ngrid]"""
        m = 1.-self.mask(v1, v2, taper)
        r = np.fft.irfft(np.fft.ifft(self.F*m, axis=1), n=self.nt2, axis=0)
        return r[:self.nsamp, :self.ngrid]

    def removed(self, v1, v2, taper=0.15):
        """Part of the data in the rejected band, traces [ntraces, nsamp]"""
        return self.removed_grid(v1, v2, taper)[:, self.pos].T

    def filtered(self, v1, v2, taper=0.15):
        """
        Filtered traces [ntraces, nsamp], same order as the input. It is the
        input minus the rejected part, so nothing changes if nothing is
        rejected.
        """
        return self.grid[:, self.pos].T-self.removed(v1, v2, taper)

    def spectrum(self, grid, n1=0, n2=None):
        """
        Amplitude spectrum for display of a grid [nsamp, ngrid] (the data,
        the filtered data or the removed part): samples n1 to n2 only, each
        trace divided by the standard deviation of the original trace in
        this window (strong near traces do not hide the others; the same
        factor for all three spectra so they stay comparable), mean removed,
        tapered in time and along the line, zero padded.

        Returns
        -------
        k : 1D array, increasing; k > 0 for waves travelling towards
            increasing x
        freq : 1D array
        amp : 2D array [nfreq, nk]
        """
        n2 = self.nsamp if n2 is None else n2
        if self.scale is None or self.scale[0] != (n1, n2):
            w = self.grid[n1:n2]
            sig = np.std(w, axis=0)
            floor = 1e-3*sig.max() if sig.max() > 0 else 1.
            self.scale = ((n1, n2), np.maximum(sig, floor))
        d = np.asarray(grid)[n1:n2]
        d = (d-d.mean(axis=0))/self.scale[1]
        d = d*tukey(d.shape[0], 0.2)[:, None]*tukey(d.shape[1], 0.2)[None, :]
        nt = next_fast_len(2*d.shape[0], real=True)
        nx = next_fast_len(2*d.shape[1])
        amp = np.abs(np.fft.fft(np.fft.rfft(d, n=nt, axis=0), n=nx, axis=1))
# numpy's forward transform puts waves towards +x at negative k: flip
        amp = np.fft.fftshift(amp, axes=1)[:, ::-1]
        k = -np.fft.fftshift(np.fft.fftfreq(nx, self.dx))[::-1]
        return k, np.fft.rfftfreq(nt, self.dt), amp


# ---------------------------------------------------------------------------
# Tab of the data window
# ---------------------------------------------------------------------------

def _spin(low, high, value, step, decimals=0):
    box = QtWidgets.QDoubleSpinBox()
    box.setRange(low, high)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setValue(value)
    box.setKeyboardTracking(False)
    return box


class FKFilterMixin:
    """"f-k filter" tab of the data window."""

    fk_page = None
    fk_filter = None

    def openFKFilter(self):
        """Filter > f-k filter: open the tab on the gather on the screen."""
        if self.main.function == "fk_filter" and self.fk_page is not None:
            self.data_tabs.setCurrentWidget(self.fk_page)
            return
        answer = self.main.test_function()
        if not answer:
            return
        x = np.asarray(self.x, dtype=float)
        v = np.asarray(self.v)
        if len(x) == 0 or v.ndim != 2 or v.shape[0] < len(x):
            self.fkError("No data on the screen.")
            return
        tr = np.asarray(self.actual_traces, dtype=int)[:len(x)]
        dt, mixed = gather_dt(
            self.data.st, np.asarray(self.traces.file)[tr],
            np.asarray(self.traces.trace)[tr], self.data.dt)
        if mixed:
            self.fkError("The traces of this gather have different "
                         "sampling intervals.")
            return
        try:
            flt = FKFilter(v[:len(x)], x, dt)
        except FKGeometryError as error:
            self.fkError(str(error))
            return
        self.setupFKTab(flt)
        self.main.function = "fk_filter"
        self.data_tabs.setCurrentWidget(self.fk_page)
        self.fillFKTab()

    def fkError(self, text):
        QtWidgets.QMessageBox.warning(self, "f-k filter", text)

    def setupFKTab(self, flt):
        """Create the tab (and drop a previous one) for the transform flt."""
        self.closeFKTab(select_signal=False)
        self.fk_filter = flt
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(self.mplvl.contentsMargins())
        layout.setSpacing(self.mplvl.spacing())
        self.fk_fig = Figure()
        self.fk_canvas = FigureCanvas(self.fk_fig)
        layout.addWidget(self.fk_canvas, stretch=1)

        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(NavigationToolbar(self.fk_canvas, page))
        for name in PRESETS:
            btn = QtWidgets.QPushButton(name)
            btn.setToolTip("Fill the velocities below with a usual value "
                           f"for the {name.lower()}")
            btn.clicked.connect(lambda _=False, n=name: self.fkPreset(n))
            controls.addWidget(btn)
        v1, v2 = PRESETS["Ground roll"]
        controls.addWidget(QtWidgets.QLabel("Reject from [m/s]:"))
        self.fk_v1 = _spin(0., 20000., v1, 10.)
        controls.addWidget(self.fk_v1)
        controls.addWidget(QtWidgets.QLabel("to [m/s]:"))
        self.fk_v2 = _spin(1., 20000., v2, 10.)
        controls.addWidget(self.fk_v2)
        controls.addWidget(QtWidgets.QLabel("edge [%]:"))
        self.fk_taper = _spin(2., 50., 15., 1.)
        self.fk_taper.setToolTip("Smoothness of the edges of the rejected "
                                 "band, in % of the velocity")
        controls.addWidget(self.fk_taper)
        controls.addWidget(QtWidgets.QLabel("f max [Hz]:"))
        nyq = 0.5/self.fk_filter.dt
        self.fk_fmax = _spin(1., nyq, min(300., nyq), 10.)
        controls.addWidget(self.fk_fmax)
        self.fk_show_removed = QtWidgets.QCheckBox("show removed")
        controls.addWidget(self.fk_show_removed)
        controls.addStretch(1)
        apply_btn = QtWidgets.QPushButton("Apply...")
        apply_btn.clicked.connect(self.applyFK)
        controls.addWidget(apply_btn)
        cancel_btn = QtWidgets.QPushButton("Cancel")
        cancel_btn.clicked.connect(lambda: self.closeFKTab())
        controls.addWidget(cancel_btn)
        layout.addLayout(controls)

        self.fk_info = HelpLabel(page)
        layout.addWidget(self.fk_info)
        for w in (self.fk_v1, self.fk_v2, self.fk_taper, self.fk_fmax):
            w.valueChanged.connect(self.fillFKTab)
        self.fk_show_removed.toggled.connect(self.fillFKTab)
        self.fk_page = page
        self.data_tabs.addTab(page, "f-k filter")

    def fkPreset(self, name):
        v1, v2 = PRESETS[name]
        for box, val in ((self.fk_v1, v1), (self.fk_v2, v2)):
            box.blockSignals(True)
            box.setValue(val)
            box.blockSignals(False)
        self.fillFKTab()

    def fkParameters(self):
        """Velocity band and edge width from the controls (checked)."""
        v1, v2 = self.fk_v1.value(), self.fk_v2.value()
        if v2 <= v1:
            return None
        return v1, v2, self.fk_taper.value()/100.

    def fillFKTab(self, *args):
        """Spectra before and after the filter, with the rejected band."""
        flt = getattr(self, "fk_filter", None)
        if self.fk_page is None or flt is None:
            return
        par = self.fkParameters()
        fig = self.fk_fig
        fig.clear()
        if par is None:
            self.fk_canvas.draw_idle()
            self.fk_info.setHelpText(
                "The upper velocity must be larger than the lower one.")
            return
        v1, v2, tap = par
# Same time window as in the "Signal (time)" tab (as the FFT tab)
        n1 = max(int(self.nt_mn), 0)
        n2 = int(self.nt_mx) if self.nt_mx > 0 else flt.nsamp
        n2 = min(max(n2, n1+8), flt.nsamp)
        rem = flt.removed_grid(v1, v2, tap)
        ks, freq, a_before = flt.spectrum(flt.grid, n1, n2)
        _, _, a_after = flt.spectrum(flt.grid-rem, n1, n2)
        ref = a_before.max() or 1.
        nfm = min(int(np.searchsorted(freq, self.fk_fmax.value()))+1,
                  len(freq))
        panels = [("Before", a_before), ("After", a_after)]
        if self.fk_show_removed.isChecked():
            panels.append(("Removed", flt.spectrum(rem, n1, n2)[2]))
        axes = fig.subplots(1, len(panels), sharex=True, sharey=True)
        axes = np.atleast_1d(axes)
        cmap = matplotlib.colormaps["viridis"]
        knyq = 0.5/flt.dx
        for ax, (title, a) in zip(axes, panels):
            db = 20.*np.log10(a[:nfm]/ref+1e-12)
            img = ax.pcolormesh(ks, freq[:nfm], np.clip(db, -DB_RANGE, 0),
                                cmap=cmap, vmin=-DB_RANGE, vmax=0,
                                shading="auto")
            ax.set_title(title)
            ax.set_xlabel("k [1/m] (> 0: towards +x)")
            ax.xaxis.set_major_locator(MaxNLocator(4, symmetric=True))
            for v in (v1, v2):
                if v > 0:
                    ax.plot([-knyq, 0, knyq], [v*knyq, 0, v*knyq], "w--",
                            lw=1)
            ax.set_xlim(ks.min(), ks.max())
            ax.set_ylim(0, freq[nfm-1])
        axes[0].set_ylabel("Frequency [Hz]")
        fig.colorbar(img, ax=list(axes), orientation="horizontal",
                     fraction=0.05, pad=0.12, aspect=50,
                     label=f"Amplitude [dB] (0 = maximum before, "
                           f"-{DB_RANGE:.0f} shown)")
        self.fk_canvas.draw_idle()
        total = np.sum(flt.grid[:, flt.pos]**2)
        share = 100.*np.sum(rem[:, flt.pos]**2)/total if total > 0 else 0.
        alias = ", ".join(f"{v:.0f} m/s above {v*knyq:.0f} Hz"
                          for v in (v1, v2) if v > 0)
        text = (f"{len(flt.pos)} traces every {flt.dx:.3g} m"
                + (f" ({flt.nmissing} missing positions interpolated)"
                   if flt.nmissing else "")
                + f"; energy removed: {share:.1f}% (of the whole traces; spectra: "
                + "window of the time tab, traces normalised). Spatial aliasing "
                + f"(Nyquist {knyq:.3g} 1/m): {alias} wrap around beyond "
                + "the dashed lines' end, the band no longer matches the "
                + "event there. Caution: first arrivals slower than the "
                + "upper velocity are filtered too.")
        self.fk_info.setHelpText(text)

    def closeFKTab(self, select_signal=True):
        """Remove the f-k tab (cancel, or after applying)."""
        page = self.fk_page
        if page is not None:
            index = self.data_tabs.indexOf(page)
            if index >= 0:
                self.data_tabs.removeTab(index)
            page.deleteLater()
        self.fk_page = None
        self.fk_filter = None
        if select_signal:
            self.data_tabs.setCurrentWidget(self.mplwindow)
            if self.main.function == "fk_filter":
                self.main.function = "main"
            self.setHelp(self.main_text)

    def applyFK(self):
        """Validation dialog; filter this shot or all shots, then close."""
        par = self.fkParameters()
        if par is None:
            self.fkError("The upper velocity must be larger than the lower "
                         "one.")
            return
        v1, v2, tap = par
        results, ok = self.main.dialog(
            [["This shot", "All shots"]], ["r"], [1],
            f"Apply the f-k filter ({v1:.0f}-{v2:.0f} m/s) and return to "
            "the signals")
        if not ok:
            return
        if int(results[0]) == 0:
            self.fkApplyThisGather(v1, v2, tap)
        else:
            self.fkApplyAllShots(v1, v2, tap)
        utilities = self.main.utilities
        utilities.filtered = True
        utilities.filtered_all = utilities.filtered_all or int(results[0]) == 1
        self.closeFKTab()
        self.drawNew(True)

    def fkStore(self, tr, row):
        """Write one filtered trace back (muted traces are left alone)."""
        amp = self.traces.amplitudes[tr]
        ifile, itrace = self.traces.file[tr], self.traces.trace[tr]
        if amp > 0:
            self.data.st[ifile][itrace].data = np.float32(row)
        elif amp < 0:
            self.data.st[ifile][itrace].data = -np.float32(row)

    def fkApplyThisGather(self, v1, v2, tap):
        new = self.fk_filter.filtered(v1, v2, tap)
        v = np.array(self.v, dtype=float)
        v[:new.shape[0]] = new
        self.v = v
        for it, tr in enumerate(self.actual_traces[:new.shape[0]]):
            self.fkStore(tr, new[it])

    def fkApplyAllShots(self, v1, v2, tap):
        """
        Every shot with its own geometry and sampling interval; shots whose
        traces are not on a regular grid are skipped (and listed).
        """
        traces = self.traces
        skipped = []
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            for isht, info in traces.sht_pt_dict.items():
                files, trs, recs = info["file"], info["trace"], info["receiver"]
                if len(files) < MIN_TRACES:
                    continue
                itr = [traces.sht_rec_dict[(isht, r)] for r in recs]
                try:
                    data = np.array(
                        [self.data.st[f][t].data*traces.amplitudes[i]
                         for f, t, i in zip(files, trs, itr)], dtype=float)
                    dt = float(self.data.st[files[0]][trs[0]].stats.delta)
                    flt = FKFilter(data, np.asarray(traces.offset)[itr], dt)
                except (FKGeometryError, ValueError) as error:
                    skipped.append((isht+1, str(error)))
                    continue
                new = flt.filtered(v1, v2, tap)
                for i, row in zip(itr, new):
                    self.fkStore(i, row)
                QtWidgets.QApplication.processEvents()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
# The screen shows the data of the stream again
        v = np.array(self.v, dtype=float)
        for it, tr in enumerate(self.actual_traces[:v.shape[0]]):
            row = self.data.st[traces.file[tr]][traces.trace[tr]].data
            v[it, :len(row)] = row*np.sign(traces.amplitudes[tr])
        self.v = v
        if skipped:
            text = "\n".join(f"shot {n}: {e}" for n, e in skipped[:10])
            print(f"f-k filter: {len(skipped)} shots skipped\n{text}")
            self.fkError(f"{len(skipped)} shots could not be filtered "
                         f"(irregular geometry):\n{text}")
