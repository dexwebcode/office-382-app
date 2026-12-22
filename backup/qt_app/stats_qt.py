# -*- coding: utf-8 -*-
"""
Панель статистики (Qt): разброс, гистограмма с нормальным распределением, Гантт.
Курсор с притяжением к ближайшей точке (как SnappingCursorWithMarkers из
fire_test_app): перекрестие рисуется блиттингом поверх кэша, подпись - номер
изделия и значения; щелчок по точке выбирает изделие. Выбранное - сплошное кольцо,
остальные изделия его партии - пунктирные.
"""

from datetime import datetime, timedelta

import numpy as np
import matplotlib
matplotlib.use("QtAgg")
import matplotlib.dates as mdates
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from PySide6.QtCore import Qt, QTimer, Signal, QPoint
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QFrame, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QComboBox,
                               QButtonGroup, QSizePolicy)

import tp_calc
from common import PANEL, TEXT, MUTED, RADIUS, POINT_COLORS

MODES = ["Разброс", "Гистограмма", "Этапы (Гантт)"]
PERIODS = {"Все": None, "Последние 600": ("n", 600), "Последние 200": ("n", 200),
           "Последние 50": ("n", 50), "Год": ("d", 365), "90 дней": ("d", 90),
           "30 дней": ("d", 30)}
GANTT_MAX = 60
AX_BG = "#333333"          # поле осей (тёмная тема, как get_main_color)


def set_date_axis(ax, xmin, xmax):
    """Деления по размаху (как в Tk-версии); если подписи не помещаются по ширине
    осей - реже (каждый 2-й, 3-й ... шаг), чтобы не наезжали друг на друга."""
    span = xmax - xmin
    try:
        width_px = ax.get_window_extent().width
    except Exception:
        width_px = 800
    room = max(2, int(width_px // 72))                 # ~72 px на подпись «01.04.25»

    def every(n_ticks):
        return max(1, int(-(-n_ticks // room)))        # округление вверх
    if span <= 21:
        step = 1 if span <= 10 else 2
        loc, fmt = mdates.DayLocator(interval=step * every(span / step)), "%d.%m"
    elif span <= 130:
        k = every(span / 15)
        loc = mdates.DayLocator(bymonthday=[1, 15]) if k == 1 else mdates.MonthLocator(interval=k // 2 or 1)
        fmt = "%d.%m.%y"
    elif span <= 550:
        loc, fmt = mdates.MonthLocator(interval=every(span / 30.4)), "%d.%m.%y"
    else:
        loc, fmt = mdates.MonthLocator(interval=3 * every(span / 91)), "%m.%Y"
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(mdates.DateFormatter(fmt))
    if span > 21:
        ax.xaxis.set_minor_locator(mdates.WeekdayLocator(byweekday=mdates.MO))


class SnapCursor:
    """Перекрестие, притянутое к ближайшей точке (нормировка по размаху осей)."""

    def __init__(self, panel, xs, ys, labels, ids):
        self.p, self.ax, self.canvas = panel, panel.ax, panel.canvas
        self.x, self.y = np.asarray(xs, float), np.asarray(ys, float)
        self.labels, self.ids = labels, ids
        self.sx = max(np.ptp(self.x), 1e-9)
        self.sy = max(np.ptp(self.y), 1e-9)
        # animated: линии не попадают в обычную отрисовку (и в кэш фона) - иначе
        # в кэше оставался старый крест и на экране было два курсора
        self.h = self.ax.axhline(color=TEXT, lw=1.2, zorder=6, visible=False, animated=True)
        self.v = self.ax.axvline(color=TEXT, lw=1.2, zorder=6, visible=False, animated=True)
        self.bg = None
        self.last = None
        c = self.canvas
        self.cids = [c.mpl_connect("draw_event", self._on_draw),
                     c.mpl_connect("motion_notify_event", self._move),
                     c.mpl_connect("axes_leave_event", lambda _e: self._hide()),
                     c.mpl_connect("button_press_event", self._click)]

    def disconnect(self):
        for cid in self.cids:
            self.canvas.mpl_disconnect(cid)

    def _on_draw(self, _e):
        try:
            self.bg = self.canvas.copy_from_bbox(self.canvas.figure.bbox)
        except Exception:
            self.bg = None
        if self.h.get_visible():                      # крест - поверх нового кадра
            self.ax.draw_artist(self.h)
            self.ax.draw_artist(self.v)

    def _blit(self):
        if self.bg is None:
            self.canvas.draw_idle()
            return
        self.canvas.restore_region(self.bg)
        if self.h.get_visible():
            self.ax.draw_artist(self.h)
            self.ax.draw_artist(self.v)
        self.canvas.blit(self.canvas.figure.bbox)

    def _toolbar_busy(self):
        mode = getattr(self.p.toolbar, "mode", "")
        return bool(getattr(mode, "value", mode))

    def _hide(self):
        self.last = None
        if self.h.get_visible():
            self.h.set_visible(False); self.v.set_visible(False)
            self._blit()
        self.p.info.setText(self.p.base_info)

    def _move(self, e):
        if not e.inaxes or self._toolbar_busy():
            self._hide()
            return
        d = np.hypot((self.x - e.xdata) / self.sx, (self.y - e.ydata) / self.sy)
        i = int(np.argmin(d))
        if d[i] > 0.08:
            self._hide()
            return
        if i == self.last:
            return
        self.last = i
        self.h.set_ydata([self.y[i]]); self.v.set_xdata([self.x[i]])
        self.h.set_visible(True); self.v.set_visible(True)
        self.p.info.setText(self.labels[i])
        self._blit()

    def _click(self, e):
        if not e.inaxes or self.last is None or self._toolbar_busy():
            return
        if e.button == 1:
            self.p.picked.emit(self.ids[self.last])
        elif e.button == 3:
            gui = getattr(e, "guiEvent", None)
            pos = gui.globalPosition().toPoint() if gui is not None else QCursor.pos()
            self.p.context.emit(self.ids[self.last], pos)


class StatsPanel(QFrame):
    picked = Signal(int)
    context = Signal(int, QPoint)            # ПКМ по точке - меню изделия, как на плитке

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setProperty("card", True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.items, self.cursor = [], None
        self._ring = self._mates = None
        self.base_info = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(RADIUS, 8, RADIUS, 6)
        lay.setSpacing(2)
        bar = QHBoxLayout()
        self.mode_grp = QButtonGroup(self)
        seg = QFrame(); seg.setObjectName("seg")
        seg.setStyleSheet("QFrame#seg { background: #4A4A4A; border-radius: 8px; }")
        sl = QHBoxLayout(seg); sl.setContentsMargins(3, 3, 3, 3); sl.setSpacing(3)
        for k, m in enumerate(MODES):
            b = QPushButton(m); b.setCheckable(True); b.setProperty("seg", True)
            b.setChecked(k == 0)
            self.mode_grp.addButton(b, k)
            sl.addWidget(b)
        self.mode_grp.idClicked.connect(lambda _i: self.redraw())
        bar.addWidget(seg)
        self.x_lab = QLabel("Ось X"); self.x_var = QComboBox(); self.x_var.setMinimumWidth(170)
        self.y_lab = QLabel("Ось Y"); self.y_var = QComboBox(); self.y_var.setMinimumWidth(230)
        for w in (self.x_lab, self.x_var, self.y_lab, self.y_var):
            bar.addSpacing(10 if isinstance(w, QLabel) else 0)
            bar.addWidget(w)
        self.x_var.activated.connect(lambda _i: self.redraw())
        self.y_var.activated.connect(lambda _i: self.redraw())
        bar.addStretch(1)
        bar.addWidget(QLabel("Показ"))
        self.period = QComboBox(); self.period.addItems(list(PERIODS))
        self.period.setCurrentText(app.db.get_setting("chart_period", "Все") or "Все")
        self.period.activated.connect(self._on_period)
        bar.addWidget(self.period)
        lay.addLayout(bar)
        self.info = QLabel("")
        self.info.setStyleSheet(f"color: {TEXT}; padding-left: 4px;")
        self.info.setFixedHeight(self.info.sizeHint().height() + 4)
        lay.addWidget(self.info)

        self.fig = Figure(facecolor=PANEL)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setStyleSheet(f"background: {PANEL};")
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay.addWidget(self.canvas, 1)
        self.toolbar = NavigationToolbar2QT(self.canvas, self, coordinates=False)
        self.toolbar.setStyleSheet(f"QToolBar {{ background: {PANEL}; border: none; }}"
                                   "QToolButton { border-radius: 6px; padding: 3px; }"
                                   "QToolButton:hover, QToolButton:checked { background: #B0C4DE; }")
        lay.addWidget(self.toolbar)
        self._resize_job = QTimer(self, singleShot=True, interval=120)
        self._resize_job.timeout.connect(self._relayout)

    def mode(self):
        return MODES[self.mode_grp.checkedId()]

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._resize_job.start()

    def _relayout(self):
        try:
            self.fig.tight_layout()
            self._date_ticks()
        except Exception:
            pass
        self.canvas.draw_idle()

    def _date_ticks(self):
        """Деления оси дат - по ширине осей после раскладки."""
        if getattr(self, "_xrange", None):
            set_date_axis(self.ax, *self._xrange)
            self.fig.tight_layout()

    # -------------------------------------------------------------- данные
    def set_items(self, items, fields):
        self.items = items
        dates = [f["name"] for f in fields if f["data_type"] in ("дата", "дата-время")] or ["-"]
        nums = [f["name"] for f in fields if f["data_type"] == "число"] or ["-"]
        self.filled = {n: sum(self._valid(n, self._num(v.get(n))) is not None
                              for _i, v, _p in items) for n in nums}
        nums.sort(key=lambda n: self.filled[n] == 0)
        x_cur, y_cur = self.x_var.currentText(), self.y_var.currentText()
        type_id = items[0][0]["type_id"] if items else None
        changed = type_id != getattr(self, "_type_id", None)
        self._type_id = type_id
        self.x_var.blockSignals(True); self.y_var.blockSignals(True)
        # ось X - даты и числовые графы (напр. недовес от времени отверждения)
        self._date_fields = set(dates)
        xs_opts = dates + [n for n in nums if n != "-"]
        self.x_var.clear(); self.x_var.addItems(xs_opts)
        self.x_var.insertSeparator(len(dates))
        self.y_var.clear(); self.y_var.addItems(nums)
        if x_cur in xs_opts:
            self.x_var.setCurrentText(x_cur)
        elif "Дата заливки" in dates:
            self.x_var.setCurrentText("Дата заливки")
        if changed or y_cur not in nums or not self.filled.get(y_cur):
            y_cur = "Масса топлива" if self.filled.get("Масса топлива") else \
                max(nums, key=lambda n: self.filled.get(n, 0))
        self.y_var.setCurrentText(y_cur)
        self.x_var.blockSignals(False); self.y_var.blockSignals(False)
        self.redraw()

    def replace_item(self, row):
        for k, old in enumerate(self.items):
            if old[0]["id"] == row[0]["id"]:
                self.items[k] = row
                return

    @staticmethod
    def _status_of(label):
        return label.rsplit("[", 1)[-1].rstrip("]") if "[" in label else ""

    @staticmethod
    def _valid(name, y):
        if y is not None and "масс" in name.lower() and y <= 0:
            return None
        return y

    @staticmethod
    def _num(v):
        try:
            return float(str(v).replace(",", "."))
        except (TypeError, ValueError):
            return None

    def _on_period(self, _i):
        self.app.db.set_setting("chart_period", self.period.currentText())
        self.redraw()

    def _item_date(self, row):
        it, vals, p = row
        d = tp_calc.parse_dt(vals.get("Дата заливки"))
        if d is None and it["parent_id"]:
            d = tp_calc.parse_dt(self.app.db.values(it["parent_id"]).get("Дата заливки"))
        return d or (p.tp_start if p else None) or datetime.min

    def shown(self):
        rule = PERIODS.get(self.period.currentText())
        if not rule:
            return self.items
        rows = sorted(self.items, key=self._item_date)
        kind, n = rule
        if kind == "n":
            return rows[-n:]
        border = datetime.now() - timedelta(days=n)
        return [r for r in rows if self._item_date(r) >= border]

    # ------------------------------------------------------------ рисование
    def _style(self):
        ax = self.ax
        ax.set_facecolor(AX_BG)
        for s in ax.spines.values():
            s.set_color("#8A8A8A")
        ax.tick_params(colors=TEXT, which="both", labelsize=9)
        ax.xaxis.label.set_color(TEXT)
        ax.yaxis.label.set_color(TEXT)
        ax.grid(alpha=0.3)

    def _show_axes(self, mode):
        self.x_lab.setVisible(mode == MODES[0]); self.x_var.setVisible(mode == MODES[0])
        self.y_lab.setVisible(mode in MODES[:2]); self.y_var.setVisible(mode in MODES[:2])
        self.y_lab.setText("Ось Y" if mode == MODES[0] else "Параметр")

    def redraw(self):
        mode = self.mode()
        self._show_axes(mode)
        if self.cursor is not None:
            self.cursor.disconnect()
            self.cursor = None
        self._ring = self._mates = None
        self.ax.clear()
        self._xrange = None
        self.base_info = ""
        if mode == MODES[0]:
            self._scatter()
        elif mode == MODES[1]:
            self._hist()
        else:
            self._gantt()
        self._style()
        self.info.setText(self.base_info)
        try:
            self.fig.tight_layout()
            self._date_ticks()
        except Exception:
            pass
        self.canvas.draw_idle()

    def _scatter(self):
        xs, ys, colors, labels, ids = [], [], [], [], []
        xv, yv = self.x_var.currentText(), self.y_var.currentText()
        rows = self.shown()
        is_date = xv in getattr(self, "_date_fields", {"Дата заливки"})
        for it, vals, plan in rows:
            if is_date:
                x = tp_calc.parse_dt(vals.get(xv))
                if x is None and xv == "Дата заливки":
                    x = self._item_date((it, vals, plan))
                    x = None if x == datetime.min else x
            else:
                x = self._valid(xv, self._num(vals.get(xv)))
            y = self._valid(yv, self._num(vals.get(yv)))
            if x is None or y is None:
                continue
            xs.append(mdates.date2num(x) if is_date else x); ys.append(y)
            colors.append(POINT_COLORS.get(it["status"], "#4BACC6"))
            xt = tp_calc.fmt_dt(x) if is_date else f"{xv} = {x:g}"
            labels.append(f"{it['number']}  {xt}  {yv} = {y:g}  [{it['status']}]")
            ids.append(it["id"])
        if not xs:
            self.ax.text(0.5, 0.5, f"В графе «{yv}» нет значений за выбранный период.\n"
                         "Внесите их в таблице внизу или выберите другую ось Y.",
                         ha="center", va="center", transform=self.ax.transAxes, color=TEXT)
            return
        order = np.argsort(xs)
        xs, ys = np.array(xs)[order], np.array(ys)[order]
        colors = [colors[i] for i in order]
        labels = [labels[i] for i in order]
        ids = [ids[i] for i in order]
        self.ax.scatter(xs, ys, c=colors, edgecolors="k", linewidths=0.6, s=46, zorder=3)
        present = [st for st in POINT_COLORS if st in {self._status_of(lb) for lb in labels}]
        if present:
            handles = [Line2D([], [], ls="none", marker="o", markersize=7,
                              markerfacecolor=POINT_COLORS[st], markeredgecolor="k", label=st)
                       for st in present]
            leg = self.ax.legend(handles=handles, loc="best", fontsize=8, framealpha=0.85)
            leg.set_zorder(7)
        self._pts = {i: (x, y) for i, x, y in zip(ids, xs, ys)}
        self._batch_of = {it["id"]: it["batch_id"] for it, _v, _p in rows}
        self._mates = self.ax.scatter([], [], s=170, facecolors="none", edgecolors="red",
                                      linewidths=1.4, linestyle=(0, (2, 2)), zorder=4)
        self._ring = self.ax.scatter([], [], s=170, facecolors="none", edgecolors="red",
                                     linewidths=2, zorder=5)
        self._move_ring(self.app.selected_id)
        if is_date:
            self._xrange = (min(xs), max(xs))
            set_date_axis(self.ax, *self._xrange)
        self.ax.set_xlabel(xv)
        self.ax.set_ylabel(yv)
        px = max(np.ptp(xs) * 0.04, 1.0 if is_date else abs(xs.mean()) * 0.01 + 1e-9)
        py = max(np.ptp(ys) * 0.08, abs(ys.mean()) * 0.01 + 1e-9)
        self.ax.set_xlim(xs.min() - px, xs.max() + px)
        self.ax.set_ylim(ys.min() - py, ys.max() + py)
        if len(xs) > 1:
            self.cursor = SnapCursor(self, xs, ys, labels, ids)

    def _move_ring(self, item_id):
        pts = getattr(self, "_pts", {})
        p = pts.get(item_id)
        self._ring.set_offsets([p] if p else np.empty((0, 2)))
        b = self._batch_of.get(item_id)
        mates = [pts[i] for i, bb in self._batch_of.items()
                 if b is not None and bb == b and i != item_id and i in pts]
        self._mates.set_offsets(mates if mates else np.empty((0, 2)))

    def highlight(self, item_id):
        if self._ring is None or self._ring.axes is None:
            self.redraw()
            return
        self._move_ring(item_id)
        self.canvas.draw_idle()

    def _hist(self):
        yv = self.y_var.currentText()
        ys = [self._valid(yv, self._num(v.get(yv))) for _i, v, _p in self.shown()]
        ys = np.array([y for y in ys if y is not None])
        if len(ys) < 2:
            self.ax.text(0.5, 0.5, "Мало данных", ha="center", transform=self.ax.transAxes, color=TEXT)
            return
        mu, sd = ys.mean(), ys.std(ddof=1)
        bins = max(5, int(np.sqrt(len(ys))) + 1)
        self.ax.hist(ys, bins=bins, density=True, color="#8EA9DB", edgecolor="k", alpha=0.85)
        if sd > 0:
            grid = np.linspace(ys.min() - sd, ys.max() + sd, 200)
            self.ax.plot(grid, np.exp(-0.5 * ((grid - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi)),
                         color="#E04040", lw=2)
            for k in (-1, 1):
                self.ax.axvline(mu + k * sd, color="#E04040", ls="--", lw=1)
        self.ax.axvline(mu, color="#E04040", lw=1)
        self.ax.set_xlabel(yv)
        self.ax.set_ylabel("Плотность")
        self.base_info = (f"N = {len(ys)}   среднее = {mu:.2f}   СКО = {sd:.2f}   "
                          f"мин = {ys.min():g}   макс = {ys.max():g}")

    def _gantt(self):
        rows = sorted([(it, v, p) for it, v, p in self.shown() if p is not None],
                      key=lambda r: (r[2].tp_start, r[0]["number"]))
        # строк не больше, чем помещается по высоте (~13 px на строку), и не больше 60
        fit = max(8, min(GANTT_MAX, int(self.canvas.height() / 13)))
        cut = len(rows) > fit
        rows = rows[-fit:]
        if not rows:
            self.ax.text(0.5, 0.5, "Нет партий с началом ТП", ha="center",
                         transform=self.ax.transAxes, color=TEXT)
            return
        db = self.app.db
        now = mdates.date2num(datetime.now())
        xs_all = []
        for y, (it, vals, p) in enumerate(rows):
            d0 = tp_calc.parse_dt(it["tp_start"]) or p.tp_start
            d1 = tp_calc.parse_dt(it["cure_start"]) or p.cure_start
            d2 = tp_calc.parse_dt(it["cure_end"]) or p.cure_end
            t0, t1, t2 = (mdates.date2num(d) for d in (d0, d1, d2))
            xs_all += [t0, t2]
            limit = max(150.0, float(db.batch(it["batch_id"])["cure_hours"] or 150))
            extended = (d2 - d1).total_seconds() / 3600 > limit + 0.05
            self.ax.barh(y, t1 - t0, left=t0, color="#F4B183", edgecolor="k", lw=0.4)
            self.ax.barh(y, t2 - t1, left=t1, color="#E06666" if extended else "#9DC3E6",
                         edgecolor="k", lw=0.4)
            for name, mark in (("Дата сборки", "s"), ("Дата отгрузки", "^"), ("Дата испытания", "*")):
                d = tp_calc.parse_dt(vals.get(name))
                if d:
                    self.ax.plot(mdates.date2num(d), y, mark, color=TEXT, ms=7)
            if it["parent_id"]:
                parent = db.item(it["parent_id"])
                self.ax.annotate(f"← {parent['number']}", (t2, y), xytext=(4, 0), color=TEXT,
                                 textcoords="offset points", va="center", fontsize=7)
        self.ax.axvline(now, color="red", lw=1)
        self.ax.set_yticks(range(len(rows)))
        self.ax.set_yticklabels([r[0]["number"] for r in rows], fontsize=7)
        self.ax.invert_yaxis()
        self._xrange = (min(xs_all + [now]), max(xs_all + [now]))
        set_date_axis(self.ax, *self._xrange)
        self.base_info = (("Показаны последние %d. " % fit if cut else "") +
                          "ТП - оранжевый, отверждение - голубой (красный - удлинено),"
                          " ■ сборка ▲ отгрузка ★ испытание")
