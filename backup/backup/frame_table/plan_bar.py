# -*- coding: utf-8 -*-
"""
Быстрое планирование над плитками: день, время начала ТП, количество -> «＋ В план».

Запланированная партия - обычная партия с началом ТП в будущем: её плитки
стоят сверху потока с пометкой «План», а когда наступает время, они сами
переходят в «ТП» / «На отверждении» / «Готово».
Правый клик по плитке плана: перенести партию на другой день или убрать изделие.
"""

import tkinter as tk
from datetime import datetime, timedelta, time
from tkinter import messagebox as mb

import customtkinter

import tp_calc
from item_table import ItemGrid
from ui_scale import px

WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
TIMES = [f"{h:02d}:00" for h in range(7, 19)] + ["08:30", "09:30", "13:30"]
TIMES = sorted(set(TIMES))


def day_label(d) -> str:
    today = datetime.now().date()
    tail = " (сегодня)" if d == today else " (завтра)" if d == today + timedelta(days=1) else ""
    return f"{WEEKDAYS[d.weekday()]} {d:%d.%m}{tail}"


def upcoming_days(n=21):
    today = datetime.now().date()
    return [today + timedelta(days=i) for i in range(n)]


def next_work_day():
    for d in upcoming_days()[1:]:
        if d.weekday() in tp_calc.WORK_DAYS and d not in tp_calc.HOLIDAYS:
            return d
    return datetime.now().date() + timedelta(days=1)


class PlanBar(customtkinter.CTkFrame):
    """
    План одной строкой таблицы (EditableTabel из fire_test_app):
        День | ТП с | Шт | Отв., ч | Снятие
    День и время - выпадающие списки, количество и отверждение - числа
    (отверждение по умолчанию 150 ч), «Снятие» считается само.
    """

    HEAD = ["День", "ТП с", "Шт", "Отв., ч", "Снятие"]
    WIDTHS = [96, 62, 44, 62, 122]

    def __init__(self, master, app, **kw):
        super().__init__(master, **kw)
        self.app = app
        self.days = {self._short(d): d for d in upcoming_days()}
        top = customtkinter.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=6, pady=(6, 4))
        customtkinter.CTkLabel(top, text="План", font=app.font_b).pack(side="left", padx=2)
        customtkinter.CTkButton(top, text="＋ В план", width=84, height=24, font=app.font_btn,
                                command=self.add).pack(side="right")
        self.warn = customtkinter.CTkLabel(top, text="", text_color="#C00000", font=app.font_s)
        self.warn.pack(side="right", padx=8)

        holder = customtkinter.CTkFrame(self, height=64, corner_radius=10, border_width=2,
                                        border_color="lightsteelblue")
        holder.pack(fill="x", padx=6, pady=(0, 6))
        self.table = ItemGrid(holder, combobox_fields_list=[[0, 0], [0, 1]],
                                   combo_values_list=[list(self.days), TIMES],
                                   cols_not_to_modify=[4], text_columns=[0, 1, 4],
                                   columns=self.HEAD, show="headings", height=1)
        self.table.set_style([px(14), px(13), px(28)])
        self.table.set_headings_size(self.HEAD, [px(w) for w in self.WIDTHS])
        for h in self.HEAD:
            self.table.column(h, stretch=True)
        self.table.pack(fill="x", padx=px(7), pady=px(7))
        default_time = app.db.get_setting("plan_time", "09:00") or "09:00"
        default_cure = app.db.get_setting("plan_cure", "150") or "150"
        self.row = self.table.insert("", tk.END, values=[
            self._short(next_work_day()), default_time, 2, default_cure, ""])
        self.table.on_cell_saved = lambda *_a: self.update_preview()
        self.update_preview()

    @staticmethod
    def _short(d):
        return f"{WEEKDAYS[d.weekday()]} {d:%d.%m}"

    # ------------------------------------------------------------- значения
    def _vals(self):
        return list(self.table.item(self.row, "values"))

    def _num(self, col, default):
        try:
            return float(str(self._vals()[col]).replace(",", "."))
        except (ValueError, IndexError):
            return default

    def start(self):
        day, hhmm = self._vals()[0], self._vals()[1]
        hh, mm = map(int, str(hhmm).split(":"))
        return datetime.combine(self.days[day], time(hh, mm))

    def cure(self):
        return self._num(3, 150.0)

    def count(self):
        return int(self._num(2, 0))

    def update_preview(self):
        t = self.app.current_type
        if not t or not getattr(self, "row", None):
            return
        try:
            start = self.start()
        except (KeyError, ValueError):
            return
        p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"], target=self.cure())
        self.table.set(self.row, 4, f"{self._short(p.cure_end.date())} {p.cure_end:%H:%M}")
        warn = []
        if p.extended:
            warn.append(f"снятие в нерабочее время -> {p.cure_hours:g} ч")
        if start.weekday() not in tp_calc.WORK_DAYS:
            warn.append("ТП в выходной")
        self.warn.configure(text="⚠ " + ", ".join(warn) if warn else "")

    # ------------------------------------------------------------ действия
    def add(self):
        try:
            self.table.get_click_info(None, 0)      # закрыть открытую ячейку
        except ValueError:
            return
        app, db, t = self.app, self.app.db, self.app.current_type
        n, cure = self.count(), self.cure()
        if not t or n < 1 or cure <= 0:
            mb.showerror("План", "Количество и отверждение - положительные числа", parent=app)
            return
        start = self.start()
        if start < datetime.now() - timedelta(hours=1):
            if not mb.askyesno("План", "Это время уже прошло. Всё равно добавить?", parent=app):
                return
        number = f"{t['prefix']}{start:%d%m%Y}"
        values = {"Дата заливки": start.strftime(tp_calc.DATE_FMT)}
        batch = db.batch_by_number(number)
        if batch:                               # на этот день партия уже есть - дополняем
            ids = [db.add_item(batch["id"], values=values, commit=False, status="План")
                   for _ in range(n)]
            db.con.commit()
        else:
            _bid, ids = db.create_batch(t["id"], number, tp_calc.fmt_dt(start),
                                        n_items=n, values=values, cure_hours=cure)
        db.set_setting("plan_time", self._vals()[1])
        db.set_setting("plan_cure", f"{cure:g}")
        app.refresh(select=ids[0])


def plan_menu(app, event, item_id):
    """Правый клик по плитке запланированной партии."""
    db = app.db
    it = db.item(item_id)
    batch = db.batch(it["batch_id"])
    t = db.type_row(it["type_id"])
    start = tp_calc.parse_dt(batch["tp_start"])
    menu = tk.Menu(app, tearoff=0)

    def start_at(ns):
        """Запланированная партия -> активная: начало ТП = ns, номер по фактической дате."""
        import lifecycle as lc
        plan_ids = [x["id"] for x in db.items(batch_id=batch["id"]) if x["status"] == lc.PLAN]
        dest = db.move_batch(batch["id"], f"{t['prefix']}{ns:%d%m%Y}", tp_calc.fmt_dt(ns),
                             ns.strftime(tp_calc.DATE_FMT))
        for x in plan_ids:                 # все изделия плана партии -> «В работе»
            lc.change_status(db, x, lc.WORK, when=ns)
        db.log("старт ТП", db.batch(dest)["number"], "tp_start", "", tp_calc.fmt_dt(ns))
        db.con.commit()
        app.refresh(select=item_id)

    def start_now():
        now = datetime.now().replace(second=0, microsecond=0)
        start_at(now.replace(minute=now.minute - now.minute % 5))

    def start_pick():
        from date_picker import DatePicker
        DatePicker(app, event.x_root, event.y_root, tp_calc.fmt_dt(datetime.now()),
                   with_time=True, allow_clear=False,
                   on_pick=lambda text: tp_calc.parse_dt(text) and start_at(tp_calc.parse_dt(text)))

    menu.add_command(label="▶ В работу: начать ТП сейчас (вся партия)", command=start_now)
    menu.add_command(label="▶ В работу: начать ТП… (дата и время)", command=start_pick)
    menu.add_separator()
    move = tk.Menu(menu, tearoff=0)
    for d in upcoming_days(15):
        new_start = datetime.combine(d, start.time() if start else time(9))

        def do_move(ns=new_start):
            db.move_batch(batch["id"], f"{t['prefix']}{ns:%d%m%Y}", tp_calc.fmt_dt(ns),
                          ns.strftime(tp_calc.DATE_FMT))
            app.refresh(select=item_id)
        mark = "  (выходной)" if d.weekday() not in tp_calc.WORK_DAYS else ""
        move.add_command(label=day_label(d) + mark, command=do_move)
    menu.add_cascade(label=f"Перенести партию {batch['number']} на", menu=move)

    def remove():
        if mb.askyesno("План", f"Убрать {it['number']} из плана?", parent=app):
            db.delete_item(item_id)
            app.selected_item_id = None
            app.refresh()
    menu.add_command(label=f"Убрать {it['number']} из плана", command=remove)
    menu.add_separator()
    import item_table
    menu.add_command(label="Расширенные параметры…",
                     command=lambda: item_table.ExtraParams(app, item_id))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()
