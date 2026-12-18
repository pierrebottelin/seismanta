# -*- coding: utf-8 -*-
"""
Utilities > Tau_P: slant stack (tau-p transform) of the gather on the screen,
shown in a "Tau-P" tab of the data window.

For every apparent velocity v (or slowness p = 1/v) the traces are summed
along the line t = tau + |x|/v. A straight event (direct wave, refraction,
air wave) of velocity v0 and intercept time tau0 gives a spot at (v0, tau0).

Three ways of summing:
    semblance      coherence between the traces, 0 to 1 (default). An event
                   that is strong on one trace only, or noise, gives little.
    envelope stack sum of the trace envelopes (no oscillation of the wavelet)
    stack          sum of the signed amplitudes (the classical tau-p)

Contains the following:
    tau_p_transform   (pure numpy)
    TauPMixin         (tab of the data window)
"""

import numpy as np
import matplotlib
from matplotlib.backends.backend_qt5agg import (
    FigureCanvasQTAgg as FigureCanvas,
    NavigationToolbar2QT as NavigationToolbar)
from matplotlib.figure import Figure
from PyQt5 import QtWidgets
from scipy.ndimage import uniform_filter1d
from scipy.signal import hilbert

from .canvas_manager import HelpLabel
from .spectrum_tab import gather_dt

MODES = ["Semblance", "Envelope stack", "Stack"]
AXES = ["Velocity", "Slowness"]
HELP = ("Each spot is a straight event: its velocity (or slowness) and its "
        "intercept time tau (t = tau + offset/v). Horizontal bands at high "
        "velocity: events at the same time on all traces (coherent noise). "
        "Curves: curved travel times (velocity gradient) or a strong event "
        "on a single trace; semblance suppresses the latter.")


def tau_p_transform(data, offsets, dt, velocities, ntau, t0=0.,
                    mode="Semblance", gate=0.005, normalize=True):
    """
    Slant stack of traces.

    Parameters
    ----------
    data : 2D array [ntraces, nsamples]
    offsets : 1D array [ntraces]
        Distance of the traces to the shot [m] (the sign is ignored)
    dt : float
        Sampling interval [s]
    velocities : 1D array [nv]
        Apparent velocities [m/s]
    ntau : int
        Number of intercept times, from 0 with step dt
    t0 : float
        Time of the first sample of the traces [s]
    mode : "Semblance", "Envelope stack" or "Stack"
    gate : float
        Length of the time gate of the semblance [s]
    normalize : bool
        Divide every trace by its standard deviation

    Returns
    -------
    2D array [nv, ntau]. For the stacks, the mean over the traces which have
    a sample at the time wanted.
    """
    d = np.array(data, dtype=float)
    off = np.abs(np.asarray(offsets, dtype=float))
    if normalize:
        sig = np.std(d, axis=1, keepdims=True)
        sig[sig == 0] = 1.
        d = d/sig
    if mode == "Envelope stack":
        d = np.abs(hilbert(d, axis=1))
    nsamp = d.shape[1]
    rows = np.arange(len(off))[:, None]
    tau = np.arange(ntau)[None, :]
    nwin = max(int(round(gate/dt)), 1)
    out = np.zeros((len(velocities), ntau))
    for iv, v in enumerate(velocities):
        idx = np.rint((off/v-t0)/dt).astype(int)[:, None]+tau
        ok = (idx >= 0) & (idx < nsamp)
        vals = np.where(ok, d[rows, np.clip(idx, 0, nsamp-1)], 0.)
        n = np.maximum(ok.sum(axis=0), 1)
        total = vals.sum(axis=0)
        if mode == "Semblance":
            num = uniform_filter1d(total**2, nwin)
            den = uniform_filter1d((vals**2).sum(axis=0), nwin)*n
# small water level: where there is no signal the ratio is noise
            out[iv] = np.clip(num/(den+1e-3*den.mean()+1e-30), 0., 1.)
        else:
            out[iv] = total/n
    return out


def _spin(low, high, value, step, decimals=0):
    box = QtWidgets.QDoubleSpinBox()
    box.setRange(low, high)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setValue(value)
    box.setKeyboardTracking(False)
    return box


class TauPMixin:
    """"Tau-P" tab of the data window."""

    taup_page = None

    def openTauP(self):
        """Utilities > Tau_P: open the tab (or go to it)."""
        if self.taup_page is not None:
            self.data_tabs.setCurrentWidget(self.taup_page)
            self.fillTauP()
            return
        answer = self.main.test_function()
        if not answer:
            return
        if self.dg_flag:
            QtWidgets.QMessageBox.warning(
                self, "Tau-P", "The tau-p transform can only be done for a "
                "shot, file or receiver gather.")
            return
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(self.mplvl.contentsMargins())
        layout.setSpacing(self.mplvl.spacing())
        self.taup_fig = Figure()
        self.taup_canvas = FigureCanvas(self.taup_fig)
        layout.addWidget(self.taup_canvas, stretch=1)

        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(NavigationToolbar(self.taup_canvas, page))
        controls.addWidget(QtWidgets.QLabel("Sum:"))
        self.taup_mode = QtWidgets.QComboBox()
        self.taup_mode.addItems(MODES)
        controls.addWidget(self.taup_mode)
        controls.addWidget(QtWidgets.QLabel("Axis:"))
        self.taup_axis = QtWidgets.QComboBox()
        self.taup_axis.addItems(AXES)
        controls.addWidget(self.taup_axis)
        controls.addWidget(QtWidgets.QLabel("v min [m/s]:"))
        self.taup_vmin = _spin(10., 20000., 100., 50.)
        controls.addWidget(self.taup_vmin)
        controls.addWidget(QtWidgets.QLabel("v max [m/s]:"))
        self.taup_vmax = _spin(20., 50000., 3100., 100.)
        controls.addWidget(self.taup_vmax)
        controls.addWidget(QtWidgets.QLabel("tau max [s]:"))
        self.taup_tmax = _spin(0.01, 100., self.data.nsamp*self.data.dt,
                               0.05, 3)
        controls.addWidget(self.taup_tmax)
        controls.addWidget(QtWidgets.QLabel("gate [ms]:"))
        self.taup_gate = _spin(1., 200., 5., 1.)
        self.taup_gate.setToolTip("Length of the time gate of the semblance")
        controls.addWidget(self.taup_gate)
        self.taup_norm = QtWidgets.QCheckBox("normalize traces")
        self.taup_norm.setChecked(True)
        controls.addWidget(self.taup_norm)
        controls.addStretch(1)
        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.closeTauP)
        controls.addWidget(close_btn)
        layout.addLayout(controls)

        info = HelpLabel(page)
        info.setHelpText(HELP)
        layout.addWidget(info)
        for w in (self.taup_vmin, self.taup_vmax, self.taup_tmax,
                  self.taup_gate):
            w.valueChanged.connect(self.fillTauP)
        for w in (self.taup_mode, self.taup_axis):
            w.currentIndexChanged.connect(self.fillTauP)
        self.taup_norm.toggled.connect(self.fillTauP)
        self.taup_page = page
        self.data_tabs.addTab(page, "Tau-P")
        self.data_tabs.setCurrentWidget(page)
        self.fillTauP()

    def fillTauP(self, *args):
        """Compute and plot the transform of the gather on the screen."""
        if self.taup_page is None:
            return
        fig = self.taup_fig
        fig.clear()
        x = np.asarray(self.x, dtype=float)
        v = np.asarray(self.v)
        vmin, vmax = self.taup_vmin.value(), self.taup_vmax.value()
        if len(x) == 0 or v.ndim != 2 or v.shape[0] < len(x) or vmax <= vmin:
            self.taup_canvas.draw_idle()
            return
        tr = np.asarray(self.actual_traces, dtype=int)[:len(x)]
        dt, _ = gather_dt(
            self.data.st, np.asarray(self.traces.file)[tr],
            np.asarray(self.traces.trace)[tr], self.data.dt)
        nv = 150
        slowness = self.taup_axis.currentText() == "Slowness"
        if slowness:
            p = np.linspace(1./vmax, 1./vmin, nv)
            vel = 1./p
        else:
            vel = np.linspace(vmin, vmax, nv)
            p = 1./vel
        ntau = max(int(self.taup_tmax.value()/dt), 2)
        mode = self.taup_mode.currentText()
        out = tau_p_transform(
            v[:len(x)], x, dt, vel, ntau, t0=self.data.t0, mode=mode,
            gate=self.taup_gate.value()/1000., normalize=self.taup_norm.isChecked())
        ax = fig.subplots()
        tau = np.arange(ntau)*dt
        xs = p*1000. if slowness else vel
        img = ax.pcolormesh(xs, tau, out.T, cmap=matplotlib.colormaps[
            "viridis"], shading="auto",
            vmin=0. if mode != "Stack" else None)
        ax.set_xlabel("Slowness [ms/m]" if slowness else "Velocity [m/s]")
        ax.set_ylabel("Intercept time [s]")
        try:
            ax.set_title("Tau-P, " + self.axes[self.fig_plotted].get_title())
        except (IndexError, TypeError, AttributeError):
            ax.set_title("Tau-P")
        fig.colorbar(img, ax=ax, label=mode)
        self.taup_canvas.draw_idle()

    def closeTauP(self):
        """Remove the tab and go back to the signals."""
        page = self.taup_page
        if page is not None:
            index = self.data_tabs.indexOf(page)
            if index >= 0:
                self.data_tabs.removeTab(index)
            page.deleteLater()
        self.taup_page = None
        self.data_tabs.setCurrentWidget(self.mplwindow)
