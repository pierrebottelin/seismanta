"""
Scripted SeisManta demo (about 45 s): start screen, open the SEG2 records,
play with the gains, Interpret > Intercept times, Interpret > Time terms >
Plus-Minus, Interpret > Tomography.

Frames are composited from the app's own windows (widget.grab), so other
windows on the desktop never appear in the video. The picks of the example
data set (picks.dat) are used as they are.

usage: python tools/demo/make_demo_seismanta.py <frames_dir>
then:  ffmpeg -framerate 15 -i <frames_dir>/f%05d.png -c:v libx264
              -pix_fmt yuv420p -crf 20 seismanta_demo.mp4
"""
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]          # the seismanta repo
sys.path.insert(0, str(ROOT))

from PyQt5 import QtWidgets, QtCore, QtGui  # noqa: E402
from PyQt5.QtCore import Qt, QPoint, QRect  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402

FRAMES = Path(sys.argv[1])
FPS = 15
STAGE_W, STAGE_H = 1600, 900          # logical pixels
# Example data and its working copy (demo_video/ is ignored by git)
EXAMPLE = ROOT / "example_data" / "fontaines_salees"
WORK = ROOT / "demo_video" / "demo_data"

QtWidgets.QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
app = QtWidgets.QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
from seismanta import Pyrefra  # noqa: E402
from seismanta import splash  # noqa: E402
from seismanta.plotting import inversion_results  # noqa: E402
from seismanta.plotting import intercept_window, plus_minus_window  # noqa
from seismanta.utilities.intercept_times import anchor_time  # noqa: E402

splash.load_fonts()
app.setWindowIcon(splash.app_icon())

# --------------------------------------------------------------- data folder
if WORK.exists():
    shutil.rmtree(WORK)
shutil.copytree(EXAMPLE, WORK, ignore=shutil.ignore_patterns(
    "images", "README.md", "PyRefra.config"))
# The example config is Latin-1: rewritten in UTF-8 (read as UTF-8 here)
_cfg = (EXAMPLE / "PyRefra.config").read_bytes().decode("latin-1")
(WORK / "line.config").write_text(_cfg, encoding="utf-8")

SCREEN = app.primaryScreen()
DPR = SCREEN.devicePixelRatio()
STAGE = QRect(40, 40, STAGE_W, STAGE_H)   # where the main window client sits
SPLASH_SCALE = 1.4


# --------------------------------------------------------------- recorder
class Recorder:
    def __init__(self):
        FRAMES.mkdir(parents=True, exist_ok=True)
        for f in FRAMES.glob("*.png"):
            f.unlink()
        self.n = 0
        self.cursor = QPoint(STAGE_W//2, STAGE_H//2)   # stage coordinates
        self.ripples = []          # [x, y, age]
        self.caption = ""
        self.card = None           # truthy: show the start screen
        self._splash = None
        self.key = ""              # keyboard key shown as a keycap
        self.rect = None           # rubber band (stage coordinates)
        self.main_window = None
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.tick)
        self.pending = []          # (frame number, script step)
        self.busy = False

    def start(self):
        self.timer.start(int(1000/FPS))

    # ---- composition
    @staticmethod
    def _big(w):
        """Windows filling the stage: drawn without a fake title bar."""
        return isinstance(w, (intercept_window.InterceptTimesWindow,
                              inversion_results.InversionResultsWindow))

    def _windows(self):
        tops = [w for w in QtWidgets.QApplication.topLevelWidgets()
                if w.isVisible() and w.width() > 30
                and not isinstance(w, QtWidgets.QSplashScreen)]

        def rank(w):
            if w is self.main_window:
                return 0
            if isinstance(w, plus_minus_window.PlusMinusWindow):
                return 2
            if isinstance(w, intercept_window.InterceptTimesWindow):
                return 1
            if isinstance(w, inversion_results.InversionResultsWindow):
                return 3
            if isinstance(w, QtWidgets.QMenu):
                return 6
            if isinstance(w, QtWidgets.QMessageBox):
                return 5
            return 4
        return sorted(tops, key=rank)

    def compose(self):
        W, H = int(STAGE_W*DPR), int(STAGE_H*DPR)
        img = QtGui.QImage(W, H, QtGui.QImage.Format_RGB888)
        img.setDevicePixelRatio(DPR)
        p = QtGui.QPainter(img)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        grad = QtGui.QLinearGradient(0, 0, 0, STAGE_H)
        grad.setColorAt(0, QtGui.QColor(38, 52, 70))
        grad.setColorAt(1, QtGui.QColor(20, 28, 40))
        p.fillRect(0, 0, STAGE_W, STAGE_H, grad)
        if self.card is None:
            for w in self._windows():
                g = w.geometry()
                x, y = g.x()-STAGE.x(), g.y()-STAGE.y()
                framed = not isinstance(w, QtWidgets.QMenu) and \
                    w is not self.main_window and not self._big(w)
                if framed:
                    # drop shadow and a simple title bar
                    p.fillRect(x+6, y-22+6, g.width(), g.height()+24,
                               QtGui.QColor(0, 0, 0, 90))
                    p.fillRect(x-1, y-24, g.width()+2, g.height()+25,
                               QtGui.QColor(70, 70, 75))
                    p.fillRect(x, y-23, g.width(), 22,
                               QtGui.QColor(245, 245, 247))
                    p.setPen(QtGui.QColor(30, 30, 30))
                    p.setFont(QtGui.QFont("Segoe UI", 9))
                    p.drawText(QRect(x+10, y-23, g.width()-20, 22),
                               Qt.AlignVCenter | Qt.AlignLeft,
                               w.windowTitle())
                # into its logical rectangle, whatever the pixmap's scale
                p.drawPixmap(QRect(x, y, g.width(), g.height()), w.grab())
        else:
            self._draw_card(p)
        if self.rect is not None and self.card is None:
            p.setPen(QtGui.QPen(QtGui.QColor(220, 30, 30), 2, Qt.DashLine))
            p.setBrush(QtGui.QColor(220, 30, 30, 30))
            p.drawRect(self.rect)
        self._draw_caption(p)
        self._draw_key(p)
        self._draw_cursor(p)
        p.end()
        return img

    def _draw_card(self, p):
        if self._splash is None:
            self._splash = splash.render_splash(DPR*SPLASH_SCALE)
        w, h = splash.WIDTH*SPLASH_SCALE, splash.HEIGHT*SPLASH_SCALE
        x, y = (STAGE_W-w)/2, (STAGE_H-h)/2
        p.fillRect(QtCore.QRectF(x+8, y+10, w, h), QtGui.QColor(0, 0, 0, 90))
        p.drawPixmap(QtCore.QRectF(x, y, w, h), self._splash,
                     QtCore.QRectF(self._splash.rect()))

    def _draw_key(self, p):
        if not self.key or self.card is not None:
            return
        f = QtGui.QFont("Segoe UI", 24, QtGui.QFont.Bold)
        p.setFont(f)
        tw = QtGui.QFontMetrics(f).horizontalAdvance(self.key)
        wk = max(68, tw+36)
        r = QRect(STAGE_W//2-wk//2, STAGE_H-170, wk, 68)
        p.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 2))
        p.setBrush(QtGui.QColor(250, 250, 250, 235))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(QtGui.QColor(20, 20, 20))
        p.drawText(r, Qt.AlignCenter, self.key)

    def _draw_caption(self, p):
        if not self.caption or self.card is not None:
            return
        f = QtGui.QFont("Segoe UI", 15, QtGui.QFont.DemiBold)
        p.setFont(f)
        tw = QtGui.QFontMetrics(f).horizontalAdvance(self.caption)
        r = QRect(STAGE_W//2 - tw//2 - 22, STAGE_H-78, tw+44, 46)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(15, 25, 40, 215))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(QtGui.QColor(255, 255, 255))
        p.drawText(r, Qt.AlignCenter, self.caption)

    def _draw_cursor(self, p):
        if self.card is not None:
            return
        for rp in self.ripples:
            a = max(0, 200 - rp[2]*25)
            rad = 6 + rp[2]*3
            p.setPen(QtGui.QPen(QtGui.QColor(255, 200, 0, a), 3))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QtCore.QPointF(rp[0], rp[1]), rad, rad)
        x, y = self.cursor.x(), self.cursor.y()
        poly = QtGui.QPolygonF([QtCore.QPointF(x+dx, y+dy) for dx, dy in
                                [(0, 0), (0, 19), (4.5, 14.5), (8, 22),
                                 (11, 21), (7.5, 13.5), (13.5, 13.5)]])
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255), 1.6))
        p.setBrush(QtGui.QColor(0, 0, 0))
        p.drawPolygon(poly)

    # ---- frames
    def write(self, img=None):
        img = img if img is not None else self.compose()
        tag = (self.caption, bool(self.card))
        if tag != getattr(self, "_last_tag", None):
            self._last_tag = tag
            print(f"T {self.n/FPS:5.1f} s  {'[splash] ' if self.card else ''}"
                  f"{self.caption}", flush=True)
        img.save(str(FRAMES / f"f{self.n:05d}.png"))
        self.n += 1
        self.ripples = [[r[0], r[1], r[2]+1] for r in self.ripples
                        if r[2] < 8]

    def tick(self):
        if self.busy:
            return
        self.busy = True
        try:
            self.write()
            # Video clock: script steps wait a number of frames, not seconds
            due = [s for s in self.pending if s[0] <= self.n]
            self.pending = [s for s in self.pending if s[0] > self.n]
            for _, step in due:
                QtCore.QTimer.singleShot(0, step)
        finally:
            self.busy = False

    def hold(self, seconds):
        """Write duplicate frames now (used while the app blocks)."""
        img = self.compose()
        for _ in range(int(seconds*FPS)):
            self.write(img)


REC = Recorder()


# --------------------------------------------------------------- driver
class Runner:
    """Run generator scripts; a yielded number is a pause in seconds (video
    time). Several scripts may be active at once (one drives a dialog that
    another one opened and is blocked in)."""

    last = time.time()        # real time of the last script step

    def run(self, gen, delay=0.):
        def step():
            Runner.last = time.time()
            try:
                wait = next(gen)
            except StopIteration:
                return
            except Exception:
                import traceback
                traceback.print_exc()
                print("SCRIPT ERROR, quitting", flush=True)
                os._exit(3)
            REC.pending.append((REC.n+max(1, int(round((wait or 0)*FPS))),
                                step))
        REC.pending.append((REC.n+int(round(delay*FPS)), step))


RUN = Runner()


def stage_pos(widget, local=None):
    """Stage coordinates of a point of a widget (default: its centre)."""
    local = local if local is not None else widget.rect().center()
    g = widget.mapToGlobal(local)
    return QPoint(g.x()-STAGE.x(), g.y()-STAGE.y())


def hover(widget, local):
    """Mouse move event (no button) to a widget: matplotlib hover."""
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(local),
                           Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)


def move_to(target, dur=0.6, over=None):
    """Move the drawn cursor to target (stage coordinates). over: widget
    that receives the mouse moves on the way (live hover)."""
    start = QPoint(REC.cursor)
    n = max(1, int(dur*FPS))
    for i in range(1, n+1):
        s = i/n
        s = s*s*(3-2*s)
        REC.cursor = QPoint(int(start.x()+(target.x()-start.x())*s),
                            int(start.y()+(target.y()-start.y())*s))
        if over is not None:
            g = QPoint(REC.cursor.x()+STAGE.x(), REC.cursor.y()+STAGE.y())
            hover(over, over.mapFromGlobal(g))
        yield 1/FPS


def ripple():
    REC.ripples.append([REC.cursor.x(), REC.cursor.y(), 0])


def click_widget(widget, local=None, dur=0.6, button=Qt.LeftButton,
                 modifier=Qt.NoModifier, over=None):
    local = local if local is not None else widget.rect().center()
    yield from move_to(stage_pos(widget, local), dur, over)
    ripple()
    yield 0.12
    QTest.mouseClick(widget, button, modifier, local)


def click_async(widget, local=None, dur=0.6):
    """Like click_widget, for a button that opens a modal dialog: the click
    runs later, so this script is not blocked in the dialog's loop."""
    local = local if local is not None else widget.rect().center()
    yield from move_to(stage_pos(widget, local), dur)
    ripple()
    yield 0.12
    QtCore.QTimer.singleShot(0, lambda: QTest.mouseClick(
        widget, Qt.LeftButton, Qt.NoModifier, local))
    yield 0.1


def find_top(cls, title=None):
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, cls) and w.isVisible() and \
                (title is None or title in w.windowTitle()):
            return w
    return None


def wait_for(cls, title=None, timeout=60.):
    t0 = time.time()
    while time.time()-t0 < timeout:
        w = find_top(cls, title)
        if w is not None:
            return w
        yield 0.05
    raise RuntimeError(f"window {cls.__name__} {title} never appeared")


def place(w, center=True, x=None, y=None, adjust=True):
    """Move a top-level window inside the stage."""
    if adjust:
        w.adjustSize()
    if center:
        x = STAGE.x() + (STAGE_W - w.width())//2
        y = STAGE.y() + max(30, (STAGE_H - w.height())//2)
    w.move(x, y)


def submenu_of(a):
    """Submenu opened by a menu entry: plain, or coloured (levels.py)."""
    return a.menu() or getattr(a, "submenu", None)


def menu_path(action):
    """[(menu, entry shown in it)] from the menu bar down to action. The
    teaching-level entries (levels.py) are coloured buttons standing for
    the action."""
    bar = MAIN.window.menuBar()

    def is_entry(a):
        if a is action:
            return True
        b = getattr(a, "button", None)
        return b is not None and not hasattr(a, "submenu") and \
            b.text().startswith(action.text())

    def search(menu):
        for a in menu.actions():
            if is_entry(a):
                return [(menu, a)]
            sub = submenu_of(a)
            if sub is not None:
                found = search(sub)
                if found:
                    return [(menu, a)] + found
        return None
    for a in bar.actions():
        if a.menu() is not None:
            found = search(a.menu())
            if found:
                return a, found
    raise RuntimeError(f"action {action.text()} not in the menus")


def menu_action(action, dur=0.6, trigger=True):
    """Open the menus down to action (submenus included), click it."""
    win = MAIN.window
    bar = win.menuBar()
    top, path = menu_path(action)
    yield from click_widget(bar, bar.actionGeometry(top).center(), dur)
    yield 0.35
    opened = [path[0][0]]
    for menu, a in path:
        geo = menu.actionGeometry(a)
        yield from move_to(stage_pos(menu, geo.center()), 0.4)
        sub = submenu_of(a)
        if sub is not None:
            menu.setActiveAction(a)
            if not sub.isVisible():
                sub.popup(menu.mapToGlobal(geo.topRight()))
            opened.append(sub)
            yield 0.3
    yield 0.25
    ripple()
    yield 0.1
    for m in reversed(opened):
        m.hide()
    bar.setActiveAction(None)
    # the slot may block (dialog loop): that's fine, other scripts keep going
    if trigger:
        QtCore.QTimer.singleShot(0, action.trigger)
    yield 0.1


def accept_dialog(title, pause=1.0, edits=None):
    """Wait for a Pyrefra.Dialog, optionally edit fields, click Ok."""
    d = yield from wait_for(Pyrefra.Dialog, title)
    place(d)
    yield 0.4
    for idx, text in (edits or {}).items():
        line = d.dlines[idx]
        yield from click_widget(line, dur=0.4)
        line.selectAll()
        yield 0.15
        line.setText("")
        for i in range(len(text)):
            line.setText(text[:i+1])
            yield 0.08
        yield 0.2
    yield pause
    yield from click_widget(d.yes_btn, dur=0.5)


def auto_dismiss_messages():
    """Any QMessageBox: show it a moment, then press its default button."""
    seen = set()
    while True:
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible() and \
                    id(w) not in seen:
                seen.add(id(w))
                place(w)
                print("message box:", w.text())

                def press(w=w):
                    b = w.defaultButton() or w.buttons()[0]
                    b.click()
                QtCore.QTimer.singleShot(1500, press)
        yield 0.1


MAIN = None


def wait_idle(timeout=120.):
    """Wait until SeisManta has finished the running action."""
    t0 = time.time()
    while MAIN.function != "main" and time.time()-t0 < timeout:
        yield 0.05


def press_key(widget, qtkey, label, hold=0.4):
    """Real key event to the widget, with a keycap shown on screen."""
    REC.key = label
    yield 0.25
    QTest.keyClick(widget, qtkey)
    yield hold
    REC.key = ""
    yield 0.1


def data_to_stage(canvas, ax, x, t):
    """(stage point, canvas-local point) of data coordinates."""
    cdpr = getattr(canvas, "device_pixel_ratio", 1.) or 1.
    px, py = ax.transData.transform((x, t))
    local = QPoint(int(px/cdpr), int((canvas.figure.bbox.height-py)/cdpr))
    return stage_pos(canvas, local), local


# --------------------------------------------------------------- the story
def drive_file_dialog():
    d = yield from wait_for(QtWidgets.QFileDialog)
    d.setDirectory(str(WORK))
    d.resize(900, 520)
    place(d, adjust=False)
    yield 0.5
    view = d.findChild(QtWidgets.QListView, "listView")
    model = view.model()
    root = view.rootIndex()
    for _ in range(100):
        if model.rowCount(root) > 30:
            break
        yield 0.05
    names = sorted(model.index(r, 0, root).data()
                   for r in range(model.rowCount(root)))
    seg2 = [n for n in names if n.endswith(".seg2")]

    def rect_of(name):
        for r in range(model.rowCount(root)):
            ix = model.index(r, 0, root)
            if ix.data() == name:
                view.scrollTo(ix)
                return view.visualRect(ix).center()
    yield from click_widget(view.viewport(), rect_of(seg2[0]), dur=0.5)
    yield 0.3
    pos = rect_of(seg2[-1])
    yield from move_to(stage_pos(view.viewport(), pos), 0.5)
    ripple()
    yield 0.1
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.ShiftModifier, pos)
    yield 0.2
    if len(view.selectionModel().selectedRows()) < len(seg2):
        view.selectAll()
    yield 0.2
    if len(view.selectionModel().selectedRows()) < len(seg2):
        d.selectFile(" ".join(f'"{n}"' for n in seg2))
    print("selected", len(view.selectionModel().selectedRows()))
    yield 0.5
    box = d.findChild(QtWidgets.QDialogButtonBox)
    btn = box.button(QtWidgets.QDialogButtonBox.Open)
    yield from click_widget(btn, dur=0.5)
    REC.caption = "Reading 31 shot records ..."
    yield 0.05


def zoom_drag(canvas, ax, x0, x1, t0, t1):
    a, _ = data_to_stage(canvas, ax, x0, t1)
    b, _ = data_to_stage(canvas, ax, x1, t0)
    yield from move_to(a, 0.5)
    ripple()
    yield 0.1
    n = int(0.6*FPS)
    for i in range(1, n+1):
        s = i/n
        s = s*s*(3-2*s)
        c = QPoint(int(a.x()+(b.x()-a.x())*s), int(a.y()+(b.y()-a.y())*s))
        REC.cursor = c
        REC.rect = QRect(a, c).normalized()
        yield 1/FPS
    yield 0.25
    REC.rect = None


def gains():
    w = MAIN.window
    canvas = w.figs[w.fig_plotted].canvas
    ax = w.axes[w.fig_plotted]
    x0, x1 = ax.get_xlim()
    REC.caption = "Zoom on the first arrivals"
    yield from menu_action(w.zoom, dur=0.45, trigger=False)
    yield from zoom_drag(canvas, ax, x0, x1, -0.003, 0.08)
    w.followRect = lambda: None            # the drag above replaces it
    w.coor_x = [x0, x1]
    w.coor_y = [-0.003, 0.08]
    w.zooming()
    yield 0.4
    REC.caption = "Gain: amplify the traces (+ key)"
    for _ in range(2):
        yield from press_key(w, Qt.Key_Plus, "+", hold=0.3)
    yield 0.2
    REC.caption = "Automatic gain control (AGC)"
    RUN.run(accept_dialog("AGC gain", pause=0.3))
    yield from menu_action(w.Agc, dur=0.45)
    yield from wait_idle()
    yield 1.3


def two_segments(p, direction, tol):
    """Breakpoints (crossover, far point) of a 2-segment hodochrone fitted to
    the picks of one shot on one side."""
    x0 = p["x"]
    t0 = anchor_time(p["rec_x"], p["t"], x0, tol)
    off = direction*(p["rec_x"]-x0)
    use = off > tol
    o, t = off[use], p["t"][use]-t0
    order = np.argsort(o)
    o, t = o[order], t[order]
    best = None
    for k in range(3, len(o)-3):
        s1 = np.sum(o[:k]*t[:k])/np.sum(o[:k]**2)
        a, b = np.polyfit(o[k:], t[k:], 1)
        if not 0 < a < s1 or b <= 0:
            continue
        err = np.sum((t[:k]-s1*o[:k])**2) + np.sum((t[k:]-a*o[k:]-b)**2)
        if best is None or err < best[0]:
            best = (err, s1, a, b)
    _, s1, a, b = best
    oc = b/(s1-a)
    of = o.max()
    return [(x0+direction*oc, t0+s1*oc), (x0+direction*of, t0+b+a*of)]


def draw_hodochrone(win, shot, direction):
    """Button 'Pick hodochrone...' (or the coloured A/B buttons), choose the
    shot, click the crossover and the far point, Enter."""
    canvas, ax = win.canvas, win.ax_data
    if isinstance(win, plus_minus_window.PlusMinusWindow):
        win.start_branch(shot, direction)
    else:
        btn = [b for b in win.findChildren(QtWidgets.QPushButton)
               if b.text().startswith("Pick hodochrone")][0]
        yield from click_async(btn, dur=0.4)
        d = yield from wait_for(intercept_window.BranchDialog)
        place(d)
        d.shot_box.setCurrentIndex(d.shot_box.findData(shot))
        d.dir_box.setCurrentIndex(d.dir_box.findData(direction))
        yield 0.35
        yield from click_widget(d.ok_button, dur=0.35)
        yield 0.1
    for x, t in two_segments(win.picks[shot], direction, win.tol):
        target, local = data_to_stage(canvas, ax, x, t)
        yield from move_to(target, 0.45, over=canvas)
        ripple()
        yield 0.1
        QTest.mouseClick(canvas, Qt.LeftButton, Qt.NoModifier, local)
        yield 0.2
    yield from press_key(canvas, Qt.Key_Return, "Enter", hold=0.25)


def hover_section_shot(win, shot, pause):
    """Hover the star of a shot in the section: its rays."""
    c = win.canvas
    _, local = data_to_stage(c, win.ax_model, win.picks[shot]["x"], 0.)
    yield from move_to(stage_pos(c, local), 0.6, over=c)
    hover(c, local)
    yield pause


def intercept():
    w = MAIN.window
    REC.caption = "Interpret › Intercept times"
    yield from menu_action(w.InterceptTimes, dur=0.45)
    d = yield from wait_for(intercept_window.ShotChoiceDialog)
    place(d)
    # shots 1, 16 and 31 checked (the list is long: no clicking through it)
    keep = {0, 15, 30}
    for i in range(d.list.count()):
        it = d.list.item(i)
        it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in keep
                         else Qt.Unchecked)
    REC.caption = "Interpret › Intercept times: shots 1, 16 and 31"
    yield 0.9
    yield from click_widget(d.ok_button, dur=0.4)
    win = yield from wait_for(intercept_window.InterceptTimesWindow)
    yield 0.5
    REC.caption = "Draw the hodochrones: direct wave, then refraction"
    yield from draw_hodochrone(win, 0, 1)
    yield from draw_hodochrone(win, 30, -1)
    REC.caption = "Two-layer model from the reciprocal pair"
    yield 0.8
    REC.caption = "Hover a shot: its rays"
    yield from hover_section_shot(win, 0, 1.5)


def plus_minus():
    w = MAIN.window
    REC.caption = "Interpret › Time terms › Plus-Minus"
    # the menu bar of the main window, seen through the intercept window
    iw = find_top(intercept_window.InterceptTimesWindow)
    iw.hide()
    yield 0.1
    yield from menu_action(w.PlusMinus, dur=0.45)
    d = yield from wait_for(plus_minus_window.PairDialog)
    place(d)
    REC.caption = "Shots A, B (ends) and C (centre): hodochrones taken over"
    yield 1.0
    yield from click_widget(d.ok_button, dur=0.4)
    win = yield from wait_for(plus_minus_window.PlusMinusWindow)
    REC.caption = "Plus terms: depth.  Minus terms: V2"
    yield 1.2
    yield from click_widget(win.complete_box, QPoint(8, 12), dur=0.5)
    REC.caption = "Complete the missing refracted times"
    yield 1.1
    REC.caption = "Hover a geophone: its plus-minus triangle"
    c = win.canvas
    gs = win.result.valid
    g = gs[len(gs)//3]
    _, local = data_to_stage(c, win.ax_model, g.x, 0.)
    local = QPoint(local.x(), local.y()+4)     # just inside the section
    yield from move_to(stage_pos(c, local), 0.6, over=c)
    hover(c, local)
    yield 1.8


def tomography():
    w = MAIN.window
    pm = find_top(plus_minus_window.PlusMinusWindow)
    pm.hide()
    REC.caption = "Interpret › Tomography (pyGIMLi)"
    yield 0.2
    RUN.run(accept_dialog("Inversion parameters", pause=0.4))
    yield from menu_action(w.Tomography, dur=0.45)


def story():
    global MAIN
    REC.card = True                      # start screen: logos, references
    yield 2.5
    REC.card = None
    REC.caption = "Open the SEG2 shot records"
    RUN.run(drive_file_dialog())
    yield 0.1
    MAIN = Pyrefra.Main(str(ROOT / "seismanta"), str(WORK))  # file dialog
    w = MAIN.window
    REC.main_window = w
    to_stage(w)
    w.show()
    print("main window", w.geometry(), w.screen().name(), flush=True)
    REC.caption = "31 shots, 60 geophones, picks of an earlier session"
    yield 1.0
    yield from gains()
    yield from intercept()
    yield from plus_minus()
    yield from tomography()


def place_progress():
    """Keep the inversion progress dialog in the stage; once the results
    window appears, show its tabs."""
    while True:
        r = find_top(inversion_results.InversionResultsWindow)
        if r is not None:
            break
        yield 0.05
    print("results window", r.geometry(), r.screen().name(), flush=True)
    REC.caption = "Velocity model with ray coverage"
    yield 2.0
    yield from click_widget(r.cb_rays, QPoint(8, r.cb_rays.height()//2),
                            dur=0.5)
    REC.caption = "Ray paths"
    yield 1.5
    yield from click_widget(r.cb_rays, QPoint(8, r.cb_rays.height()//2),
                            dur=0.3)
    tabbar = r.tabs.tabBar()
    yield from click_widget(tabbar, tabbar.tabRect(2).center(), dur=0.5)
    REC.caption = "Observed vs calculated travel times"
    yield 2.2
    REC.timer.stop()
    print("frames:", REC.n, "duration s:", REC.n/FPS, flush=True)
    os._exit(0)


# The progress dialog updates once per iteration: hold each state a moment
_orig_step = inversion_results.InversionProgress.step


def _step(self, iteration, inv):
    _orig_step(self, iteration, inv)
    d = self.dialog
    if not getattr(d, "_placed", False):
        place(d)
        d._placed = True
    REC.caption = "Inverting the travel times ..."
    REC.hold(0.35 if iteration <= 1 else 0.07)


inversion_results.InversionProgress.step = _step


# Several monitors: SeisManta opens its main window on the physically
# biggest one, whose scale (dpi) is not the one of the video. Here every
# window stays on the primary screen.
QtWidgets.QApplication.screens = staticmethod(lambda: [SCREEN])


def to_stage(w):
    """Window on the primary screen, at the stage geometry."""
    w.winId()                                # creates the native window
    if w.windowHandle() is not None:
        w.windowHandle().setScreen(SCREEN)
    w.setGeometry(STAGE)


# Maximized windows fill the stage in the video
def _show_in_stage(self):
    to_stage(self)
    self.show()


for cls in (inversion_results.InversionResultsWindow,
            intercept_window.InterceptTimesWindow):
    cls.showMaximized = _show_in_stage

# No question about FWI output files after the tomography (not in the story)
from seismanta.utilities.utilities import Utilities  # noqa: E402
Utilities.prepare_FWI = lambda self: None

# Keep the user's screen calm: windows are composited, not screenshotted
QtWidgets.QMessageBox.question = staticmethod(
    lambda *a, **k: QtWidgets.QMessageBox.No)

REC.start()
QtCore.QTimer.singleShot(15*60*1000, lambda: (print("WATCHDOG timeout"),
                                             os._exit(4)))


def _stalled():
    """Video much longer than planned: the story is stuck, e.g. in the loop
    of a modal dialog (the frames keep coming meanwhile)."""
    if REC.n/FPS > 90:
        print(f"STALLED at frame {REC.n} ({REC.n/FPS:.1f} s): "
              f"{REC.caption}", flush=True)
        os._exit(5)


_stall_timer = QtCore.QTimer()
_stall_timer.timeout.connect(_stalled)
_stall_timer.start(5000)
RUN.run(auto_dismiss_messages())
RUN.run(place_progress())
RUN.run(story())
app.exec_()
print("done", REC.n)
