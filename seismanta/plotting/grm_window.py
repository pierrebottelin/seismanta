"""
Window of menu Interpret > Time terms > GRM (Generalized Reciprocal Method,
Palmer 1980), two layers.

Shots and hodochrones as in the plus-minus window (A, B mandatory, A', B',
C optional; hodochrones of 2 segments, taken from the intercept-time or
plus-minus window if drawn there; "Edit hodochrone..." with live update).

The GRM uses the time of A at Y and of B at X, XY apart, G halfway. The
functions are computed for XY = 0 (plus-minus), 1, 2... geophone spacings:

    velocity analysis   t_V = (t_AY - t_BX + T_AB) / 2     slope 1/V'
    time-depth          t_G = (t_AY + t_BX - (T_AB + XY/V')) / 2

Choosing XY (list "XY"): the optimum XY gives the straightest velocity
analysis and the time-depths with the most detail. The list proposes a
suggested XY (straightest t_V, closest to the theoretical 2 h tan(i_c)).

Panels: picks with the hodochrones; coverage of the chosen XY (G where Y is
refracted from A and X from B); velocity analysis: t_V minus its line, one
curve per XY, shifted (the straightest is the optimum); time-depths t_G of
all XY (chosen one in black); section with the depths of the chosen XY,
with V1 (solid) and with V_bar (dashed).

Mouse: hover a geophone G: rays from A to Y and from B to X, and the values;
hover a shot: its rays.
"""

import os
from datetime import datetime

import numpy as np
from matplotlib import colormaps
from matplotlib.cm import ScalarMappable
from matplotlib.colors import ListedColormap, Normalize
from matplotlib.lines import Line2D
from PyQt5 import QtWidgets

from ..utilities.grm import report
from ..utilities.grm import grm as grm_interpretation
from .intercept_window import (FORWARD_COLOR, HOVER_PIXELS, REVERSE_COLOR,
                               SECTION_TITLE, VELOCITY_CMAP,
                               InterceptTimesWindow)
from .plus_minus_window import (BOTH_COLOR, ROLE_COLORS, SOURCE_FILL,
                                SOURCE_NAMES, PlusMinusWindow, _segments,
                                marker_style)

# Curves of the XY values: light (XY = 0) to dark (largest XY), neither red
# nor blue (the shots); the chosen XY in black
XY_CMAP = "YlOrBr"
CHOSEN_COLOR = "0.05"
VBAR_COLOR = "#7d3c98"


def xy_colors(n):
    cmap = colormaps[XY_CMAP]
    return [cmap(v) for v in np.linspace(0.3, 0.95, max(n, 1))]


class GRMWindow(PlusMinusWindow):
    """GRM interpretation of one reciprocal pair (two layers)."""

    title = "Interpret: Time terms - GRM"
    dialog_title = "GRM: shots"
    layer_choices = (2,)
    # picks, coverage, velocity analysis, time-depths (the section after)
    row_weights = (1.4, 0.25, 0.85, 0.85)
    xy_choice = None                    # chosen XY (m), None: suggested

    def __init__(self, picks, dx=1., branches=None, parent=None,
                 picks_source=None):
        super().__init__(picks, dx, branches, parent, picks_source)
        # no twin axis here: velocity analysis and time-depths on their own
        self.ax_minus.remove()
        self.ax_minus = None
        self.ax_vel = self.middle_axes[1]
        self.ax_tg = self.middle_axes[2]
        # room for the titles of the five panels
        self.gs.update(hspace=0.3)

    def button_list(self):
        return (("Choose shots...", self.choose_pair),
                ("Update picks", self.update_picks),
                ("Draw hodochrone of A...", lambda: self.draw_pair_branch(0),
                 ROLE_COLORS["A"]),
                ("Draw hodochrone of B...", lambda: self.draw_pair_branch(1),
                 ROLE_COLORS["B"]),
                ("Edit hodochrone...", self.ask_edit),
                ("Save...", self.save))

    def extra_controls(self):
        self.complete_box = QtWidgets.QCheckBox(
            "Complete missing refracted\ntimes (offset shots, else\n"
            "straight line)")
        self.complete_box.setToolTip(
            "Unchecked: measured refracted picks of A and B only.\n"
            "Checked: missing refracted times of A (B) from the offset shot "
            "A' (B') minus delta\n(phantoming), else from the segment of A "
            "(B) extended.")
        self.complete_box.toggled.connect(self.set_complete)
        self.xy_box = QtWidgets.QComboBox()
        self.xy_box.setToolTip(
            "Distance XY between the geophone X (time of B) and Y (time of "
            "A).\nOptimum: straightest velocity analysis, most detailed "
            "time-depths.\nXY = 0 is the plus-minus method.")
        self.xy_box.currentIndexChanged.connect(self.set_xy)
        box = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QtWidgets.QLabel("XY:"))
        lay.addWidget(self.xy_box)
        return [self.complete_box, box]

    def _fill_term_box(self):
        """No interface choice: two layers only."""

    def _fill_xy_box(self):
        res = self.result
        self.xy_box.blockSignals(True)
        self.xy_box.clear()
        if res is not None:
            self.xy_box.addItem(f"suggested ({res.suggested:.2f} m)", None)
            for xy in res.xys:
                text = f"{xy:.2f} m"
                if xy == 0:
                    text += " (plus-minus)"
                if abs(xy - res.suggested) < 1e-9:
                    text += " - suggested"
                self.xy_box.addItem(text, float(xy))
            idx = 0
            if self.xy_choice is not None:
                idx = max(self.xy_box.findData(
                    float(res.at(self.xy_choice).xy)), 0)
            self.xy_box.setCurrentIndex(idx)
        self.xy_box.setEnabled(res is not None)
        self.xy_box.blockSignals(False)

    def set_xy(self, index):
        self.xy_choice = self.xy_box.itemData(index)
        self.redraw()

    def xy_result(self):
        """XYResult of the chosen XY, None if no result."""
        if self.result is None:
            return None
        return self.result.at(self.xy_choice)

    def compute(self):
        self.result = None
        self.missing = ""
        if self.pair is not None:
            ka, kb = self.pair_keys()
            ba, bb = self._branch(ka), self._branch(kb)
            short = [name for name, b in (("A", ba), ("B", bb))
                     if b is None or b.n_segments < 2]
            if short:
                self.missing = ("Draw the hodochrone"
                                f"{'s' if len(short) > 1 else ''} of "
                                f"{' and '.join(short)} (2 segments each)")
            else:
                def opt(role):
                    s = self.chosen.get(role)
                    return None if s is None else (s, self.picks[s])

                self.result = grm_interpretation(
                    ba, bb, self.picks[ka[0]], self.picks[kb[0]], self.tol,
                    self.complete, opt("A'"), opt("B'"), opt("C"))
        self._fill_xy_box()

# Drawing ---------------------------------------------------------------------

    def phantom_points(self):
        out = {}
        if self.result is None:
            return out
        for role, o in self.result.offsets.items():
            if not o.used:
                continue
            p = self.picks[o.shot]
            x = np.unique(o.used)
            i = [int(np.argmin(np.abs(p["rec_x"] - v))) for v in x]
            out[role[0]] = (x, p["t"][i] - o.delta)
        return out

    def draw_picks(self):
        super().draw_picks()
        if self.pair is not None and self.current is None:
            self.ax_data.set_title(
                "GRM - picks: " + ", ".join(f"{r} = shot {s+1}"
                                            for r, s in self.roles())
                + " (stars: shots)", fontsize="medium")

    def draw_coverage(self):
        """Where G has a time of A at Y and of B at X, for the chosen XY."""
        ax = self.ax_cov
        ax.tick_params(labelbottom=False)
        ax.set_ylim(-0.5, 0.5)
        ax.set_yticks([0])
        ax.set_yticklabels(["G"], fontsize="x-small")
        ax.grid(axis="x", alpha=0.3)
        r = self.xy_result()
        xy = "" if r is None else f", XY = {r.xy:.2f} m"
        ax.set_title(f"Coverage{xy}: G where Y is refracted from A (red), "
                     "X from B (blue), both (green)", fontsize="small")
        if r is None:
            return
        cov = r.coverage
        if cov.get("both"):
            ax.fill_between(cov["both"], -0.4, 0.4, color=BOTH_COLOR,
                            alpha=0.3, lw=0, zorder=1)
        for key, col, dy in (("A", FORWARD_COLOR, 0.2),
                             ("B", REVERSE_COLOR, -0.2)):
            if cov.get(key):
                ax.plot(cov[key], [dy] * 2, color=col, lw=3,
                        solid_capstyle="butt", zorder=2)
        val = r.valid
        for meas, mfc in ((True, "0.1"), (False, "white")):
            xs = [p.x for p in val if p.measured == meas]
            if xs:
                ax.plot(xs, [0] * len(xs), "o", ms=3, mfc=mfc, color="0.1",
                        zorder=3)
        if not val:
            ax.text(0.5, 0, "no G with times of A at Y and of B at X"
                    + ("" if self.complete else ": try 'Complete'"),
                    transform=ax.get_yaxis_transform(), ha="center",
                    va="center", fontsize="x-small", color="0.25", zorder=4)

    def draw_velocity_analysis(self):
        """t_V minus its line, one curve per XY, shifted upwards."""
        ax = self.ax_vel
        ax.clear()
        ax.tick_params(labelbottom=False)
        ax.grid(axis="x", alpha=0.3)
        ax.set_ylabel("XY (m)")
        res, chosen = self.result, self.xy_result()
        if res is None:
            ax.set_title("Velocity analysis t_V", fontsize="small")
            return
        curves = []
        for r in res.results:
            val = r.valid
            slope, icpt = r.fit_line
            if len(val) < 2 or not np.isfinite(slope):
                continue
            x = np.array([p.x for p in val])
            dev = (np.array([p.t_v for p in val]) - (slope * x + icpt)) * 1000
            curves.append((r, x, dev))
        if not curves:
            return
        # spacing from the RMS, not the largest deviation: one bad pick
        # would flatten every curve
        gap = max(3 * max(r.fit_rms for r, _, _ in curves) * 1000, 0.2)
        colors = xy_colors(len(res.results))
        ticks = []
        for i, (r, x, dev) in enumerate(curves):
            y0 = i * gap
            ticks.append((y0, f"{r.xy:g}"))
            ax.axhline(y0, color="0.85", lw=0.6, zorder=1)
            is_chosen = r is chosen
            col = CHOSEN_COLOR if is_chosen else \
                colors[res.results.index(r)]
            ax.plot(x, y0 + dev, "-", color=col, lw=2 if is_chosen else 1,
                    marker="o" if is_chosen else None, ms=3, zorder=3)
            text = f"rms {r.fit_rms*1000:.2f} ms"
            if abs(r.xy - res.suggested) < 1e-9:
                text += "  (suggested)"
            ax.annotate(text, (1, y0), xycoords=("axes fraction", "data"),
                        xytext=(-4, 2), textcoords="offset points",
                        ha="right", va="bottom", fontsize="xx-small",
                        color=col, fontweight="bold" if is_chosen else None)
        ax.set_yticks([t[0] for t in ticks])
        ax.set_yticklabels([t[1] for t in ticks], fontsize="x-small")
        ax.set_ylim(-gap, len(curves) * gap)
        ax.set_title(
            f"Velocity analysis: t_V minus its line per XY (curves {gap:.2g}"
            f" ms apart); straightest = optimum. V' = {chosen.velocity:.0f} "
            "m/s", fontsize="small")

    def draw_time_depths(self):
        ax = self.ax_tg
        ax.clear()
        ax.tick_params(labelbottom=False)
        ax.grid(alpha=0.3)
        ax.set_ylabel("t_G (ms)")
        ax.set_title("Time-depths t_G (light: small XY, dark: large, black: "
                     "chosen); optimum = most detail", fontsize="small")
        res, chosen = self.result, self.xy_result()
        if res is None:
            return
        colors = xy_colors(len(res.results))
        for r, col in zip(res.results, colors):
            val = r.valid
            if not val or r is chosen:
                continue
            ax.plot([p.x for p in val], [p.t_g * 1000 for p in val], "-",
                    color=col, lw=1, zorder=2)
        val = chosen.valid
        if val:
            x = np.array([p.x for p in val])
            tg = np.array([p.t_g for p in val]) * 1000
            src = np.array([p.source for p in val])
            ax.plot(x, tg, "-", color=CHOSEN_COLOR, lw=1.5, zorder=3)
            for s in SOURCE_FILL:
                m = src == s
                if m.any():
                    ax.plot(x[m], tg[m], zorder=4,
                            **marker_style(CHOSEN_COLOR, s))
        ax.invert_yaxis()                     # down like a depth
        handles = [Line2D([], [], color=CHOSEN_COLOR, lw=1.5, marker="o",
                          ms=4, label=f"XY = {chosen.xy:.2f} m (chosen)"),
                   Line2D([], [], color=colors[-1], lw=1,
                          label="other XY")]
        present = sorted({p.source for p in val} - {None},
                         key=list(SOURCE_FILL).index)
        if len(present) > 1:
            handles += [Line2D([], [], label=SOURCE_NAMES[s],
                               **marker_style("0.3", s)) for s in present]
        ax.legend(handles=handles, fontsize="x-small", loc="lower left")

    def draw_model(self):
        self.draw_coverage()
        self.draw_velocity_analysis()
        self.draw_time_depths()
        ax = self.ax_model
        ax.set_xlabel("x (m)")
        ax.set_ylabel("depth (m)")
        ax.set_title(SECTION_TITLE, fontsize="medium", pad=13)
        self.section = None
        self.ray_artists = []
        self.hover_geo = None
        if not self.shots:
            return
        res, r = self.result, self.xy_result()
        ext = None if r is None else r.extent
        if ext is None:
            self.fit_section(1.)
            text = self.missing if res is None else \
                "No G with refracted times from both shots: try completing " \
                "the missing times, or a smaller XY"
            ax.text(0.5, 0.5, text, transform=ax.transAxes, ha="center",
                    va="center", color="0.4")
            self.draw_surface(ax)
            self.cax.set_visible(False)
            return
        x_min, x_max = self.profile_extent()
        sec = res.section(r.xy, x_min, x_max)
        self.section = sec
        val = [p for p in r.valid if np.isfinite(p.depth)]
        deep = [p.depth for p in val] + [p.depth_vbar for p in val
                                         if np.isfinite(p.depth_vbar)]
        zmax = self.fit_section(max(max(deep) * 1.3, 1.))
        lo, hi = ext
        z = sec.interfaces[0]
        vels = (res.v1, r.velocity)
        norm = Normalize(min(vels), max(vels) + 1)
        cmap = ListedColormap(colormaps[VELOCITY_CMAP](
            np.linspace(0.15, 1., 256)))
        inside = (sec.x >= lo) & (sec.x <= hi)
        ax.fill_between(sec.x, 0, zmax, where=~inside, color="0.93", lw=0,
                        zorder=0)
        ax.fill_between(sec.x, 0, z, where=inside, color=cmap(norm(vels[0])),
                        lw=0, zorder=1)
        ax.fill_between(sec.x, z, zmax, where=inside,
                        color=cmap(norm(vels[1])), lw=0, zorder=1)
        for x0, x1 in _segments(sec.x, inside):
            m = (sec.x >= x0) & (sec.x <= x1)
            ax.plot(sec.x[m], z[m], color="0.15", lw=1.2, zorder=3)
        gx = np.array([p.x for p in val])
        src = np.array([p.source for p in val])
        for s in SOURCE_FILL:
            m = src == s
            if m.any():
                ax.plot(gx[m], np.array([p.depth for p in val])[m], zorder=4,
                        **marker_style("0.15", s))
        handles = [Line2D([], [], color="0.15", lw=1.2, marker="o", ms=4,
                          label=f"depth with V1 = {res.v1:.0f} m/s")]
        zb = np.array([p.depth_vbar for p in val])
        if np.isfinite(zb).any():
            ax.plot(gx, zb, "--", color=VBAR_COLOR, lw=1.2, zorder=4)
            handles.append(Line2D([], [], color=VBAR_COLOR, ls="--", lw=1.2,
                                  label=f"depth with V_bar = "
                                  f"{r.v_bar:.0f} m/s (from XY)"))
        ax.legend(handles=handles, fontsize="x-small", loc="lower right",
                  framealpha=0.85)
        xc = 0.5 * (lo + hi)
        zc = float(np.interp(xc, sec.x, z))
        box = {"boxstyle": "round,pad=0.2", "fc": "white", "ec": "0.5",
               "alpha": 0.85}
        dip = sec.dips[0]
        ax.text(xc, 0.5 * zc, f"V1 = {res.v1:.0f} m/s (direct waves)",
                ha="center", va="center", fontsize="small", bbox=box,
                zorder=6)
        ax.text(xc, 0.5 * (zc + zmax),
                f"V2 = V' = {r.velocity:.0f} m/s ("
                + ("velocity analysis" if r.from_fit else
                   "apparent velocities: no fit") + f", XY = {r.xy:.2f} m)"
                + (f"\ndip {dip:+.1f}°" if np.isfinite(dip) else ""),
                ha="center", va="center", fontsize="small", bbox=box,
                zorder=6)
        self.draw_surface(ax)
        self.cax.set_visible(True)
        sm = ScalarMappable(norm, cmap)
        sm.set_array([])
        self.fig.colorbar(sm, cax=self.cax, label="velocity (m/s)")

# Hover -----------------------------------------------------------------------

    def hovered_geophone(self, event):
        """Position G (chosen XY) under the mouse: section or panels."""
        r = self.xy_result()
        panels = (self.ax_model, self.ax_vel, self.ax_tg, self.ax_cov)
        if r is None or self.section is None or event.inaxes not in panels:
            return None
        best, dist = None, HOVER_PIXELS
        for p in r.valid:
            if event.inaxes is self.ax_model:
                px, py = self.ax_model.transData.transform((p.x, 0.))
                d = np.hypot(px - event.x, py - event.y)
            else:
                px, _ = self.ax_tg.transData.transform((p.x, 0.))
                d = abs(px - event.x)
            if d <= dist:
                best, dist = p, d
        return best

    def draw_rays(self, shot):
        InterceptTimesWindow.draw_rays(self, shot)

    def draw_triangle(self, p):
        """Rays from A to Y and from B to X of position G, and the values."""
        for a in self.ray_artists:
            a.remove()
        self.ray_artists = []
        res, r = self.result, self.xy_result()
        if self.section is None:
            return
        for b, x_rec, t in ((res.branch_a, p.x_y, p.t_ay),
                            (res.branch_b, p.x_x, p.t_bx)):
            col = self.colors[b.shot]
            self._ray(b.x_shot, x_rec, 1, col, lw=1.5, zorder=7)
            self.ray_artists += self.ax_model.plot(
                [x_rec], [0.], "v", ms=7, color=col, zorder=12,
                clip_on=False)
            self.ray_artists += self.ax_data.plot(
                [x_rec], [t], "o", ms=9, mfc="none", mec=col, mew=2,
                zorder=6)
        for name, x in (("X", p.x_x), ("Y", p.x_y)):
            self.ray_artists.append(self.ax_model.annotate(
                name, (x, 0.), xytext=(0, 6), textcoords="offset points",
                ha="center", va="bottom", fontsize="small",
                fontweight="bold", zorder=12, annotation_clip=False))
        for ax in (self.ax_vel, self.ax_tg, self.ax_data, self.ax_cov):
            self.ray_artists.append(ax.axvline(p.x, color="0.3", lw=0.8,
                                               ls="--", zorder=1))
        text = (f"G x = {p.x:.1f} m, XY = {r.xy:.2f} m\n"
                f"X {p.x_x:.1f} m, Y {p.x_y:.1f} m\n"
                f"t_AY {p.t_ay*1000:.2f} ms ({p.source_a})\n"
                f"t_BX {p.t_bx*1000:.2f} ms ({p.source_b})\n"
                f"T_AB {res.t_ab*1000:.2f} ms\n"
                f"t_V {p.t_v*1000:.2f} ms\nt_G {p.t_g*1000:.2f} ms\n"
                f"depth {p.depth:.2f} m (V1)")
        if np.isfinite(p.depth_vbar):
            text += f"\ndepth {p.depth_vbar:.2f} m (V_bar)"
        right = p.x > np.mean(self.ax_model.get_xlim())
        self.ray_artists.append(self.ax_model.annotate(
            text, (p.x, 0.), xytext=(-12 if right else 12, -12),
            textcoords="offset points", ha="right" if right else "left",
            va="top", fontsize="x-small", zorder=12,
            bbox={"boxstyle": "round,pad=0.3", "fc": "white", "ec": "0.4",
                  "alpha": 0.9}))

# Texts -----------------------------------------------------------------------

    def segments_text(self):
        return "direct wave, then the refraction"

    def update_status(self):
        if self.pair is None:
            text = "Choose the shots (button Choose shots...)."
            if self.message:
                text += "\n" + self.message
            self.status.setText(text)
        elif self.current is None and self.result is not None:
            text = ("Choose XY in the list: the optimum gives the straightest "
                    "velocity analysis and the most detailed time-depths "
                    f"(suggested: {self.result.suggested:.2f} m). Hover a "
                    "geophone: rays from A to Y and from B to X.")
            if self.message:
                text += "\n" + self.message
            self.status.setText(text)
        else:
            super().update_status()

    def update_summary(self):
        self.update_status()
        res, r = self.result, self.xy_result()
        if self.pair is None:
            self.summary.setPlainText("")
            return
        lines = ["GRM (2 LAYERS)", "", "SHOTS"]
        arrows = {"A": "→", "A'": "→", "B": "←", "B'": "←", "C": ""}
        for role, s in self.roles():
            lines.append(f" {role:2} shot {s+1} {arrows[role]} "
                         f"(x {self.picks[s]['x']:.1f} m)")
        for key, name in zip(self.pair_keys(), "AB"):
            b = self.branches.get(key)
            if b is None or b.n_segments < 2:
                lines.append(f" hodochrone of {name}: to draw (2 segments)")
        if res is None:
            self.summary.setPlainText("\n".join(lines))
            return
        lines += ["", f"V1 {res.v1:.0f} m/s (direct waves)"]
        if res.centre:
            c = res.centre
            lines.append(f" check C: {c['left']:.0f} (left), "
                         f"{c['right']:.0f} (right) m/s")
        ab, ba = res.t_ab_picks
        lines.append(f"T_AB {res.t_ab*1000:.2f} ms")
        if np.isfinite(ab) and np.isfinite(ba):
            lines.append(f" reciprocity error {abs(ab-ba)*1000:.2f} ms")
        elif not (np.isfinite(ab) or np.isfinite(ba)):
            lines.append(" segments extended (no pick)")
        lines.append(f"geophone spacing {res.step:.2f} m"
                     + (" (irregular)" if res.irregular else ""))
        lines += ["", "OPTIMUM XY",
                  f" suggested {res.suggested:.2f} m",
                  f" theory 2h tan(ic) {res.xy_theory:.2f} m",
                  "", " XY[m]   V'  rms[ms]  V_bar"]
        for q in res.results:
            mark = "*" if q is r else " "
            lines.append(f"{mark}{q.xy:5.2f} {q.velocity:5.0f} "
                         f"{q.fit_rms*1000:7.2f} {q.v_bar:6.0f}")
        lines += ["", f"CHOSEN XY {r.xy:.2f} m",
                  f" V' {r.velocity:.0f} m/s "
                  + ("(velocity analysis)" if r.from_fit else
                     "(no fit: apparent)")]
        val = [p for p in r.valid if np.isfinite(p.depth)]
        if val:
            z = np.array([p.depth for p in val])
            lines.append(f" {len(val)} G ({r.n_measured} measured)")
            lines.append(f" depth (V1) {z.min():.2f} to {z.max():.2f} m")
            zb = np.array([p.depth_vbar for p in val])
            if np.isfinite(r.v_bar):
                lines.append(f" V_bar {r.v_bar:.0f} m/s "
                             f"({100*(r.v_bar-res.v1)/res.v1:+.0f} % of V1)")
                lines.append(f" depth (V_bar) {np.nanmin(zb):.2f} to "
                             f"{np.nanmax(zb):.2f} m")
            if self.section is not None and np.isfinite(self.section.dips[0]):
                lines.append(f" dip {self.section.dips[0]:+.1f}°")
        else:
            lines.append(" no G with both times")
        lines += ["", "complete missing times: "
                  f"{'on' if self.complete else 'off'}"]
        self.summary.setPlainText("\n".join(lines))

# Output ----------------------------------------------------------------------

    def save(self, fname=None):
        if self.result is None:
            QtWidgets.QMessageBox.information(
                self, "GRM", "Nothing to save: draw the hodochrones of A and "
                "B first.")
            return None
        if fname is None:
            default = f"grm_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt"
            fname, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Save GRM interpretation",
                os.path.join(os.getcwd(), default), "Text files (*.txt)")
            if not fname:
                return None
        with open(fname, "w", encoding="utf-8") as fo:
            fo.write(report(self.result, self.xy_result().xy))
        self.fig.savefig(os.path.splitext(fname)[0] + ".png", dpi=150)
        self.message = f"Saved {fname} and the figure (.png)."
        self.update_status()
        return fname
