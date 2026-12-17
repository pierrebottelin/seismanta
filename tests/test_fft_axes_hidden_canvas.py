"""
A seismogram canvas replaced while the FFT tab is shown (another shot chosen)
must not make the spectra tiny. Run with:
python -m pytest tests/test_fft_axes_hidden_canvas.py
"""

from types import SimpleNamespace

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as Canvas
from matplotlib.figure import Figure
from PyQt5 import QtWidgets

from seismanta.plotting.spectrum_tab import SpectrumTabMixin

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class Fake(SpectrumTabMixin):
    pass


def test_new_hidden_canvas_gives_full_size_spectra():
    tabs = QtWidgets.QTabWidget()
    time_page = QtWidgets.QWidget()
    mplvl = QtWidgets.QVBoxLayout(time_page)
    canvas = Canvas(Figure())
    mplvl.addWidget(canvas)
    fft_canvas = Canvas(Figure())
    tabs.addTab(time_page, "time")
    tabs.addTab(fft_canvas, "fft")
    tabs.resize(1500, 900)
    tabs.show()
    app.processEvents()
    tabs.setCurrentIndex(1)                 # the FFT tab is on the screen
    app.processEvents()

    # another shot: the seismogram canvas is replaced while hidden
    mplvl.removeWidget(canvas)
    canvas.close()
    canvas = Canvas(Figure())
    mplvl.addWidget(canvas)
    ax = canvas.figure.add_subplot()

    fake = Fake()
    fake.canvas, fake.fft_canvas, fake.mplvl = canvas, fft_canvas, mplvl
    fake.axes, fake.fig_plotted = [ax], 0
    rect = fake._timeAxesFractions()
    assert rect is not None
    x0, y0, w, h = rect
    assert w > 0.6 and h > 0.6, rect
