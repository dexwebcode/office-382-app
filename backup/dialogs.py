# -*- coding: utf-8 -*-
"""Окна: пароль, новая партия, редактор типа, деление, карточка «?», полная таблица."""

import tkinter as tk
import tkinter.filedialog
from datetime import datetime
from pathlib import Path
from tkinter import ttk, messagebox as mb

import customtkinter

import tp_calc
from db import FIELD_TYPES, CALC_FIELDS, GROUP_TITLES, guess_group
from files_to_ui.editable_table import EditableTabel


def _toplevel(master, title, size):
    win = customtkinter.CTkToplevel(master)
    win.title(title)
    win.geometry(size)
    win.transient(master)
    win.after(50, win.grab_set)          # модальность после отрисовки
    win.after(60, win.lift)
    return win


# ------------------------------------------------------------------ пароль
def ask_password(app, reason="") -> bool:
    """True, если введён верный пароль. Неверный - сообщение и False."""
    dialog = customtkinter.CTkInputDialog(title="Пароль",
                                          text=f"{reason}\nВведите пароль:".strip())
    dialog.after(20, lambda: dialog._entry.configure(show="*"))
    value = dialog.get_input()
    if value is None:
        return False
    if app.db.check_password(value):
        return True
    mb.showerror("Пароль", "Неверный пароль", parent=app)
    return False


# ------------------------------------------------------------ новая партия
class NewBatchDialog:
    """Тип, дата и время начала ТП (раздельно), число изделий, отверждение, марка.
    Ответственный и температура сюда не входят: ответственный - в таблице,
    температура 85 °C по умолчанию (ПКМ -> Расширенные параметры)."""

    TIMES = [f"{h:02d}:{m:02d}" for h in range(6, 22) for m in (0, 30)]

    def __init__(self, app):
        from date_picker import pick_for_widget
        self.app, db = app, app.db
        self.win = win = _toplevel(app, "Новая партия", "560x430")
        self.types = {t["name"]: t for t in db.types()}
        if not self.types:
            mb.showinfo("Новая партия", "Сначала создайте тип изделия", parent=app)
            win.destroy()
            return
        grid = customtkinter.CTkFrame(win)
        grid.pack(fill="both", expand=True, padx=12, pady=12)
        grid.columnconfigure(1, weight=1)
        row = 0

        def add(label, widget, **kw):
            nonlocal row
            customtkinter.CTkLabel(grid, text=label, anchor="w").grid(
                row=row, column=0, sticky="w", padx=8, pady=5)
            widget.grid(row=row, column=1, sticky=kw.get("sticky", "ew"), padx=8, pady=5)
            row += 1
            return widget

        current = app.current_type["name"] if app.current_type else next(iter(self.types))
        self.type_var = add("Тип изделия", customtkinter.CTkOptionMenu(
            grid, values=list(self.types), command=lambda _v: self.update()))
        self.type_var.set(current)

        today = datetime.now().strftime(tp_calc.DATE_FMT)
        self.date_btn = add("Дата начала ТП", customtkinter.CTkButton(
            grid, text="📅 " + today, anchor="w",
            command=lambda: pick_for_widget(self.date_btn, self.date, False, self._set_date)))
        self.date = today
        self.time = add("Время начала ТП", customtkinter.CTkOptionMenu(
            grid, values=self.TIMES, width=110, command=lambda _v: self.update()), sticky="w")
        self.time.set(db.get_setting("plan_time", "09:00") or "09:00")
        self.count = add("Изделий в партии", customtkinter.CTkEntry(grid, width=110), sticky="w")
        self.count.insert(0, "2")
        self.cure = add("Отверждение, ч", customtkinter.CTkEntry(grid, width=110), sticky="w")
        self.cure.insert(0, db.get_setting("plan_cure", "150") or "150")
        self.cure.bind("<KeyRelease>", lambda _e: self.update())
        recipes = [""] + db.ref_names("марка")
        self.recipe = add("Марка", customtkinter.CTkOptionMenu(grid, values=recipes))
        self.recipe.set("")
        self.number = add("Номер партии", customtkinter.CTkEntry(grid))
        self.preview = customtkinter.CTkLabel(grid, text="", justify="left", anchor="w")
        self.preview.grid(row=row, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        # красный текст переносится по текущей ширине окна
        grid.bind("<Configure>", lambda e: self.preview.configure(wraplength=max(200, e.width - 30)))
        customtkinter.CTkButton(win, text="Создать", command=self.create).pack(pady=(0, 12))
        self.update()

    def _set_date(self, text):
        if text:
            self.date = text
            self.date_btn.configure(text="📅 " + text)
            self.update()

    def _start(self):
        return tp_calc.parse_dt(f"{self.date} {self.time.get()}")

    def _cure(self):
        try:
            return float(self.cure.get().replace(",", "."))
        except (ValueError, AttributeError):
            return 150.0

    def update(self):
        t = self.types[self.type_var.get()]
        start = self._start()
        if start is None:
            self.preview.configure(text="Дата начала ТП не распознана", text_color="#C00000")
            return
        p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"], target=self._cure())
        self.number.delete(0, tk.END)
        self.number.insert(0, f"{t['prefix']}{start:%d%m%Y}")
        text = (f"Окончание ТП / начало отверждения: {tp_calc.fmt_dt(p.cure_start)}\n"
                f"Снятие с отверждения: {tp_calc.fmt_dt(p.cure_end)}  ({p.cure_hours:g} ч)")
        color = None
        if p.extended:
            text += ("\n⚠ Снятие попадает на нерабочее время - отверждение удлинится до "
                     f"{p.cure_hours:g} ч. Сдвиньте начало ТП, если нужно.")
            color = "#C00000"
        if start.weekday() not in tp_calc.WORK_DAYS:
            text += "\n⚠ Начало ТП приходится на выходной."
            color = "#C00000"
        self.preview.configure(text=text, text_color=color or ("black", "white"))

    def create(self):
        db, t = self.app.db, self.types[self.type_var.get()]
        start = self._start()
        try:
            n = int(self.count.get())
        except ValueError:
            n = 0
        if start is None or n < 1:
            mb.showerror("Новая партия", "Проверьте дату, время и число изделий", parent=self.win)
            return
        number = self.number.get().strip()
        if db.batch_by_number(number):
            mb.showerror("Новая партия", f"Партия {number} уже есть", parent=self.win)
            return
        values = {"Дата заливки": start.strftime(tp_calc.DATE_FMT)}
        _bid, ids = db.create_batch(t["id"], number, tp_calc.fmt_dt(start),
                                    recipe=self.recipe.get().strip(),
                                    n_items=n, values=values, cure_hours=self._cure())
        db.set_setting("plan_time", self.time.get())
        self.win.destroy()
        self.app.refresh(select=ids[0])


# ----------------------------------------------------------- редактор типа
class TypeEditor:
    """Конструктор типа изделия: шаблон ТП и набор колонок."""

    def __init__(self, app, type_row=None):
        self.app, self.type_row = app, type_row
        self.win = win = _toplevel(app, "Тип изделия", "1040x660")
        head = customtkinter.CTkFrame(win)
        head.pack(fill="x", padx=12, pady=(12, 4))
        self.entries = {}
        for i, (key, label, default) in enumerate([
                ("name", "Название", ""), ("prefix", "Префикс номера", ""),
                ("tp_hours", "ТП, ч", "8"), ("cure_min", "Отверждение мин, ч", "140"),
                ("cure_max", "Отверждение макс, ч", "150"),
                ("nominal_mass", "Расчётная масса, г", "")]):
            customtkinter.CTkLabel(head, text=label).grid(row=0, column=i, padx=4)
            e = customtkinter.CTkEntry(head, width=130)
            value = type_row[key] if type_row and type_row[key] is not None else default
            e.insert(0, str(value))
            e.grid(row=1, column=i, padx=4, pady=(0, 6))
            self.entries[key] = e

        # деление - свойство шаблона: на какие типы делится и как называются части
        split = customtkinter.CTkFrame(win)
        split.pack(fill="x", padx=12, pady=(0, 6))
        customtkinter.CTkLabel(split, text="Делится на:").pack(side="left", padx=(8, 6))
        current = {n.strip() for n in ((type_row["split_into"] if type_row else "") or "").split(",")}
        names = [t["name"] for t in app.db.types()]
        if not type_row:
            names.append("(этот же тип)")
        self.split_vars = {}
        for n in names:
            v = customtkinter.BooleanVar(value=n in current)
            customtkinter.CTkCheckBox(split, text=n, variable=v, width=20).pack(side="left", padx=4)
            self.split_vars[n] = v
        customtkinter.CTkLabel(split, text="   Части при делении (через ;):").pack(side="left")
        self.part_labels = customtkinter.CTkEntry(split, width=140, placeholder_text="Верх;Низ")
        if type_row and type_row["part_labels"]:
            self.part_labels.insert(0, type_row["part_labels"])
        self.part_labels.pack(side="left", padx=6)

        cols = customtkinter.CTkFrame(win, fg_color="transparent")
        cols.pack(fill="x", padx=12)
        for i, (text, w) in enumerate([("Колонка", 230), ("Тип данных", 130),
                                       ("Ед.", 60), ("Варианты списка (через ;)", 170),
                                       ("Вкладка", 130), ("Расчёт", 110), ("Плитка", 60)]):
            customtkinter.CTkLabel(cols, text=text, width=w).grid(row=0, column=i, padx=2)
        self.rows_frame = customtkinter.CTkScrollableFrame(win, height=360)
        self.rows_frame.pack(fill="both", expand=True, padx=12, pady=4)
        self.rows = []
        fields = app.db.fields(type_row["id"]) if type_row else []
        if not fields:
            fields = [{"name": n, "data_type": d, "unit": u, "choices": "", "calc": c,
                       "on_tile": t}
                      for n, d, u, c, t in [
                          ("Дата заливки", "дата", "", "", 0),
                          ("Начало отверждения", "дата-время", "", "cure_start", 0),
                          ("Конец отверждения", "дата-время", "", "cure_end", 1),
                          ("Отверждение, часов", "число", "ч", "cure_hours", 0),
                          ("Температура", "число", "°C", "", 0),
                          ("Масса топлива", "число", "г", "", 1),
                          ("Дата сборки", "дата", "", "", 0),
                          ("Дата отгрузки", "дата", "", "", 0),
                          ("Дата испытания", "дата", "", "", 0),
                          ("Ответственный", "ответственный", "", "", 0),
                          ("Марка", "марка", "", "", 0),
                          ("% от расчётного", "число", "%", "pct_nominal", 0),
                          ("% итогового недовеса", "число", "%", "pct_short", 0),
                          ("Примечание", "текст", "", "", 0)]]
        for f in fields:
            self.add_row(dict(f))
        bottom = customtkinter.CTkFrame(win, fg_color="transparent")
        bottom.pack(fill="x", padx=12, pady=10)
        customtkinter.CTkButton(bottom, text="+ Колонка", width=120,
                                command=lambda: self.add_row({})).pack(side="left")
        customtkinter.CTkButton(bottom, text="Сохранить тип",
                                command=self.save).pack(side="right")

    def add_row(self, f):
        r = len(self.rows)
        widgets = {}
        e = customtkinter.CTkEntry(self.rows_frame, width=230)
        e.insert(0, f.get("name", ""))
        e.grid(row=r, column=0, padx=2, pady=2)
        widgets["name"] = e
        o = customtkinter.CTkOptionMenu(self.rows_frame, values=FIELD_TYPES, width=130)
        o.set(f.get("data_type", "текст"))
        o.grid(row=r, column=1, padx=2)
        widgets["data_type"] = o
        for col, key, w in ((2, "unit", 60), (3, "choices", 170)):
            e = customtkinter.CTkEntry(self.rows_frame, width=w)
            e.insert(0, f.get(key, "") or "")
            e.grid(row=r, column=col, padx=2)
            widgets[key] = e
        g = customtkinter.CTkOptionMenu(self.rows_frame, values=list(GROUP_TITLES.values()),
                                        width=130)
        g.set(GROUP_TITLES[f.get("grp") or guess_group(f.get("name", "") or "")])
        g.grid(row=r, column=4, padx=2)
        widgets["grp"] = g
        c = customtkinter.CTkOptionMenu(self.rows_frame, values=["", *CALC_FIELDS], width=110)
        c.set(f.get("calc", "") or "")
        c.grid(row=r, column=5, padx=2)
        widgets["calc"] = c
        v = customtkinter.BooleanVar(value=bool(f.get("on_tile", 0)))
        customtkinter.CTkCheckBox(self.rows_frame, text="", variable=v, width=60).grid(
            row=r, column=6)
        widgets["on_tile"] = v
        self.rows.append(widgets)

    def save(self):
        db, e = self.app.db, self.entries
        name, prefix = e["name"].get().strip(), e["prefix"].get().strip()
        try:
            nums = [float(e[k].get()) for k in ("tp_hours", "cure_min", "cure_max")]
            mass = float(e["nominal_mass"].get()) if e["nominal_mass"].get().strip() else None
        except ValueError:
            mb.showerror("Тип изделия", "Часы и масса - числа", parent=self.win)
            return
        if not name or not prefix:
            mb.showerror("Тип изделия", "Нужны название и префикс", parent=self.win)
            return
        fields = []
        for w in self.rows:
            fname = w["name"].get().strip()
            if fname:
                fields.append({"name": fname, "data_type": w["data_type"].get(),
                               "unit": w["unit"].get().strip(),
                               "choices": w["choices"].get().strip(),
                               "calc": w["calc"].get(), "on_tile": w["on_tile"].get(),
                               "grp": {v: k for k, v in GROUP_TITLES.items()}[w["grp"].get()]})
        split_into = ", ".join(name if n == "(этот же тип)" else n
                               for n, v in self.split_vars.items() if v.get())
        labels = ";".join(x.strip() for x in self.part_labels.get().split(";") if x.strip())
        type_id = db.save_type(name, prefix, *nums, fields, nominal_mass=mass,
                               type_id=self.type_row["id"] if self.type_row else None,
                               split_into=split_into, part_labels=labels)
        self.win.destroy()
        self.app.refresh_types(select=type_id)


# ----------------------------------------------------------------- деление
class SplitDialog:
    """
    Деление изделия на части:
      * на другой тип - напр. Подельник -> 2 Луня (новая партия по дате деления);
      * на тот же тип - залитая Лунь-заготовка распиливается на верх и низ
        (части остаются в партии заготовки: <номер>.В, <номер>.Н).
    """

    def __init__(self, app, item_id):
        from date_picker import pick_for_widget
        self.app, self.item_id = app, item_id
        db = app.db
        self.parent = parent = db.item(item_id)
        self.win = win = _toplevel(app, f"Деление {parent['number']}", "520x320")
        # только типы, заданные в шаблоне («Делится на»)
        self.types = {t["name"]: t for t, why in db.split_options(item_id) if not why}
        if not self.types:
            mb.showinfo("Деление", "\n".join(f"на {t['name']}: {w}"
                                             for t, w in db.split_options(item_id)), parent=app)
            win.destroy()
            return
        frame = customtkinter.CTkFrame(win)
        frame.pack(fill="both", expand=True, padx=12, pady=12)
        frame.columnconfigure(1, weight=1)
        default = next(iter(self.types))
        customtkinter.CTkLabel(frame, text="Тип частей").grid(row=0, column=0, padx=8, pady=6, sticky="w")
        self.type_var = customtkinter.CTkOptionMenu(frame, values=list(self.types),
                                                    command=lambda _v: self.update())
        self.type_var.set(default)
        self.type_var.grid(row=0, column=1, sticky="ew", padx=8)
        customtkinter.CTkLabel(frame, text="Количество").grid(row=1, column=0, padx=8, pady=6, sticky="w")
        self.count = customtkinter.CTkOptionMenu(frame, values=["2", "3", "4", "5", "6"],
                                                 width=80, command=lambda _v: self.update())
        self.count.set(str(max(2, len(db.part_labels(self.types[default]["id"])))))
        self.count.grid(row=1, column=1, sticky="w", padx=8)
        customtkinter.CTkLabel(frame, text="Дата деления").grid(row=2, column=0, padx=8, pady=6, sticky="w")
        self.date = datetime.now().strftime(tp_calc.DATE_FMT)
        self.date_btn = customtkinter.CTkButton(
            frame, text="📅 " + self.date, anchor="w",
            command=lambda: pick_for_widget(self.date_btn, self.date, False, self._set_date))
        self.date_btn.grid(row=2, column=1, sticky="ew", padx=8)
        self.result = customtkinter.CTkLabel(frame, text="", justify="left", anchor="w",
                                             text_color="gray60")
        self.result.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=(10, 0))
        frame.bind("<Configure>", lambda e: self.result.configure(wraplength=max(200, e.width - 30)))
        customtkinter.CTkButton(win, text="Разделить", command=self.split).pack(pady=(0, 12))
        self.update()

    def _set_date(self, text):
        if text:
            self.date = text
            self.date_btn.configure(text="📅 " + text)
            self.update()

    def _plan(self):
        t = self.types[self.type_var.get()]
        n = int(self.count.get())
        d = tp_calc.parse_dt(self.date)
        same = t["id"] == self.parent["type_id"]
        labels = self.app.db.part_labels(t["id"])
        if same:
            ini = [lb[0].upper() for lb in labels]
            suf = ini[:n] if labels and n <= len(labels) and len(set(ini[:n])) == n \
                else [str(k + 1) for k in range(n)]
            names = [f"{self.parent['number']}.{s}" for s in suf]
            if labels:
                names = [f"{nm} ({labels[k % len(labels)]})" for k, nm in enumerate(names)]
            return same, None, names
        batch = f"{t['prefix']}{d:%d%m%Y}" if d else ""
        b = self.app.db.batch_by_number(batch)
        taken = {r["number"] for r in self.app.db.q("SELECT number FROM item WHERE batch_id=?",
                                                    b["id"])} if b else set()
        names, k = [], 1
        while len(names) < n:
            if f"{batch}.{k:02d}" not in taken:
                lb = f" ({labels[len(names) % len(labels)]})" if labels else ""
                names.append(f"{batch}.{k:02d}{lb}")
            k += 1
        return same, batch, names

    def update(self):
        same, batch, names = self._plan()
        vals = self.app.db.values(self.item_id)
        inherit = ", ".join(f"{k}: {vals[k]}" for k in ("Дата заливки", "Марка") if vals.get(k))
        exists = not same and self.app.db.batch_by_number(batch)
        text = ("Распил заготовки - части остаются в её партии:\n" if same else
                (f"Части добавятся в партию {batch}:\n" if exists else
                 f"Части - новая партия {batch}:\n")) + "  " + ", ".join(names)
        text += f"\nОт предка: {inherit or 'нет данных'}. Массы вводятся у каждой части."
        self.result.configure(text=text)

    def split(self):
        same, batch, _names = self._plan()
        ids = self.app.db.split_item(self.item_id, self.types[self.type_var.get()]["id"],
                                     batch, int(self.count.get()), split_date=self.date)
        self.win.destroy()
        self.app.refresh(select=ids[0])


# ------------------------------------------------------------- карточка «?»
class InfoWindow:

    def __init__(self, app, item_id):
        db = app.db
        it = db.item(item_id)
        batch = db.batch(it["batch_id"])
        t = db.one("SELECT * FROM item_type WHERE id=?", it["type_id"])
        win = _toplevel(app, f"Изделие {it['number']}", "640x640")
        box = customtkinter.CTkTextbox(win, wrap="word", font=("Consolas", 13))
        box.pack(fill="both", expand=True, padx=10, pady=10)
        lines = [f"ИЗДЕЛИЕ  {it['number']}      тип: {t['name']}",
                 f"Статус: {it['status']}" + ("   (в работе)" if it["in_work"] else ""),
                 "", f"ПАРТИЯ  {batch['number']}",
                 f"  Рецептура: {batch['recipe'] or '-'}",
                 f"  Изделий в партии: {len(db.items(batch_id=batch['id']))}"]
        start = tp_calc.parse_dt(batch["tp_start"])
        if start:
            p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"],
                             target=batch["cure_hours"])
            lines += ["", "ТП (расчёт)",
                      f"  Начало ТП:           {tp_calc.fmt_dt(p.tp_start)}",
                      f"  Начало отверждения:  {tp_calc.fmt_dt(p.cure_start)}",
                      f"  Конец отверждения:   {tp_calc.fmt_dt(p.cure_end)}  "
                      f"({p.cure_hours:g} ч{', удлинено' if p.extended else ''})",
                      f"  Подстатус сейчас:    {p.substatus()}"]
        chain, tree = db.lineage(item_id)
        lines += ["", "ПРОИСХОЖДЕНИЕ"]
        if chain:
            lines.append("  " + " → ".join(c["number"] for c in chain) + f" → {it['number']}")
        else:
            lines.append("  исходное изделие")

        def walk(nodes, depth):
            for child, sub in nodes:
                lines.append("  " + "   " * depth + f"└ {child['number']}  [{child['status']}]")
                walk(sub, depth + 1)
        if tree:
            lines.append("  Потомки:")
            walk(tree, 1)
        lines += ["", "ЗНАЧЕНИЯ"]
        for f in db.fields(it["type_id"]):
            v = db.values(item_id).get(f["name"], "")
            if v:
                lines.append(f"  {f['name']}: {v} {f['unit'] or ''}".rstrip())
        lines += ["", "ЖУРНАЛ"]
        for h in db.history(it["number"])[:40]:
            change = f"{h['field']}: {h['old']} → {h['new']}" if h["field"] else h["new"]
            lines.append(f"  {h['ts'].replace('T', ' ')}  {h['action']}  {change}")
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")


# ---------------------------------------------------------- полная таблица
class FullTableWindow:
    """Все изделия выбранного типа, все графы (включая скрытые), правка и удаление 🔒."""

    def __init__(self, app):
        self.app = app
        self.win = win = _toplevel(app, "Полная таблица", "1500x700")
        bar = customtkinter.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=8, pady=6)
        self.types = {t["name"]: t for t in app.db.types()}
        self.type_var = customtkinter.CTkOptionMenu(bar, values=list(self.types),
                                                    command=lambda _v: self.fill())
        if app.current_type:
            self.type_var.set(app.current_type["name"])
        self.type_var.pack(side="left")
        customtkinter.CTkButton(bar, text="Удалить строку", width=140,
                                command=self.delete_row).pack(side="left", padx=6)
        self.holder = customtkinter.CTkFrame(win)
        self.holder.pack_propagate(False)
        self.holder.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.tabs = None
        self.fill()

    def fill(self):
        import item_table
        if self.tabs is not None:
            self.tabs.destroy()
        t = self.types[self.type_var.get()]
        self.tabs = item_table.ItemTabs(self.holder, self.app, t,
                                        self.app.db.items(type_id=t["id"]),
                                        include_hidden=True)
        self.tabs.pack(fill="both", expand=True)

    def delete_row(self):
        item_id = self.tabs.selected_item_id()
        if not item_id:
            return
        number = self.app.db.item(item_id)["number"]
        if mb.askyesno("Удаление", f"Удалить {number}?", parent=self.win):
            self.app.db.delete_item(item_id)
            self.fill()
            self.app.refresh()


# --------------------------------------------------------------- настройки
def apply_holidays(db):
    """Праздники из настроек -> календарь расчёта ТП."""
    tp_calc.HOLIDAYS.clear()
    for part in (db.get_setting("holidays", "") or "").replace(";", ",").split(","):
        d = tp_calc.parse_dt(part.strip())
        if d:
            tp_calc.HOLIDAYS.add(d.date())


class SettingsDialog:
    """Папка Google Диска, автосинхронизация, праздники, пароль."""

    def __init__(self, app):
        self.app, db = app, app.db
        self.win = win = _toplevel(app, "Настройки", "720x620")
        f = customtkinter.CTkFrame(win)
        f.pack(fill="both", expand=True, padx=12, pady=12)
        f.columnconfigure(1, weight=1)

        def label(r, text):
            customtkinter.CTkLabel(f, text=text, anchor="w").grid(
                row=r, column=0, sticky="w", padx=8, pady=6)

        label(0, "Локальная база (рабочая)")
        customtkinter.CTkLabel(f, text=db.path, anchor="w", text_color="gray50",
                               wraplength=430, justify="left").grid(
            row=0, column=1, columnspan=2, sticky="w", padx=8)

        label(1, "Папка на Google Диске")
        self.folder = customtkinter.CTkEntry(f, placeholder_text=r"G:\Мой диск\Учёт")
        self.folder.insert(0, db.get_setting("drive_folder", "") or "")
        self.folder.grid(row=1, column=1, sticky="ew", padx=8)
        customtkinter.CTkButton(f, text="Обзор", width=80, command=self.browse).grid(
            row=1, column=2, padx=8)

        label(2, "Автосинхронизация, мин (0 - выкл.)")
        self.minutes = customtkinter.CTkEntry(f, width=80)
        self.minutes.insert(0, db.get_setting("autosync_min", "10") or "10")
        self.minutes.grid(row=2, column=1, sticky="w", padx=8)
        customtkinter.CTkLabel(f, text=f"Состояние: {getattr(app, 'sync_text', '') or '-'}",
                               anchor="e", text_color="gray40").grid(
            row=2, column=1, columnspan=2, sticky="e", padx=8)

        customtkinter.CTkLabel(
            f, justify="left", anchor="w", text_color="gray40", wraplength=660,
            text="Работа идёт с локальной базой. При запуске, при закрытии, по таймеру и по "
                 "кнопке «⟳» она сливается с копией на Диске: новые изделия с обеих сторон "
                 "объединяются, при правке одной и той же ячейки остаётся более позднее "
                 "значение, второе пишется в журнал. Резервные копии - в папке backup на Диске "
                 "(30 дней) и файл .bak рядом с локальной базой.").grid(
            row=3, column=0, columnspan=3, sticky="w", padx=8, pady=(4, 12))

        label(4, "Праздники 🔒 (ДД.ММ.ГГГГ через запятую)")
        self.holidays = customtkinter.CTkTextbox(f, height=60)
        self.holidays.insert("1.0", db.get_setting("holidays", "") or "")
        self.holidays.grid(row=4, column=1, columnspan=2, sticky="ew", padx=8)

        label(5, "Смена пароля")
        pw = customtkinter.CTkFrame(f, fg_color="transparent")
        pw.grid(row=5, column=1, columnspan=2, sticky="w", padx=8)
        self.pw_old = customtkinter.CTkEntry(pw, show="*", width=150, placeholder_text="текущий")
        self.pw_new = customtkinter.CTkEntry(pw, show="*", width=150, placeholder_text="новый")
        self.pw_rep = customtkinter.CTkEntry(pw, show="*", width=150, placeholder_text="повтор")
        for e in (self.pw_old, self.pw_new, self.pw_rep):
            e.pack(side="left", padx=(0, 6))

        label(7, "Масштаб интерфейса")
        import ui_scale
        self.scale = customtkinter.CTkOptionMenu(f, values=ui_scale.CHOICES, width=120)
        self.scale.set(db.get_setting("ui_scale", "Авто") or "Авто")
        self.scale.grid(row=7, column=1, sticky="w", padx=8)
        customtkinter.CTkLabel(f, text=f"сейчас {round(ui_scale.K * 100)} %, "
                               "применяется после перезапуска", text_color="gray50").grid(
            row=7, column=1, columnspan=2, sticky="e", padx=8)

        label(6, "Справочники")
        customtkinter.CTkButton(f, text="Марки, ответственные, руководители 🔒", anchor="w",
                                command=lambda: ask_password(app, "Справочники")
                                and RefsEditor(app)).grid(row=6, column=1, sticky="w", padx=8)

        customtkinter.CTkButton(win, text="Сохранить", command=self.save).pack(pady=(0, 12))

    def browse(self):
        path = tk.filedialog.askdirectory(parent=self.win)
        if path:
            self.folder.delete(0, tk.END)
            self.folder.insert(0, path)

    def save(self):
        db = self.app.db
        try:
            minutes = float(self.minutes.get().replace(",", "."))
        except ValueError:
            mb.showerror("Настройки", "Интервал - число минут", parent=self.win)
            return
        folder = self.folder.get().strip()
        if folder and not Path(folder).is_dir():
            if not mb.askyesno("Настройки", f"Папка не найдена:\n{folder}\nСохранить всё равно?",
                               parent=self.win):
                return
        if self.pw_new.get():
            if not db.check_password(self.pw_old.get()):
                mb.showerror("Пароль", "Текущий пароль неверный", parent=self.win)
                return
            if self.pw_new.get() != self.pw_rep.get():
                mb.showerror("Пароль", "Новый пароль и повтор не совпадают", parent=self.win)
                return
            db.change_password(self.pw_new.get())
        db.set_setting("drive_folder", folder)
        db.set_setting("autosync_min", f"{minutes:g}")
        new_holidays = self.holidays.get("1.0", tk.END).strip()
        if new_holidays != (db.get_setting("holidays", "") or "").strip():
            # праздники влияют на конец отверждения - правка только с паролем
            if not ask_password(self.app, "Изменение праздников"):
                return
            db.log("праздники", "настройки", "holidays", db.get_setting("holidays", ""), new_holidays)
        db.set_setting("holidays", new_holidays)
        if self.scale.get() != (db.get_setting("ui_scale", "Авто") or "Авто"):
            db.set_setting("ui_scale", self.scale.get())
            mb.showinfo("Масштаб", "Новый масштаб применится после перезапуска программы.",
                        parent=self.win)
        apply_holidays(db)
        self.win.destroy()
        self.app.refresh(keep_table=True)
        if folder:
            self.app.cmd_sync(quiet=False)


# ------------------------------------------------------------- справочники
class RefsEditor:
    """Марки НЕВА и ответственные - по одному значению в строке, порядок = порядок в списках.
    Хранятся в общей БД и уходят на другие компьютеры при синхронизации."""

    KINDS = (("марка", "Марки НЕВА"), ("ответственный", "Ответственные"),
             ("руководитель", "Руководители смены"))

    def __init__(self, app):
        self.app = app
        self.win = win = _toplevel(app, "Справочники", "760x480")
        body = customtkinter.CTkFrame(win)
        body.pack(fill="both", expand=True, padx=12, pady=12)
        self.boxes = {}
        for col, (kind, title) in enumerate(self.KINDS):
            body.columnconfigure(col, weight=1)
            customtkinter.CTkLabel(body, text=title, font=("", 14, "bold")).grid(
                row=0, column=col, pady=(6, 2))
            box = customtkinter.CTkTextbox(body, height=330)
            if kind == "марка":                    # марка; минимум отверждения, ч
                lines = [f"{r['name']}; {r['num']:g}" if r["num"] else r["name"]
                         for r in app.db.refs(kind)]
            else:
                lines = app.db.ref_names(kind)
            box.insert("1.0", "\n".join(lines))
            box.grid(row=1, column=col, sticky="nsew", padx=8)
            self.boxes[kind] = box
        body.rowconfigure(1, weight=1)
        customtkinter.CTkLabel(body, text="По одному значению в строке. Для марки через «;» - "
                               "минимум отверждения, ч (напр. «НЕВА-3.4; 140»); меньше минимума "
                               "конец отверждения ставится только с паролем. Удалённое значение "
                               "пропадёт из списков, но в заполненных ячейках останется.",
                               text_color="gray50", wraplength=500, justify="left").grid(
            row=2, column=0, columnspan=3, sticky="w", padx=8, pady=6)
        customtkinter.CTkButton(win, text="Сохранить", command=self.save).pack(pady=(0, 12))

    def save(self):
        for kind, box in self.boxes.items():
            names, nums = [], {}
            for line in box.get("1.0", tk.END).splitlines():
                if not line.strip():
                    continue
                name, _sep, num = line.partition(";")
                name = name.strip()
                names.append(name)
                if kind == "марка":
                    try:
                        nums[name] = float(num.replace(",", ".")) if num.strip() else 140.0
                    except ValueError:
                        mb.showerror("Справочники", f"Минимум отверждения не число: {line}",
                                     parent=self.win)
                        return
            self.app.db.save_refs(kind, names, nums)
        self.win.destroy()
        self.app.refresh(keep_table=False)
