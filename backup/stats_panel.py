# -*- coding: utf-8 -*-
"""
Панель статистики: разброс точек, гистограмма с нормальным распределением,
диаграмма этапов (Гантт). Курсор с притяжением к точке - из fire_test_app
(SnappingCursorWithMarkers), подпись показывает номер изделия.
"""

from datetime import datetime, timedelta

import tkinter as tk

import customtkinter
import ui_scale
import numpy as np
import matplotlib.dates as mdates
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

import tp_calc
from files_to_ui import add_functions_to_ui as ui
from files_to_ui.snapping_cursor_with_markers import SnappingCursorWithMarkers

MODES = ["Разброс", "Гистограмма", "Этапы (Гантт)"]
# период показа на графике: по умолчанию всё, можно последние N изделий или дни
PERIODS = {"Все": None, "Последние 600": ("n", 600), "Последние 200": ("n", 200),
           "Последние 50": ("n", 50), "Год": ("d", 365), "90 дней": ("d", 90),
           "30 дней": ("d", 30)}
GANTT_MAX = 60
# точки - насыщенные различимые цвета (плитки остаются светлыми, как в книге)
POINT_COLORS = {"План": "#A6A6A6", "В работе": "#BF9000", "Отверждение": "#5BC0BE",
                "В наличии": "#F2C14E", "Идёт на Лунь": "#2F75D0",
                "Успешно отработал": "#2E9E44", "Тест": "#E8743B", "Брак": "#8C8C8C",
                "Разделено": "#8E5CC6", "Авария": "#D62728", "Утилизирован": "#8C5A2B",
                "Использован": "#17BECF", "Отгружено": "#2CA7A0",
                "Стенд — успешно": "#2E9E44", "ЛИ — успешно": "#9ACD32",
                "Стенд — нештатно": "#FF6F91", "ЛИ — детонация": "#B2182B"}          # больше полос на Ганте не читается


def set_date_axis(ax, xmin, xmax):
    """
    Деления оси времени по размаху:
      до 3 недель - каждый день / через день; до ~4 месяцев - 1-е и 15-е число
      (начало, середина, начало следующего месяца); до 1,5 лет - начало месяца;
      дальше - начало квартала.
    """
    span = xmax - xmin                                  # в днях (date2num)
    if span <= 21:
        loc, fmt = mdates.DayLocator(interval=1 if span <= 10 else 2), "%d.%m"
    elif span <= 130:
        loc, fmt = mdates.DayLocator(bymonthday=[1, 15]), "%d.%m.%y"
    elif span <= 550:
        loc, fmt = mdates.MonthLocator(), "%d.%m.%y"
    else:
        loc, fmt = mdates.MonthLocator(bymonth=[1, 4, 7, 10]), "%m.%Y"
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(mdates.DateFormatter(fmt))
    for label in ax.get_xticklabels():
        label.set_rotation(0)
    if span > 21:                                        # мелкие деления - по неделям
        ax.xaxis.set_minor_locator(mdates.WeekdayLocator(byweekday=mdates.MO))


class ItemCursor(SnappingCursorWithMarkers):
    """Курсор, который подписывает точку номером изделия и её значениями."""

    def __init__(self, *a, labels=None, on_pick=None, **kw):
        super().__init__(*a, markers_enabled=False, **kw)
        self.labels = labels or []
        self.on_pick = on_pick
        self.canvas.mpl_connect("button_press_event", self._click)

    def set_add_init_data_to_nearest_sc(self):
        # нормировка по диапазону обеих осей: даты (~20000) и массы (~2000)
        # иначе притягивает только по одной оси
        x, y = np.asarray(self.x, float), np.asarray(self.y, float)
        self._sx = max(np.ptp(x), 1e-9)
        self._sy = max(np.ptp(y), 1e-9)
        self.mapa = self._sx and (self._sx / self._sy)
        self.y_mapped = y * self.mapa
        self.xy = np.vstack((x, self.y_mapped)).T
        self.max_norma = 0.08 * np.hypot(self._sx, self._sx)

    def on_mouse_move_nearest(self, event):
        super().on_mouse_move_nearest(event)
        i = self._last_index
        if i is not None and i < len(self.labels):
            self.str_var_plot.set(self.labels[i])

    def _click(self, event):
        if event.inaxes and self._last_index is not None and self.on_pick:
            self.on_pick(self._last_index)


class StatsPanel(customtkinter.CTkFrame):

    def __init__(self, master, app, **kw):
        super().__init__(master, **kw)
        self.app = app
        self.items = []                # [(item_row, values dict, plan)]
        self.cursor = None

        bar = customtkinter.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=6, pady=(6, 0))
        self.mode = customtkinter.CTkSegmentedButton(bar, values=MODES,
                                                     command=lambda _v: self.redraw())
        self.mode.set(MODES[0])
        self.mode.pack(side="left")
        self.x_lab = customtkinter.CTkLabel(bar, text="Ось X")
        self.x_lab.pack(side="left", padx=(16, 6))
        self.x_var = customtkinter.CTkOptionMenu(bar, values=["-"], width=160,
                                                 command=lambda _v: self.redraw())
        self.x_var.pack(side="left")
        self._axis_widgets = None
        self.y_lab = customtkinter.CTkLabel(bar, text="Ось Y")
        self.y_lab.pack(side="left", padx=(16, 6))
        self.y_var = customtkinter.CTkOptionMenu(bar, values=["-"], width=210,
                                                 command=lambda _v: self.redraw())
        self.y_var.pack(side="left")
        self.period = customtkinter.CTkOptionMenu(bar, values=list(PERIODS), width=130,
                                                  command=self._on_period)
        self.period.set(app.db.get_setting("chart_period", "Все") or "Все")
        self.period.pack(side="right", padx=(6, 4))
        customtkinter.CTkLabel(bar, text="Показ").pack(side="right")
        self.info = customtkinter.StringVar()
        # подпись курсора / статистика - отдельной строкой под переключателями
        customtkinter.CTkLabel(self, textvariable=self.info, anchor="w", height=20).pack(
            fill="x", padx=12, pady=(2, 0))

        import ui_scale
        self.fig = Figure(figsize=(6, 3), dpi=int(100 * ui_scale.K))
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        tb_frame = customtkinter.CTkFrame(self, fg_color="transparent", height=30)
        tb_frame.pack(side="bottom", fill="x", padx=ui_scale.px(10), pady=(0, ui_scale.px(8)))
        self.toolbar = NavigationToolbar2Tk(self.canvas, tb_frame, pack_toolbar=False)
        # как в fire_test_app: штатный фон тулбара светлый - красим всё дерево
        # цветом панели, метку координат убираем (координаты пишет курсор)
        bg = self._apply_appearance_mode(self.cget("fg_color"))
        self.toolbar.config(background=bg)
        for child in self.toolbar.winfo_children():
            for key, value in (("background", bg), ("activebackground", "lightsteelblue"),
                               ("highlightbackground", bg), ("highlightthickness", 0),
                               ("selectcolor", "lightsteelblue"), ("relief", "flat"),
                               ("offrelief", "flat"), ("bd", 0),
                               ("foreground", ui.AdditionalFunctions.get_text_theme_color(self))):
                try:
                    child.config(**{key: value})
                except tk.TclError:
                    pass
            # значки matplotlib подбирает светлые/тёмные по фону кнопки -
            # после перекраски пересоздаём их, иначе чёрные значки на тёмном фоне
            if getattr(child, "_image_file", None):
                # размер значка matplotlib берёт из «18p» -> на время подменяем
                # tk scaling, чтобы значки масштабировались вместе с интерфейсом
                old = float(self.tk.call("tk", "scaling"))
                try:
                    self.tk.call("tk", "scaling", old * ui_scale.K)
                    self.toolbar._set_image_for_button(child)
                except Exception:
                    pass
                finally:
                    self.tk.call("tk", "scaling", old)
        self.toolbar.update()
        message = getattr(self.toolbar, "_message_label", None)
        if message is not None:
            message.pack_forget()
        self.toolbar.pack(side="left", padx=4)
        # отступ не меньше радиуса скругления - иначе квадратный холст закрывает углы
        r = ui_scale.px(10)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=r, pady=(r, 0))
        # после смены размера (окно, разделители) пересчитать поля графика - как при выборе точки
        self._resize_job = None
        self.canvas.get_tk_widget().bind("<Configure>", self._on_resize, add="+")

    def _on_resize(self, _event=None):
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(120, self._relayout)

    def _relayout(self):
        self._resize_job = None
        try:
            self.fig.tight_layout()
        except Exception:
            pass
        self.canvas.draw_idle()

    # -------------------------------------------------------------- данные
    def set_items(self, items, fields):
        """items: [(item_row, values, plan)], fields: строки type_field."""
        self.items = items
        dates = [f["name"] for f in fields if f["data_type"] in ("дата", "дата-время")]
        nums = [f["name"] for f in fields if f["data_type"] == "число"]
        # сколько значений есть в каждой числовой графе: пустые - в конец списка
        self.filled = {n: sum(self._valid(n, self._num(v.get(n))) is not None
                              for _i, v, _p in items) for n in nums}
        nums.sort(key=lambda n: self.filled[n] == 0)
        dates = dates or ["-"]
        nums = nums or ["-"]
        if self.x_var.get() not in dates:
            self.x_var.set("Дата заливки" if "Дата заливки" in dates else dates[0])
        type_id = items[0][0]["type_id"] if items else None
        changed = type_id != getattr(self, "_type_id", None)
        self._type_id = type_id
        if changed or self.y_var.get() not in nums or not self.filled.get(self.y_var.get()):
            if self.filled.get("Масса топлива"):
                self.y_var.set("Масса топлива")
            else:                                     # напр. у Гаприи массы нет
                self.y_var.set(max(nums, key=lambda n: self.filled.get(n, 0)))
        self.x_var.configure(values=dates)
        self.y_var.configure(values=nums)
        self.redraw()

    @staticmethod
    def _status_of(label):
        return label.rsplit("[", 1)[-1].rstrip("]") if "[" in label else ""

    @staticmethod
    def _valid(name, y):
        """Масса <= 0 - это «нет данных» (в книге Паркера встречается -1005),
        в статистику и на график не идёт."""
        if y is not None and "масс" in name.lower() and y <= 0:
            return None
        return y

    @staticmethod
    def _num(v):
        try:
            return float(str(v).replace(",", "."))
        except (TypeError, ValueError):
            return None

    # ------------------------------------------------------------ рисование
    def _style(self):
        # фон фигуры = цвет скруглённой панели: углы панели видны, график и
        # тулбар выглядят одной карточкой; поле осей - чуть темнее/светлее
        panel = self._apply_appearance_mode(self.cget("fg_color"))
        r, g, b = (v // 257 for v in self.winfo_rgb(panel))       # 'gray86' -> '#dbdbdb'
        panel = f"#{r:02x}{g:02x}{b:02x}"
        self.fig.set_facecolor(panel)
        self.canvas.get_tk_widget().configure(bg=panel)
        self.ax.set_facecolor(ui.AdditionalFunctions.get_main_color(self))
        ui.AdditionalFunctions.change_ticks(self, self.ax, 2)
        self.ax.grid(alpha=0.3)

    def _show_axes(self, mode):
        """Разброс - обе оси, гистограмма - только параметр, Гантт - без выбора."""
        for w in (self.x_lab, self.x_var, self.y_lab, self.y_var):
            w.pack_forget()
        if mode == MODES[0]:
            self.x_lab.pack(side="left", padx=(16, 6)); self.x_var.pack(side="left")
        if mode in MODES[:2]:
            self.y_lab.configure(text="Ось Y" if mode == MODES[0] else "Параметр")
            self.y_lab.pack(side="left", padx=(16, 6)); self.y_var.pack(side="left")

    def _on_period(self, value):
        self.app.db.set_setting("chart_period", value)
        self.redraw()

    def _item_date(self, row):
        """Дата изделия: своя дата заливки, иначе родителя (Лунь из Подельника),
        иначе начало ТП партии."""
        it, vals, p = row
        d = tp_calc.parse_dt(vals.get("Дата заливки"))
        if d is None and it["parent_id"]:
            d = tp_calc.parse_dt(self.app.db.values(it["parent_id"]).get("Дата заливки"))
        return d or (p.tp_start if p else None) or datetime.min

    def shown(self):
        """Изделия выбранного периода (последние N по дате заливки или за N дней)."""
        rule = PERIODS.get(self.period.get())
        if not rule:
            return self.items
        rows = sorted(self.items, key=self._item_date)
        kind, n = rule
        if kind == "n":
            return rows[-n:]
        border = datetime.now() - timedelta(days=n)
        return [r for r in rows if self._item_date(r) >= border]

    def redraw(self):
        self._show_axes(self.mode.get())
        if self.cursor is not None:
            self.cursor.disconnect()
            self.cursor = None
        self.ax.clear()
        self.info.set("")
        mode = self.mode.get()
        if mode == MODES[0]:
            self._scatter()
        elif mode == MODES[1]:
            self._hist()
        else:
            self._gantt()
        self._style()
        self.fig.tight_layout()
        self.canvas.draw()

    def _scatter(self):
        xs, ys, colors, labels, ids = [], [], [], [], []
        for it, vals, _plan in self.shown():
            x = tp_calc.parse_dt(vals.get(self.x_var.get()))
            if x is None and self.x_var.get() == "Дата заливки":
                x = self._item_date((it, vals, _plan))      # родитель / начало ТП / создание
                x = None if x == datetime.min else x
            y = self._valid(self.y_var.get(), self._num(vals.get(self.y_var.get())))
            if x is None or y is None:
                continue
            xs.append(mdates.date2num(x)); ys.append(y)
            colors.append(POINT_COLORS.get(it["status"], "#4BACC6"))
            labels.append(f"{it['number']}  {tp_calc.fmt_dt(x)}  "
                          f"{self.y_var.get()} = {y:g}  [{it['status']}]")
            ids.append(it["id"])
        if not xs:
            self.ax.text(0.5, 0.5, f"В графе «{self.y_var.get()}» нет значений за выбранный период.\n"
                         "Внесите их в таблице внизу или выберите другую ось Y.",
                         ha="center", va="center", transform=self.ax.transAxes,
                         color=ui.AdditionalFunctions.get_text_theme_color(self))
            return
        order = np.argsort(xs)
        xs, ys = np.array(xs)[order], np.array(ys)[order]
        colors = [colors[i] for i in order]
        labels = [labels[i] for i in order]
        ids = [ids[i] for i in order]
        line, = self.ax.plot(xs, ys, ls="none")          # носитель данных для курсора
        self.ax.scatter(xs, ys, c=colors, edgecolors="k", linewidths=0.6, s=46, zorder=3)
        from matplotlib.lines import Line2D
        present = [st for st in POINT_COLORS if st in {self._status_of(l) for l in labels}]
        if present:
            handles = [Line2D([], [], ls="none", marker="o", markersize=7,
                              markerfacecolor=POINT_COLORS[st], markeredgecolor="k", label=st)
                       for st in present]
            leg = self.ax.legend(handles=handles, loc="best", fontsize=8, framealpha=0.85)
            leg.set_zorder(6)
        self._pts = {i: (x, y) for i, x, y in zip(ids, xs, ys)}
        self._batch_of = {it["id"]: it["batch_id"] for it, _v, _p in self.shown()}
        # остальные изделия партии - пунктирные кольца, выбранное - сплошное
        self._mates = self.ax.scatter([], [], s=160, facecolors="none", edgecolors="red",
                                      linewidths=1.4, linestyle=(0, (2, 2)), zorder=4)
        self._ring = self.ax.scatter([], [], s=160, facecolors="none",
                                     edgecolors="red", linewidths=2, zorder=5)
        self._move_ring(self.app.selected_item_id)
        lo, hi = min(xs), max(xs)
        set_date_axis(self.ax, lo, hi)
        self.ax.set_xlabel(self.x_var.get())
        self.ax.set_ylabel(self.y_var.get())
        if len(xs) > 1:
            self._attach_cursor(line, labels, ids)
        # линии перекрестия создаются в 0 и растягивают оси до 1970 г. - фиксируем
        px = max(np.ptp(xs) * 0.04, 1.0)
        py = max(np.ptp(ys) * 0.08, abs(ys.mean()) * 0.01 + 1e-9)
        self.ax.set_xlim(xs.min() - px, xs.max() + px)
        self.ax.set_ylim(ys.min() - py, ys.max() + py)

    def _move_ring(self, item_id):
        pts = getattr(self, "_pts", {})
        p = pts.get(item_id)
        self._ring.set_offsets([p] if p else np.empty((0, 2)))
        b = self._batch_of.get(item_id)
        mates = [pts[i] for i, bb in self._batch_of.items()
                 if b is not None and bb == b and i != item_id and i in pts]
        self._mates.set_offsets(mates if mates else np.empty((0, 2)))

    def highlight(self, item_id):
        """Перенести красное кольцо на изделие без перестроения графика."""
        if getattr(self, "_ring", None) is None or self._ring.axes is None:
            self.redraw()                       # гистограмма / Гантт - перестроить
            return
        self._move_ring(item_id)
        self.canvas.draw_idle()

    def _attach_cursor(self, line, labels, ids):
        self.cursor = ItemCursor(self, self.ax, self.canvas, self.info, line,
                                 snap_mode="nearest", toolbar=self.toolbar,
                                 labels=labels,
                                 on_pick=lambda i: self.app.select_item(ids[i]))
        self.cursor.set_init_data_to_sc()
        self.cursor.set_add_init_data_to_nearest_sc()
        c = self.canvas
        self._cids = [c.mpl_connect("motion_notify_event", self.cursor.on_mouse_move),
                      c.mpl_connect("axes_leave_event", self.cursor.leave_event_cross_hiar)]

    def _hist(self):
        ys = [self._valid(self.y_var.get(), self._num(v.get(self.y_var.get())))
              for _i, v, _p in self.shown()]
        ys = np.array([y for y in ys if y is not None])
        if len(ys) < 2:
            self.ax.text(0.5, 0.5, "Мало данных", ha="center", transform=self.ax.transAxes)
            return
        mu, sd = ys.mean(), ys.std(ddof=1)
        bins = max(5, int(np.sqrt(len(ys))) + 1)
        self.ax.hist(ys, bins=bins, density=True, color="#8EA9DB", edgecolor="k", alpha=0.85)
        if sd > 0:
            grid = np.linspace(ys.min() - sd, ys.max() + sd, 200)
            self.ax.plot(grid, np.exp(-0.5 * ((grid - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi)),
                         color="#C00000", lw=2)
            for k in (-1, 1):
                self.ax.axvline(mu + k * sd, color="#C00000", ls="--", lw=1)
        self.ax.axvline(mu, color="#C00000", lw=1)
        self.ax.set_xlabel(self.y_var.get())
        self.ax.set_ylabel("Плотность")
        self.info.set(f"N = {len(ys)}   среднее = {mu:.2f}   СКО = {sd:.2f}   "
                      f"мин = {ys.min():g}   макс = {ys.max():g}")

    def _gantt(self):
        rows = sorted([(it, v, p) for it, v, p in self.shown() if p is not None],
                      key=lambda r: (r[2].tp_start, r[0]["number"]))
        cut = len(rows) > GANTT_MAX
        rows = rows[-GANTT_MAX:]
        if not rows:
            self.ax.text(0.5, 0.5, "Нет партий с началом ТП", ha="center",
                         transform=self.ax.transAxes)
            return
        now = mdates.date2num(datetime.now())
        xs_all = []
        for y, (it, vals, p) in enumerate(rows):
            # по зафиксированным моментам (v3), иначе - по расчёту партии
            d0 = tp_calc.parse_dt(it["tp_start"]) or p.tp_start
            d1 = tp_calc.parse_dt(it["cure_start"]) or p.cure_start
            d2 = tp_calc.parse_dt(it["cure_end"]) or p.cure_end
            t0, t1, t2 = (mdates.date2num(d) for d in (d0, d1, d2))
            xs_all += [t0, t2]
            limit = max(150.0, float(self.app.db.batch(it["batch_id"])["cure_hours"] or 150))
            extended = (d2 - d1).total_seconds() / 3600 > limit + 0.05
            self.ax.barh(y, t1 - t0, left=t0, color="#F4B183", edgecolor="k", lw=0.4)
            self.ax.barh(y, t2 - t1, left=t1, color="#E06666" if extended else "#9DC3E6",
                         edgecolor="k", lw=0.4)
            for name, mark in (("Дата сборки", "s"), ("Дата отгрузки", "^"),
                               ("Дата испытания", "*")):
                d = tp_calc.parse_dt(vals.get(name))
                if d:
                    self.ax.plot(mdates.date2num(d), y, mark, color="k", ms=7)
            if it["parent_id"]:
                parent = self.app.db.item(it["parent_id"])
                self.ax.annotate(f"← {parent['number']}", (t2, y), xytext=(4, 0),
                                 textcoords="offset points", va="center", fontsize=7)
        self.ax.axvline(now, color="red", lw=1)
        self.ax.set_yticks(range(len(rows)))
        self.ax.set_yticklabels([r[0]["number"] for r in rows], fontsize=7)
        self.ax.invert_yaxis()
        set_date_axis(self.ax, min(xs_all + [now]), max(xs_all + [now]))
        self.info.set(("Показаны последние %d. " % GANTT_MAX if cut else "") +
                      "ТП - оранжевый, отверждение - голубой (красный - удлинено),"
                      " ■ сборка ▲ отгрузка ★ испытание")
