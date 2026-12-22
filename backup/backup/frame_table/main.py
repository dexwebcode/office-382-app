# -*- coding: utf-8 -*-
# ПАРОЛЬ по умолчанию: 1234 (задаётся в db.py при создании базы; сменить - «Настройки»).
# Если пароль уже сменили, здесь он не меняется: в базе хранится только хэш.
"""
Учёт изделий - главное окно.

    ┌ панель инструментов ─────────────────────────────────────────────┐
    │ плитки изделий        │ статистика (разброс / гистограмма / Гантт)│
    │ (по партиям)          ├───────────────────────────────────────────┤
    │                       │ таблица выбранной партии (редактируемая)  │
    └───────────────────────┴───────────────────────────────────────────┘

Под паролем: новая партия, удаление, полная таблица, редактор типов.
Модули интерфейса (EditableTabel, SnappingCursorWithMarkers, цвета тем)
взяты из fire_test_app без изменений - папка files_to_ui.
"""

import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from tkinter import filedialog, messagebox as mb

import customtkinter

from paths import app_path
from files_to_ui import add_functions_to_ui as ui

# палитра как в fire_test_app: серые кнопки, lightsteelblue - выбор и наведение
customtkinter.set_default_color_theme(app_path("app_data", "theme.json"))

import dialogs
import excel_io
import sync
import tp_calc
from db import Database
from stats_panel import StatsPanel
import plan_bar
from tile_canvas import TileFlow
import lifecycle as lc
import ui_scale
import item_table

ALL = "Все"
SUB_COLORS = {"План": "#2F5597", "ТП": "#C55A11", "В работе": "#C55A11",
              "Отв.": "#2F5597", "Отверждение": "#2F5597", "Готово": "#548235"}


def sub_color(text):
    """Цвет подписи этапа на плитке - по первому слову."""
    for key, color in SUB_COLORS.items():
        if text.startswith(key):
            return color
    return "#404040"


class App(customtkinter.CTk):

    def __init__(self, db_path=None):
        super().__init__()
        # как в fire_test_app: без автомасштаба CTk. Иначе на Windows с масштабом
        # экрана > 100 % поля ввода в таблице уезжали от ячеек (CTk растягивал их
        # координаты, а Treeview отдаёт координаты в настоящих пикселях)
        customtkinter.deactivate_automatic_dpi_awareness()
        self.db = Database(db_path) if db_path else Database()
        # свой масштаб вместо автомасштаба CTk (см. ui_scale.py) - до «tk scaling»,
        # иначе масштаб Windows не определяется
        ui_scale.apply(self, self.db.get_setting("ui_scale", "Авто"))
        self.call("tk", "scaling", 1.33)
        self.title("Учёт изделий")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(sw - 40, ui_scale.px(1700))}x{min(sh - 80, ui_scale.px(950))}+10+10")
        if sys.platform == "win32":
            self.after(50, lambda: self.state("zoomed"))
        dialogs.apply_holidays(self.db)
        self.current_type = None
        self.selected_item_id = None
        self.tile_frames = {}
        self.multi_sel = set()         # выделение нескольких плиток (Shift / Ctrl)
        self._tile_items = []          # изделия в порядке плиток (для Shift-диапазона)
        self.font_b = customtkinter.CTkFont(size=14, weight="bold")
        self.font_s = customtkinter.CTkFont(size=12)
        # шрифты для tk-подписей на плитках (CTk их не масштабирует)
        self.tk_font_b = tkfont.Font(family=self.font_b.cget("family"), size=-ui_scale.px(14),
                                     weight="bold")
        self.tk_font_s = tkfont.Font(family=self.font_s.cget("family"), size=-ui_scale.px(11))
        self.font_btn = customtkinter.CTkFont(size=12)
        # контекстные меню (ПКМ) - tk.Menu, CTk их не масштабирует
        self.tk_font_menu = tkfont.Font(family=self.font_s.cget("family"), size=-ui_scale.px(13))
        self.option_add("*Menu.font", self.tk_font_menu)

        self.columnconfigure(2, weight=1)
        # график / таблица: доли высоты (uniform - строго пропорционально), подвижный разделитель
        try:
            self.stats_share = float(self.db.get_setting("stats_share", "0.6") or 0.6)
        except ValueError:
            self.stats_share = 0.6
        self._apply_stats_share()
        self._toolbar()
        left = self.left = customtkinter.CTkFrame(self, fg_color="transparent")
        left.grid(row=2, column=0, rowspan=3, sticky="nsew", padx=(8, 0), pady=8)
        self.plan_bar = plan_bar.PlanBar(left, self)
        self.plan_bar.pack(fill="x", pady=(0, 6))
        # ширина панели плиток - подвижная (разделитель справа), запоминается
        try:
            self.left_w = float(self.db.get_setting("tiles_width", "484") or 484)
        except ValueError:
            self.left_w = 484.0
        self.tile_cols = self._cols_for(self.left_w)
        # поток плиток - один холст (tile_canvas.py): плавная прокрутка без ряби
        self.tiles = TileFlow(left, self, self.TILE_W, self.TILE_H, self.left_w)
        self.tiles.pack(fill="both", expand=True)
        self.stats = StatsPanel(self, self)
        self._make_sash()
        self.stats.grid(row=2, column=2, sticky="nsew", padx=(0, 8), pady=(8, 4))
        self.table_frame = customtkinter.CTkFrame(self)
        self.table_frame.grid(row=4, column=2, sticky="nsew", padx=(0, 8), pady=(4, 8))
        self._make_hsash()
        self.table_title = customtkinter.CTkLabel(self.table_frame, text="", anchor="w",
                                                  font=self.font_b)
        self.table_title.pack(fill="x", padx=8, pady=(4, 0))
        self.table_holder = None
        self.refresh_types()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._sync_job = None
        self.sync_text = ""
        self.after(800, lambda: self.cmd_sync(quiet=True))      # синхронизация при запуске

    # ------------------------------------------------------------- тулбар
    def _toolbar(self):
        bar = customtkinter.CTkFrame(self, corner_radius=0)
        bar.grid(row=0, column=0, columnspan=3, sticky="ew")

        def btn(text, cmd, width=None):
            b = customtkinter.CTkButton(bar, text=text, command=cmd, height=26,
                                        font=self.font_btn,
                                        width=width or (6 * len(text) + 14))
            b.pack(side="left", padx=2, pady=5)
            return b

        btn("＋ Партия", self.cmd_new_batch)
        btn("✕ Удалить 🔒", self.cmd_delete)
        btn("⑂ Разделить", self.cmd_split)
        btn("⚒ В работе", self.cmd_in_work)
        btn("▦ Полная таблица 🔒", self.cmd_full_table)
        btn("Типы 🔒", self.cmd_types)
        btn("Импорт Excel", self.cmd_import)
        btn("Экспорт Excel", self.cmd_export)
        self.sync_btn = btn("⟳ Синхронизировать", lambda: self.cmd_sync(quiet=False))
        btn("⚙ Настройки", self.cmd_settings)
        customtkinter.CTkButton(bar, text="?", width=30, height=26, font=self.font_b,
                                command=self.cmd_info).pack(side="right", padx=8)
        self.search = customtkinter.CTkEntry(bar, width=160, height=26,
                                             placeholder_text="Поиск по номеру")
        self.search.pack(side="right", padx=3)
        self.search.bind("<KeyRelease>", lambda _e: self.refresh(keep_table=True))
        self.status_filter = customtkinter.CTkOptionMenu(
            bar, width=160, height=26, font=self.font_btn, values=[ALL] + [s["name"] for s in self.db.statuses()],
            command=lambda _v: self.refresh(keep_table=True))
        self.status_filter.pack(side="right", padx=3)

        # проекты (типы изделий) - отдельная полоса вкладок под тулбаром
        proj = customtkinter.CTkFrame(self, fg_color="transparent")
        proj.grid(row=1, column=0, columnspan=3, sticky="ew", padx=8, pady=(6, 0))
        customtkinter.CTkLabel(proj, text="Проект:", font=self.font_b).pack(side="left", padx=(4, 8))
        self.type_seg = customtkinter.CTkSegmentedButton(
            proj, values=["-"], height=34, font=self.font_b,
            command=self.on_type)
        self.type_seg.pack(side="left", fill="x", expand=True)

    def _sync_state(self, text, color=None):
        """Состояние синхронизации: цвет кнопки «⟳», текст - в настройках."""
        self.sync_text = text
        self.sync_btn.configure(fg_color=color or ui.AdditionalFunctions.get_main_color(self),
                                text_color="white" if color else ui.AdditionalFunctions.get_text_theme_color(self))
        self.update_idletasks()

    # -------------------------------------------------------- синхронизация
    def cmd_sync(self, quiet=False):
        """Слияние с Google Диском. quiet - окно только при конфликтах/ошибках."""
        if self._sync_job is not None:
            self.after_cancel(self._sync_job)
            self._sync_job = None
        folder = self.db.get_setting("drive_folder")
        if not folder:
            self._sync_state("Google Диск не настроен")
            if not quiet:
                mb.showinfo("Синхронизация", "Укажите папку Google Диска в настройках",
                            parent=self)
            return
        self._sync_state("Синхронизация…", "#7F7F7F")
        report = sync.synchronize(self.db, folder)
        if report.ok:
            color = "#BF9000" if report.conflicts or report.duplicates else "#548235"
            text = f"Диск: {datetime.now():%H:%M}  синхронизировано"
            if report.conflicts:
                text += f", конфликтов {len(report.conflicts)}"
        else:
            color, text = "#C00000", report.message
        self._sync_state(text, color)
        if any(v for k, v in report.pulled.items() if k != "audit_log"):
            row = self.db.item(self.selected_item_id) if self.selected_item_id else None
            if row is None or row["deleted"]:
                self.selected_item_id = None
            self.refresh_types()
        if not quiet or not report.ok or report.conflicts or report.duplicates:
            (mb.showinfo if report.ok else mb.showerror)("Синхронизация", report.summary(),
                                                         parent=self)
        minutes = float(self.db.get_setting("autosync_min", "10") or 0)
        if minutes > 0:
            self._sync_job = self.after(int(minutes * 60000), lambda: self.cmd_sync(quiet=True))

    def on_close(self):
        if self.db.get_setting("drive_folder"):
            self._sync_state("Синхронизация перед выходом…", "#7F7F7F")
            report = sync.synchronize(self.db, self.db.get_setting("drive_folder"))
            if not report.ok and not mb.askyesno(
                    "Синхронизация", report.summary() + "\n\nВсё равно закрыть? "
                    "Изменения останутся в локальной базе и уйдут на Диск при следующем запуске.",
                    parent=self):
                return
        self.db.close()
        self.destroy()

    def cmd_settings(self):
        dialogs.SettingsDialog(self)

    # ------------------------------------------------------------- данные
    def type_row(self, type_id):
        return self.db.one("SELECT * FROM item_type WHERE id=?", type_id)

    def item_plan(self, it, vals=None):
        """План ТП партии; факт из колонок отверждения перекрывает расчёт."""
        batch = self.db.batch(it["batch_id"])
        start = tp_calc.parse_dt(batch["tp_start"])
        t = self.type_row(it["type_id"])
        vals = vals if vals is not None else self.db.values(it["id"])
        fact_s = tp_calc.parse_dt(vals.get("Начало отверждения"))
        fact_e = tp_calc.parse_dt(vals.get("Конец отверждения"))
        if start is None and fact_s is None:
            return None
        if start is None:
            start = fact_s - tp_calc.timedelta(hours=t["tp_hours"])
        p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"],
                         target=batch["cure_hours"])
        if fact_s:
            p.cure_start = fact_s
        if fact_e:
            p.cure_end = fact_e
        if fact_s or fact_e:
            p.cure_hours = round((p.cure_end - p.cure_start).total_seconds() / 3600, 1)
            p.extended = p.cure_hours > t["cure_max"]
        return p

    def calc_values(self, it, vals=None):
        """Значения, которые программа считает сама (если факт не введён)."""
        vals = self.db.values(it["id"]) if vals is None else vals
        out = {}
        p = self.item_plan(it, vals={})
        if p is not None:
            out.update(cure_start=tp_calc.fmt_dt(p.cure_start),
                       cure_end=tp_calc.fmt_dt(p.cure_end))
        fact = self.item_plan(it, vals)               # часы - по факту, если он есть
        if fact is not None:
            out["cure_hours"] = f"{fact.cure_hours:g}"
        nominal = self.type_row(it["type_id"])["nominal_mass"]
        try:
            mass = float(str(vals.get("Масса топлива", "")).replace(",", "."))
        except ValueError:
            mass = 0
        if nominal and mass > 0:
            pct = mass / nominal * 100
            out.update(pct_nominal=f"{pct:.2f}", pct_short=f"{100 - pct:.2f}")
        else:
            out.update(pct_nominal="", pct_short="")
        return out

    def display_values(self, it, fields):
        """Значения граф для таблицы: факт, а если его нет - расчёт.
        Проценты от номинала всегда считаются (их руками не вводят)."""
        vals = self.db.values(it["id"])
        calc = self.calc_values(it, vals)
        if it["status"] in (lc.PLAN, lc.WORK):          # отверждение ещё не начато -
            for key in ("cure_start", "cure_end", "cure_hours"):   # расчёт не подставляем
                calc.pop(key, None)
        row = []
        for f in fields:
            v = vals.get(f["name"], "") or ""
            if f["calc"] in ("pct_nominal", "pct_short", "cure_hours") and f["calc"] in calc:
                v = calc[f["calc"]] or v
            elif not v and f["calc"] in calc:
                v = calc[f["calc"]]
            row.append(v)
        return row

    def substatus(self, it, plan):
        """Подпись этапа на плитке."""
        st = it["status"]
        if st == lc.PLAN and plan:
            return f"План · {plan.tp_start:%d.%m %H:%M}"
        if st == lc.WORK:
            t0 = tp_calc.parse_dt(it["tp_start"])
            return f"ТП с {t0:%d.%m %H:%M}" if t0 else "В работе"
        if st == lc.CURE:
            end = tp_calc.parse_dt(it["cure_end"])
            if end and datetime.now() >= end:
                return "Готово к снятию"
            return f"Отв. до {end:%d.%m %H:%M}" if end else "Отверждение"
        return ""

    # ----------------------------------------------------------- обновление
    def refresh_types(self, select=None):
        types = self.db.types()
        names = [t["name"] for t in types]
        self.type_seg.configure(values=names or ["-"])
        if select is not None:
            self.current_type = self.type_row(select)
        elif self.current_type is None and types:
            self.current_type = types[0]
        if self.current_type:
            self.type_seg.set(self.current_type["name"])
        if hasattr(self, "plan_bar"):
            self.plan_bar.update_preview()
        self.refresh()

    def on_type(self, name):
        self.current_type = self.db.type_by_name(name)
        self.multi_sel.clear()
        self.plan_bar.update_preview()
        self.selected_item_id = None
        self.refresh()

    def visible_items(self):
        if not self.current_type:
            return []
        items = self.db.items(type_id=self.current_type["id"])
        status = self.status_filter.get()
        text = self.search.get().strip().upper()
        return [it for it in items
                if (status == ALL or it["status"] == status)
                and (not text or text in it["number"].upper())]

    def refresh(self, select=None, keep_table=False):
        if select is not None:
            it = self.db.item(select)
            if it and (not self.current_type or it["type_id"] != self.current_type["id"]):
                self.current_type = self.type_row(it["type_id"])
                self.type_seg.set(self.current_type["name"])
            self.selected_item_id = select
        items = self.visible_items()
        self._calc_fields = [f for f in self.db.fields(self.current_type["id"]) if f["calc"]] \
            if self.current_type else []
        enriched = [self._enrich(it) for it in items]
        self._draw_tiles(enriched)
        fields = self.db.fields(self.current_type["id"]) if self.current_type else []
        virtual = [{"name": n, "data_type": "число"} for n in (self.F_TP, self.F_CURE)]
        self.stats.set_items(enriched, list(fields) + virtual)
        if not keep_table:
            self._draw_table()

    def _enrich(self, it):
        vals = self.db.values(it["id"])
        plan = self.item_plan(it, vals)
        # для графиков: расчётные графы (% от номинала, часы) тоже как значения
        calc = self.calc_values(it, vals)
        for f in getattr(self, "_calc_fields", []):
            if f["calc"] in ("pct_nominal", "pct_short", "cure_hours") and calc.get(f["calc"]):
                vals[f["name"]] = calc[f["calc"]]
        # длительности этапов по зафиксированным моментам - для графиков
        tp_h, cure_h = lc.durations(self.db, it["id"], vals)
        vals[self.F_TP] = f"{tp_h:g}" if tp_h is not None else ""
        vals[self.F_CURE] = f"{cure_h:g}" if cure_h is not None else ""
        return (it, vals, plan)

    F_TP, F_CURE = "ТП, ч (факт)", "Отверждение, ч (факт)"

    def soft_update(self, item_id):
        """
        После правки ячейки: обновить только плитку этого изделия и график.
        Поток плиток и таблица не пересоздаются - интерфейс не дёргается.
        """
        it = self.db.item(item_id)
        if it is None or it["deleted"]:
            self.refresh()
            return
        if self.status_filter.get() != ALL and it["status"] != self.status_filter.get():
            self.refresh(keep_table=True)             # изделие выпало из фильтра
            return
        row = self._enrich(it)
        items = self.stats.items
        for k, old in enumerate(items):
            if old[0]["id"] == item_id:
                items[k] = row
                break
        self.stats.redraw()
        if item_id in self.tile_frames:
            spec = self._tile_spec(it, row[1], row[2], self._tile_fields)
            self.tiles.update_tile(*spec)

    TILE_COLS = 4          # по умолчанию; фактически - self.tile_cols по ширине панели

    # ------------------------------------------------ подвижная панель плиток
    def _cols_for(self, width):
        """Сколько плиток в ряду помещается в панель шириной width (единицы CTk)."""
        return max(1, min(6, int((width - 24) // (self.TILE_W + 6))))

    def _make_sash(self):
        """Разделитель между плитками и графиком: тянуть мышью."""
        sash = tk.Frame(self, width=ui_scale.px(8), cursor="sb_h_double_arrow",
                        bg=self._apply_appearance_mode(self.cget("fg_color")))
        sash.grid(row=2, column=1, rowspan=3, sticky="ns", pady=8)
        grip = tk.Frame(sash, width=ui_scale.px(2), bg="lightsteelblue")
        grip.place(relx=0.5, rely=0.5, relheight=0.12, anchor="center")
        for w in (sash, grip):
            w.bind("<B1-Motion>", self._sash_drag)
            w.bind("<ButtonRelease-1>", self._sash_release)
            w.bind("<Double-Button-1>", lambda _e: self._set_left_width(484, relayout=True))
        self.sash = sash

    def _sash_drag(self, event):
        """Во время перетаскивания двигаем только тонкую линию-призрак: перекладка
        плиток и графика на каждое движение мыши и давала рывки."""
        x = event.x_root - self.winfo_rootx()
        lo = self.left.winfo_x() + ui_scale.px(self.TILE_W + 40)
        hi = min(self.winfo_width() - ui_scale.px(300), self.left.winfo_x() + ui_scale.px(1400))
        x = max(lo, min(hi, x))
        if getattr(self, "_ghost", None) is None:
            # отдельное окошко без рамки поверх всего: не оставляет следа на виджетах
            g = self._ghost = tk.Toplevel(self)
            g.overrideredirect(True)
            g.configure(bg="lightsteelblue", cursor="sb_h_double_arrow")
            try:
                g.attributes("-alpha", 0.7)
            except tk.TclError:
                pass
        w = ui_scale.px(3)
        self._ghost.geometry(f"{w}x{self.sash.winfo_height()}+{self.winfo_rootx() + x - w // 2}"
                             f"+{self.sash.winfo_rooty()}")
        self._ghost.deiconify()
        self._ghost.lift()
        self._ghost_x = x

    def _sash_release(self, _event=None):
        if getattr(self, "_ghost", None) is not None and getattr(self, "_ghost_x", None) is not None:
            width_px = self._ghost_x - self.left.winfo_x() - ui_scale.px(24)
            self._ghost.withdraw()
            self._ghost_x = None
            self._set_left_width(width_px / ui_scale.K, relayout=True)

    def _regrid_tiles(self):
        """Число плиток в ряду холст считает сам по своей ширине."""
        self.tiles.layout()

    # ----------------------------------- разделитель график / таблица (горизонтальный)
    def _apply_stats_share(self):
        a = max(0.15, min(0.85, self.stats_share))
        self.rowconfigure(2, weight=int(a * 1000), uniform="rt")
        self.rowconfigure(3, weight=0, uniform="")
        self.rowconfigure(4, weight=int((1 - a) * 1000), uniform="rt")

    def _make_hsash(self):
        sash = tk.Frame(self, height=ui_scale.px(8), cursor="sb_v_double_arrow",
                        bg=self._apply_appearance_mode(self.cget("fg_color")))
        sash.grid(row=3, column=2, sticky="ew", padx=(0, 8))
        grip = tk.Frame(sash, height=ui_scale.px(2), bg="lightsteelblue")
        grip.place(relx=0.5, rely=0.5, relwidth=0.08, anchor="center")
        for w in (sash, grip):
            w.bind("<B1-Motion>", self._hsash_drag)
            w.bind("<ButtonRelease-1>", self._hsash_release)
            w.bind("<Double-Button-1>", lambda _e: self._hsash_set(0.6))
        self.hsash = sash

    def _hsash_drag(self, event):
        top = self.stats.winfo_rooty()
        bottom = self.table_frame.winfo_rooty() + self.table_frame.winfo_height()
        y = max(top + ui_scale.px(120), min(bottom - ui_scale.px(100), event.y_root))
        if getattr(self, "_hghost", None) is None:
            g = self._hghost = tk.Toplevel(self)
            g.overrideredirect(True)
            g.configure(bg="lightsteelblue", cursor="sb_v_double_arrow")
            try:
                g.attributes("-alpha", 0.7)
            except tk.TclError:
                pass
        h = ui_scale.px(3)
        self._hghost.geometry(f"{self.hsash.winfo_width()}x{h}+{self.hsash.winfo_rootx()}+{y - h // 2}")
        self._hghost.deiconify()
        self._hghost.lift()
        self._hghost_y = (y - top) / max(1, bottom - top)

    def _hsash_release(self, _event=None):
        if getattr(self, "_hghost", None) is not None and getattr(self, "_hghost_y", None) is not None:
            self._hghost.withdraw()
            share, self._hghost_y = self._hghost_y, None
            self._hsash_set(share)

    @staticmethod
    def _lock(hwnd):
        """Windows: запретить окну hwnd рисовать (экран держит прежний кадр)."""
        try:
            import ctypes
            return hwnd if ctypes.windll.user32.LockWindowUpdate(hwnd) else None
        except Exception:
            return None

    @staticmethod
    def _unlock(hwnd):
        import ctypes
        u = ctypes.windll.user32
        u.LockWindowUpdate(0)
        u.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)

    def _cover(self):
        """Заморозка отрисовки на время перекладки (Windows: LockWindowUpdate).
        Tk перерисовывает виджеты по одному, и промежуточные кадры видны глазу.
        Окну запрещаем рисовать, Tk раскладывает всё в памяти, потом окно
        перерисовывается одним кадром (RedrawWindow) - без шторок и задержек."""
        self._frozen = None
        try:
            import ctypes
            hwnd = int(self.wm_frame(), 16)
            # LockWindowUpdate: на экране остаётся прежняя картинка (WM_SETREDRAW
            # у окна верхнего уровня делал его прозрачным - окно «пропадало»)
            if ctypes.windll.user32.LockWindowUpdate(hwnd):
                self._frozen = hwnd
        except Exception:
            pass                                                      # не Windows

    def _uncover(self):
        self.update_idletasks()                      # вся раскладка - пока окно заморожено
        hwnd = getattr(self, "_frozen", None)
        if hwnd:
            import ctypes
            u = ctypes.windll.user32
            u.LockWindowUpdate(0)
            # RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME
            u.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100 | 0x0400)
            self._frozen = None

    def _hsash_set(self, share):
        self.stats_share = max(0.15, min(0.85, share))
        self._cover()
        self._apply_stats_share()
        self._uncover()
        self.db.set_setting("stats_share", f"{self.stats_share:.3f}")

    def _set_left_width(self, width, relayout=False):
        width = max(self.TILE_W + 40, min(1400, width))       # от 1 до ~6 плиток
        self.left_w = width
        if relayout:
            self._cover()
        self.tiles.set_width(width)
        if relayout:
            cols = self._cols_for(width)
            if cols != self.tile_cols:              # перекладка плиток - тоже под заморозкой
                self.tile_cols = cols
                self._regrid_tiles()
            self.stats._relayout()
            self._uncover()
            self.db.set_setting("tiles_width", f"{width:.0f}")
            cols = self._cols_for(width)
            if cols != self.tile_cols:
                self.tile_cols = cols
                self._regrid_tiles()                          # только переложить готовые плитки
    TILE_W, TILE_H = 114, 96         # в единицах CTk (масштабируются вместе с интерфейсом)
    TILE_PAGE = 15          # партий за раз: меньше виджетов - плавная прокрутка

    def _draw_tiles(self, enriched):
        self.tiles.clear()
        self.tile_frames = {}
        self._tile_items = []
        if not enriched:
            self.tiles.add_note("Нет изделий")
            self.tiles.layout()
            return
        self._tile_fields = [f["name"] for f in self.db.fields(self.current_type["id"])
                             if f["on_tile"]]
        rows_by_batch = {}
        for row in enriched:
            rows_by_batch.setdefault(row[0]["batch_id"], []).append(row)
        # сверху - план и самые новые партии (по началу ТП)
        start_of = {b: tp_calc.parse_dt(self.db.batch(b)["tp_start"]) or datetime.min
                    for b in rows_by_batch}
        order = sorted(rows_by_batch, key=lambda b: (start_of[b], b), reverse=True)
        now = datetime.now()
        # холст держит тысячи элементов без труда - рисуем все партии сразу
        for batch_id in order:
            batch = self.db.batch(batch_id)
            start = start_of[batch_id]
            text = f"Партия {batch['number']}"
            if start > now:
                cure = f" · {batch['cure_hours']:g} ч" if batch["cure_hours"] else ""
                text = (f"План · {plan_bar.day_label(start.date()).split(' (')[0]} "
                        f"{start:%H:%M}{cure} · {batch['number']}")
            if batch["recipe"]:
                text += f"   {batch['recipe']}"
            self.tiles.add_header(batch_id, text)
            self.tiles.add_tiles(batch_id, [self._tile_spec(it, vals, plan, self._tile_fields)
                                            for it, vals, plan in rows_by_batch[batch_id]])
        self.tiles.layout()
        self.tiles.canvas.yview_moveto(0)
        if self.selected_item_id in self.tile_frames:
            self.tiles.see(self.selected_item_id)

    class _TileRef:
        """Плитка на холсте (для кода, который раньше работал с виджетами-плитками)."""
        def __init__(self, item_id, planned):
            self.item_id, self.planned = item_id, planned

        @staticmethod
        def winfo_exists():
            return True

    def _border_of(self, item_id, planned):
        if item_id == self.selected_item_id:
            return "#C00000", 3
        if item_id in self.multi_sel:
            return "#E07B00", 3
        if planned:
            return "#2F5597", 2
        return "#7F7F7F", 1

    def _tile_border(self, f):
        self.tiles.set_border(f.item_id, *self._border_of(f.item_id, f.planned))

    def _tile_spec(self, it, vals, plan, fields):
        """Данные плитки для холста: (id, цвет, строки, план?, рамка)."""
        color = self.db.status_color(it["status"])
        planned = it["status"] == lc.PLAN
        if planned:
            color = "#EAF1FB"
        bnum = self.db.batch(it["batch_id"])["number"]
        short = it["number"][len(bnum) + 1:] if it["number"].startswith(bnum + ".") \
            else it["number"]                         # 01, 01.В, 01.Н ...
        lines = [(short, self.tk_font_b, "black")]
        sub = self.substatus(it, plan)
        lines.append((sub or it["status"], self.tk_font_s, sub_color(sub)))
        for name in fields:
            v = vals.get(name, "")
            if not v and name == "Конец отверждения" and plan \
                    and it["status"] not in (lc.PLAN, lc.WORK):
                v = tp_calc.fmt_dt(plan.cure_end)
            if v:
                lines.append((v if len(v) < 18 else v[:17] + "…", self.tk_font_s, "black"))
        if it["parent_id"]:
            lines.append(("← " + self.db.item(it["parent_id"])["number"], self.tk_font_s, "#5B3F99"))
        kids = self.db.children(it["id"])
        if kids:
            lines.append((f"→ {len(kids)} шт.", self.tk_font_s, "#5B3F99"))
        if it["id"] not in self.tile_frames:
            self.tile_frames[it["id"]] = self._TileRef(it["id"], planned)
            self._tile_items.append(it["id"])
        else:
            self.tile_frames[it["id"]].planned = planned
        return it["id"], color, lines, planned, self._border_of(it["id"], planned)

    def select_item(self, item_id):
        it = self.db.item(item_id)
        if it is None:
            return
        if self.current_type and it["type_id"] != self.current_type["id"]:
            self.refresh(select=item_id)
            return
        old_id, self.selected_item_id = self.selected_item_id, item_id
        for iid in (old_id, item_id):
            f = self.tile_frames.get(iid)
            if f is not None and f.winfo_exists():
                self._tile_border(f)
        self.tiles.see(item_id)                 # выбор на графике/в таблице - плитку в зону видимости
        self.update_idletasks()                 # рамка плитки - сразу, до таблицы
        self.stats.highlight(item_id)           # кольца на графике без перестроения
        tabs = getattr(self, "item_tabs", None)
        if tabs is not None and tabs.winfo_exists() and tabs.has_item(item_id):
            if item_id in self.multi_sel:       # выделено несколько плиток - все строки
                tabs.select_items(self.multi_sel)
            else:
                tabs.select_item(item_id)       # та же партия - только строку выделить
        else:
            self.after_idle(self._draw_table)

    def highlight_item(self, item_id):
        """Изделие выбрано в таблице: кольцо на графике и рамка плитки, таблицу не трогаем."""
        old_id, self.selected_item_id = self.selected_item_id, item_id
        for iid in (old_id, item_id):
            f = self.tile_frames.get(iid)
            if f is not None and f.winfo_exists():
                self._tile_border(f)
        self.tiles.see(item_id)
        self.stats.highlight(item_id)

    def _draw_table(self):
        """Таблица партии; строится под заморозкой отрисовки - без моргания."""
        hwnd = self._lock(self.table_frame.winfo_id())
        try:
            self._build_table()
        finally:
            if hwnd:
                self.table_frame.update_idletasks()
                self._unlock(hwnd)

    def _build_table(self):
        if self.table_holder is not None:
            self.table_holder.destroy()
        self.table_holder = customtkinter.CTkFrame(self.table_frame, fg_color="transparent")
        # широкая таблица не должна раздвигать окно: размер задаёт сетка окна,
        # лишнее уходит под горизонтальную прокрутку
        self.table_holder.pack_propagate(False)
        self.table_holder.pack(fill="both", expand=True, padx=6, pady=6)
        it = self.db.item(self.selected_item_id) if self.selected_item_id else None
        if not it:
            self.table_title.configure(text="Выберите изделие на плитках или на графике")
            return
        batch = self.db.batch(it["batch_id"])
        self.table_title.configure(text=f"Партия {batch['number']} - ввод данных")
        self.item_tabs = item_table.ItemTabs(self.table_holder, self, self.type_row(it["type_id"]),
                                             self.db.items(batch_id=batch["id"]),
                                             select_id=it["id"])
        self.item_tabs.pack(fill="both", expand=True)

    # ------------------------------------------------------------- команды
    def _need_selection(self):
        if not self.selected_item_id:
            mb.showinfo("Изделие", "Выберите изделие", parent=self)
            return False
        return True

    def cmd_new_batch(self):
        dialogs.NewBatchDialog(self)            # добавление - без пароля, удаление - под паролем

    def cmd_delete(self):
        """Удаление выбранного изделия или всех выделенных плиток (пароль - один раз)."""
        ids = [i for i in self._tile_items if i in self.multi_sel] or \
            ([self.selected_item_id] if self.selected_item_id else [])
        if not ids:
            mb.showinfo("Изделие", "Выберите изделие", parent=self)
            return
        numbers = [self.db.item(i)["number"] for i in ids]
        shown = ", ".join(numbers[:12]) + (f" … (всего {len(numbers)})" if len(numbers) > 12 else "")
        # только запланированные (ТП ещё не начат) - без пароля; иначе пароль
        only_plan = all(self._is_planned(i) for i in ids)
        if (only_plan or dialogs.ask_password(self, f"Удаление: {len(ids)} шт.")) and \
                mb.askyesno("Удаление", f"Удалить {len(ids)} шт.?\n{shown}", parent=self):
            for i in ids:
                self.db.delete_item(i)
            self.multi_sel.clear()
            self.selected_item_id = None
            self.refresh()

    def _is_planned(self, item_id):
        it = self.db.item(item_id)
        return bool(it) and it["status"] == lc.PLAN

    # --------------------------------------------- выделение и меню плиток
    def _tile_click(self, item_id, mode=None):
        """Клик - выбрать; Shift - выделить диапазон; Ctrl - добавить/убрать плитку."""
        if mode == "ctrl":
            if item_id in self.multi_sel:
                self.multi_sel.discard(item_id)          # убрать из выделения
                self._refresh_borders()
                return
            else:
                self.multi_sel.add(item_id)
                if self.selected_item_id and not self.multi_sel - {item_id}:
                    self.multi_sel.add(self.selected_item_id)
        elif mode == "shift" and self.selected_item_id in self._tile_items \
                and item_id in self._tile_items:
            a = self._tile_items.index(self.selected_item_id)
            b = self._tile_items.index(item_id)
            lo, hi = min(a, b), max(a, b)
            self.multi_sel = set(self._tile_items[lo:hi + 1])
            self._refresh_borders()
            return                                   # опорная плитка остаётся выбранной
        else:
            self.multi_sel.clear()
        self._refresh_borders()
        self.select_item(item_id)

    def _refresh_borders(self):
        for f in self.tile_frames.values():
            if f.winfo_exists():
                self._tile_border(f)
        # плитки выделены Ctrl/Shift - те же строки в таблице (правка одной -> всем)
        tabs = getattr(self, "item_tabs", None)
        if self.multi_sel and tabs is not None and tabs.winfo_exists():
            tabs.select_items(self.multi_sel)

    def _tile_menu(self, event, item_id, planned):
        if len(self.multi_sel) > 1 and item_id in self.multi_sel:
            menu = tk.Menu(self, tearoff=0)
            n = len(self.multi_sel)
            status = tk.Menu(menu, tearoff=0)
            for st in self.db.statuses():
                status.add_command(label=st["name"], command=lambda s=st["name"]: self._status_many(s))
            first = self.db.item(next(iter(self.multi_sel)))
            for nxt in lc.forward(first["status"])[:3]:
                menu.add_command(label=f"→ {nxt} ({n} шт.)", command=lambda s=nxt: self._status_many(s))
            menu.add_cascade(label=f"Статус для {n} шт.", menu=status)
            lock = "" if all(self._is_planned(i) for i in self.multi_sel) else " 🔒"
            menu.add_command(label=f"✕ Удалить выделенные ({n}){lock}", command=self.cmd_delete)
            menu.add_command(label="Снять выделение", command=self._clear_multi)
            menu.tk_popup(event.x_root, event.y_root)
            menu.grab_release()
        elif planned:
            plan_bar.plan_menu(self, event, item_id)
        else:
            item_table.item_menu(self, event, item_id)

    def set_item_status(self, item_id, status):
        """Смена этапа/исхода через жизненный цикл (пароль - для перехода назад)."""
        if lc.change_status(self.db, item_id, status,
                            ask_password=lambda r: dialogs.ask_password(self, r)):
            self.refresh(select=item_id)

    def _status_many(self, status):
        """Статус сразу для всех выделенных; пароль (если нужен) - один раз."""
        granted = []

        def pw(reason):
            if not granted:
                granted.append(dialogs.ask_password(self, f"{len(self.multi_sel)} шт.: {reason}"))
            return granted[0]
        for i in [x for x in self._tile_items if x in self.multi_sel]:
            lc.change_status(self.db, i, status, ask_password=pw)
        self.refresh(keep_table=False)

    def _clear_multi(self):
        self.multi_sel.clear()
        self._refresh_borders()

    def _area_menu(self, event, batch_id=None):
        """ПКМ по пустому месту потока (или по заголовку партии)."""
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="＋ Новая партия…", command=self.cmd_new_batch)
        menu.add_command(label="＋ В план (по строке плана)", command=self.plan_bar.add)
        if batch_id:
            b = self.db.batch(batch_id)
            menu.add_separator()
            menu.add_command(label=f"＋ Изделие в партию {b['number']}",
                             command=lambda: self._add_to_batch(batch_id))
        if self.multi_sel:
            menu.add_separator()
            lock = "" if all(self._is_planned(i) for i in self.multi_sel) else " 🔒"
            menu.add_command(label=f"✕ Удалить выделенные ({len(self.multi_sel)}){lock}",
                             command=self.cmd_delete)
            menu.add_command(label="Снять выделение", command=self._clear_multi)
        menu.tk_popup(event.x_root, event.y_root)
        menu.grab_release()

    def _add_to_batch(self, batch_id):
        b = self.db.batch(batch_id)
        first = self.db.items(batch_id=batch_id)
        values = {}
        if first:                                     # дата заливки - как у партии
            v = self.db.values(first[0]["id"]).get("Дата заливки")
            if v:
                values["Дата заливки"] = v
        # в партию в плане / в работе - тем же этапом, иначе - «В наличии»
        status = first[0]["status"] if first and first[0]["status"] in (lc.PLAN, lc.WORK) \
            else lc.STOCK
        new_id = self.db.add_item(batch_id, values=values, status=status)
        self.refresh(select=new_id)

    def cmd_split(self):
        if self._need_selection():
            it = self.db.item(self.selected_item_id)
            if not self.db.split_targets(it["type_id"]):
                mb.showinfo("Деление", f"Для типа «{self.type_row(it['type_id'])['name']}» деление "
                            "не предусмотрено.\nЕго можно включить в шаблоне типа: "
                            "«Типы 🔒» → «Делится на».", parent=self)
                return
            dialogs.SplitDialog(self, self.selected_item_id)

    def cmd_in_work(self):
        if self._need_selection():
            it = self.db.item(self.selected_item_id)
            self.db.set_in_work(it["id"], not it["in_work"])
            self.refresh(select=it["id"], keep_table=True)

    def cmd_full_table(self):
        if dialogs.ask_password(self, "Полная таблица"):
            dialogs.FullTableWindow(self)

    def cmd_types(self):
        if not dialogs.ask_password(self, "Редактор типов"):
            return
        names = [t["name"] for t in self.db.types()]
        win = customtkinter.CTkToplevel(self)
        win.title("Типы изделий")
        win.geometry("320x140")
        win.transient(self)
        menu = customtkinter.CTkOptionMenu(win, values=["Новый тип"] + names)
        menu.pack(pady=12, padx=12, fill="x")

        def go():
            choice = menu.get()
            win.destroy()
            dialogs.TypeEditor(self, None if choice == "Новый тип" else self.db.type_by_name(choice))
        customtkinter.CTkButton(win, text="Открыть", command=go).pack()

    def cmd_import(self):
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")], parent=self)
        if path:
            report = excel_io.import_workbook(self.db, path)
            mb.showinfo("Импорт", "\n".join(f"{k}: {v}" for k, v in report.items()), parent=self)
            self.refresh_types()

    def cmd_export(self):
        path = filedialog.asksaveasfilename(defaultextension=".xlsx",
                                            initialfile=f"Учёт_{datetime.now():%d%m%Y}.xlsx",
                                            filetypes=[("Excel", "*.xlsx")], parent=self)
        if path:
            excel_io.export_workbook(self.db, path)

    def cmd_info(self):
        if self._need_selection():
            dialogs.InfoWindow(self, self.selected_item_id)


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()
