# -*- coding: utf-8 -*-
"""Окна Qt-версии: новая партия, тип, деление, карточка «?», полная таблица,
настройки, справочники, расширенные параметры, выбор типа."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QComboBox, QPushButton, QCheckBox, QPlainTextEdit, QMessageBox,
                               QScrollArea, QWidget, QFileDialog, QFrame)

import tp_calc
from db import FIELD_TYPES, CALC_FIELDS, GROUP_TITLES, guess_group
from common import ask_password, apply_holidays, card, MUTED, TEXT
from widgets import DatePopup, TimePopup


# дополнительный масштаб поверх масштаба Windows (Qt учитывает его сам)
SCALES = ["Авто", "90 %", "110 %", "125 %", "150 %", "175 %", "200 %"]


def _dlg(app, title, w, h):
    d = QDialog(app)
    d.setWindowTitle(title)
    d.resize(w, h)
    return d


def _date_button(dialog, value, with_time, on_change):
    """Кнопка «📅 дата» - открывает календарь."""
    b = QPushButton("📅 " + value)
    b.setStyleSheet("text-align: left;")
    state = {"v": value}

    def pick():
        def done(text):
            if text:
                state["v"] = text
                b.setText("📅 " + text)
                on_change(text)
        DatePopup(dialog, b.mapToGlobal(b.rect().bottomLeft()), state["v"], with_time, done,
                  allow_clear=False)
    b.clicked.connect(pick)
    return b


class _TimeButton(QPushButton):
    """Кнопка «🕘 09:00» - открывает выбор времени барабанами."""

    def __init__(self, dialog, value, on_change):
        super().__init__("🕘 " + value)
        self.text_value = value
        self.setStyleSheet("text-align: left;")

        def pick():
            from PySide6.QtCore import QRect
            r = QRect(self.mapToGlobal(self.rect().topLeft()), self.size())

            def done(t):
                self.text_value = t
                self.setText("🕘 " + t)
                on_change(t)
            TimePopup(dialog, r, self.text_value, done)
        self.clicked.connect(pick)


# ------------------------------------------------------------ новая партия
class NewBatchDialog(QDialog):
    TIMES = [f"{h:02d}:{m:02d}" for h in range(6, 22) for m in (0, 30)]

    def __init__(self, app):
        super().__init__(app)
        self.app, db = app, app.db
        self.setWindowTitle("Новая партия")
        self.resize(560, 440)
        self.types = {t["name"]: t for t in db.types()}
        box = card(); lay = QVBoxLayout(self); lay.addWidget(box)
        lay.setSizeConstraint(QVBoxLayout.SetMinimumSize)
        g = QGridLayout(box); g.setContentsMargins(16, 16, 16, 16); g.setVerticalSpacing(10); g.setHorizontalSpacing(14)
        r = 0

        def add(label, w):
            nonlocal r
            g.addWidget(QLabel(label), r, 0)
            g.addWidget(w, r, 1)
            r += 1
            return w
        self.type_var = add("Тип изделия", QComboBox())
        self.type_var.addItems(list(self.types))
        if app.current_type:
            self.type_var.setCurrentText(app.current_type["name"])
        self.type_var.currentIndexChanged.connect(lambda _i: self.update())
        self.date = datetime.now().strftime(tp_calc.DATE_FMT)
        add("Дата начала ТП", _date_button(self, self.date, False, self._set_date))
        self.time = add("Время начала ТП", _TimeButton(self, db.get_setting("plan_time", "09:00")
                                                       or "09:00", lambda _t: self.update()))
        self.count = add("Изделий в партии", QLineEdit("2"))
        self.cure = add("Отверждение, ч", QLineEdit(db.get_setting("plan_cure", "150") or "150"))
        self.cure.textChanged.connect(lambda _t: self.update())
        self.recipe = add("Марка", QComboBox())
        self.recipe.addItems([""] + db.ref_names("марка"))
        self.number = add("Номер партии", QLineEdit())
        self.preview = QLabel(""); self.preview.setWordWrap(True)
        g.addWidget(self.preview, r, 0, 1, 2)
        ok = QPushButton("Создать"); ok.clicked.connect(self.create)
        lay.addWidget(ok, 0, Qt.AlignHCenter)
        self.update()

    def _set_date(self, text):
        self.date = text
        self.update()

    def _start(self):
        return tp_calc.parse_dt(f"{self.date} {self.time.text_value}")

    def _cure(self):
        try:
            return float(self.cure.text().replace(",", "."))
        except ValueError:
            return 150.0

    def update(self):
        t = self.types[self.type_var.currentText()]
        start = self._start()
        if start is None:
            self.preview.setText("Дата начала ТП не распознана")
            return
        p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"], target=self._cure())
        self.number.setText(f"{t['prefix']}{start:%d%m%Y}")
        text = (f"Окончание ТП / начало отверждения: {tp_calc.fmt_dt(p.cure_start)}\n"
                f"Снятие с отверждения: {tp_calc.fmt_dt(p.cure_end)}  ({p.cure_hours:g} ч)")
        warn = False
        if p.extended:
            text += ("\n⚠ Снятие попадает на нерабочее время - отверждение удлинится до "
                     f"{p.cure_hours:g} ч. Сдвиньте начало ТП, если нужно.")
            warn = True
        if start.weekday() not in tp_calc.WORK_DAYS:
            text += "\n⚠ Начало ТП приходится на выходной."
            warn = True
        self.preview.setStyleSheet(f"color: {'#E04040' if warn else TEXT};")
        self.preview.setText(text)

    def create(self):
        db, t = self.app.db, self.types[self.type_var.currentText()]
        start = self._start()
        try:
            n = int(self.count.text())
        except ValueError:
            n = 0
        if start is None or n < 1:
            QMessageBox.critical(self, "Новая партия", "Проверьте дату, время и число изделий")
            return
        number = self.number.text().strip()
        if db.batch_by_number(number):
            QMessageBox.critical(self, "Новая партия", f"Партия {number} уже есть")
            return
        values = {"Дата заливки": start.strftime(tp_calc.DATE_FMT)}
        _bid, ids = db.create_batch(t["id"], number, tp_calc.fmt_dt(start),
                                    recipe=self.recipe.currentText().strip(), n_items=n,
                                    values=values, cure_hours=self._cure())
        db.set_setting("plan_time", self.time.text_value)
        self.accept()
        self.app.refresh(select=ids[0])


# ----------------------------------------------------------- редактор типа
class TypeEditor(QDialog):
    def __init__(self, app, type_row=None):
        super().__init__(app)
        self.app, self.type_row = app, type_row
        self.setWindowTitle("Тип изделия")
        self.resize(1260, 700)
        lay = QVBoxLayout(self)
        head = card(); hg = QGridLayout(head); hg.setContentsMargins(10, 8, 10, 8)
        self.entries = {}
        for i, (key, label, default) in enumerate([
                ("name", "Название", ""), ("prefix", "Префикс номера", ""),
                ("tp_hours", "ТП, ч", "8"), ("cure_min", "Отверждение мин, ч", "140"),
                ("cure_max", "Отверждение макс, ч", "150"),
                ("nominal_mass", "Расчётная масса, г", "")]):
            hg.addWidget(QLabel(label), 0, i, Qt.AlignHCenter)
            value = type_row[key] if type_row and type_row[key] is not None else default
            e = QLineEdit(str(value))
            hg.addWidget(e, 1, i)
            self.entries[key] = e
        lay.addWidget(head)
        split = card(); sl = QHBoxLayout(split); sl.setContentsMargins(10, 6, 10, 6)
        sl.addWidget(QLabel("Делится на:"))
        current = {n.strip() for n in ((type_row["split_into"] if type_row else "") or "").split(",")}
        names = [t["name"] for t in app.db.types()]
        if not type_row:
            names.append("(этот же тип)")
        self.split_vars = {}
        for n in names:
            cb = QCheckBox(n); cb.setChecked(n in current)
            sl.addWidget(cb)
            self.split_vars[n] = cb
        sl.addSpacing(16)
        sl.addWidget(QLabel("Части при делении (через ;):"))
        self.part_labels = QLineEdit(type_row["part_labels"] if type_row and type_row["part_labels"] else "")
        self.part_labels.setPlaceholderText("Верх;Низ")
        sl.addWidget(self.part_labels)
        sl.addStretch(1)
        lay.addWidget(split)
        cols = QGridLayout()
        self.WIDTHS = [250, 170, 70, 200, 200, 160, 60]
        for i, (text, w) in enumerate(zip(["Колонка", "Тип данных", "Ед.", "Варианты списка (через ;)",
                                           "Вкладка", "Расчёт", "Плитка"], self.WIDTHS)):
            lb = QLabel(text); lb.setFixedWidth(w); lb.setAlignment(Qt.AlignCenter)
            cols.addWidget(lb, 0, i)
        cols.setColumnStretch(7, 1)
        lay.addLayout(cols)
        self.rows_w = QWidget()
        self.rows_g = QGridLayout(self.rows_w); self.rows_g.setAlignment(Qt.AlignTop)
        self.rows_g.setColumnStretch(7, 1)
        area = QScrollArea(); area.setWidgetResizable(True); area.setWidget(self.rows_w)
        area.setFrameShape(QFrame.NoFrame)
        lay.addWidget(area, 1)
        self.rows = []
        fields = app.db.fields(type_row["id"]) if type_row else []
        if not fields:
            fields = [{"name": n, "data_type": d, "unit": u, "choices": "", "calc": c, "on_tile": t}
                      for n, d, u, c, t in [
                          ("Дата заливки", "дата", "", "", 0),
                          ("Начало отверждения", "дата-время", "", "cure_start", 0),
                          ("Конец отверждения", "дата-время", "", "cure_end", 1),
                          ("Отверждение, часов", "число", "ч", "cure_hours", 0),
                          ("Температура", "число", "°C", "", 0),
                          ("Масса топлива", "число", "г", "", 1),
                          ("Дата сборки", "дата", "", "", 0), ("Дата отгрузки", "дата", "", "", 0),
                          ("Дата испытания", "дата", "", "", 0),
                          ("Ответственный", "ответственный", "", "", 0), ("Марка", "марка", "", "", 0),
                          ("% от расчётного", "число", "%", "pct_nominal", 0),
                          ("% итогового недовеса", "число", "%", "pct_short", 0),
                          ("Примечание", "текст", "", "", 0)]]
        for f in fields:
            self.add_row(dict(f))
        bottom = QHBoxLayout()
        b = QPushButton("+ Колонка"); b.clicked.connect(lambda: self.add_row({}))
        bottom.addWidget(b); bottom.addStretch(1)
        s = QPushButton("Сохранить тип"); s.clicked.connect(self.save)
        bottom.addWidget(s)
        lay.addLayout(bottom)

    def add_row(self, f):
        r = len(self.rows)
        w = {}
        e = QLineEdit(f.get("name", "") or ""); w["name"] = e
        o = QComboBox(); o.addItems(FIELD_TYPES); o.setCurrentText(f.get("data_type", "текст"))
        w["data_type"] = o
        w["unit"] = QLineEdit(f.get("unit", "") or "")
        w["choices"] = QLineEdit(f.get("choices", "") or "")
        g = QComboBox(); g.addItems(list(GROUP_TITLES.values()))
        g.setCurrentText(GROUP_TITLES[f.get("grp") or guess_group(f.get("name", "") or "")])
        w["grp"] = g
        c = QComboBox(); c.addItems(["", *CALC_FIELDS]); c.setCurrentText(f.get("calc", "") or "")
        w["calc"] = c
        t = QCheckBox(); t.setChecked(bool(f.get("on_tile", 0))); w["on_tile"] = t
        for col, key in enumerate(("name", "data_type", "unit", "choices", "grp", "calc", "on_tile")):
            w[key].setFixedWidth(self.WIDTHS[col]) if key != "on_tile" else None
            self.rows_g.addWidget(w[key], r, col, Qt.AlignHCenter if key == "on_tile" else Qt.Alignment())
        self.rows.append(w)

    def save(self):
        db, e = self.app.db, self.entries
        name, prefix = e["name"].text().strip(), e["prefix"].text().strip()
        try:
            nums = [float(e[k].text()) for k in ("tp_hours", "cure_min", "cure_max")]
            mass = float(e["nominal_mass"].text()) if e["nominal_mass"].text().strip() else None
        except ValueError:
            QMessageBox.critical(self, "Тип изделия", "Часы и масса - числа")
            return
        if not name or not prefix:
            QMessageBox.critical(self, "Тип изделия", "Нужны название и префикс")
            return
        back = {v: k for k, v in GROUP_TITLES.items()}
        fields = [{"name": w["name"].text().strip(), "data_type": w["data_type"].currentText(),
                   "unit": w["unit"].text().strip(), "choices": w["choices"].text().strip(),
                   "calc": w["calc"].currentText(), "on_tile": w["on_tile"].isChecked(),
                   "grp": back[w["grp"].currentText()]}
                  for w in self.rows if w["name"].text().strip()]
        split_into = ", ".join(name if n == "(этот же тип)" else n
                               for n, cb in self.split_vars.items() if cb.isChecked())
        labels = ";".join(x.strip() for x in self.part_labels.text().split(";") if x.strip())
        type_id = db.save_type(name, prefix, *nums, fields, nominal_mass=mass,
                               type_id=self.type_row["id"] if self.type_row else None,
                               split_into=split_into, part_labels=labels)
        self.accept()
        self.app.refresh_types(select=type_id)


class TypeChooser(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.setWindowTitle("Типы изделий")
        lay = QVBoxLayout(self)
        self.menu = QComboBox(); self.menu.addItems(["Новый тип"] + [t["name"] for t in app.db.types()])
        lay.addWidget(self.menu)
        b = QPushButton("Открыть"); lay.addWidget(b, 0, Qt.AlignHCenter)

        def go():
            choice = self.menu.currentText()
            self.accept()
            TypeEditor(app, None if choice == "Новый тип" else app.db.type_by_name(choice)).exec()
        b.clicked.connect(go)


# ----------------------------------------------------------------- деление
class SplitDialog(QDialog):
    def __init__(self, app, item_id, target_type_id=None):
        super().__init__(app)
        self.app, self.item_id = app, item_id
        db = app.db
        self.parent_it = parent = db.item(item_id)
        self.setWindowTitle(f"Деление {parent['number']}")
        self.resize(540, 330)
        # только разрешённые варианты (запреты видны в меню ПКМ с причиной)
        self.types = {t["name"]: t for t, why in db.split_options(item_id) if not why}
        box = card(); lay = QVBoxLayout(self); lay.addWidget(box)
        lay.setSizeConstraint(QVBoxLayout.SetMinimumSize)
        g = QGridLayout(box); g.setContentsMargins(16, 16, 16, 16); g.setVerticalSpacing(10); g.setHorizontalSpacing(14)
        default = next(iter(self.types))
        g.addWidget(QLabel("Тип частей"), 0, 0)
        self.type_var = QComboBox(); self.type_var.addItems(list(self.types))
        for name, t in self.types.items():
            if t["id"] == target_type_id:
                self.type_var.setCurrentText(name)
        self.type_var.currentIndexChanged.connect(lambda _i: self.update())
        g.addWidget(self.type_var, 0, 1)
        g.addWidget(QLabel("Количество"), 1, 0)
        self.count = QComboBox(); self.count.addItems(["2", "3", "4", "5", "6"])
        self.count.setCurrentText(str(max(2, len(db.part_labels(self.types[default]["id"])))))
        self.count.currentIndexChanged.connect(lambda _i: self.update())
        g.addWidget(self.count, 1, 1, Qt.AlignLeft)
        g.addWidget(QLabel("Дата деления"), 2, 0)
        self.date = datetime.now().strftime(tp_calc.DATE_FMT)
        g.addWidget(_date_button(self, self.date, False, self._set_date), 2, 1)
        self.result = QLabel(""); self.result.setWordWrap(True)
        self.result.setStyleSheet(f"color: {MUTED};")
        g.addWidget(self.result, 3, 0, 1, 2)
        b = QPushButton("Разделить"); b.clicked.connect(self.split)
        lay.addWidget(b, 0, Qt.AlignHCenter)
        self.update()

    def _set_date(self, text):
        self.date = text
        self.update()

    def _plan(self):
        db = self.app.db
        t = self.types[self.type_var.currentText()]
        n = int(self.count.currentText())
        d = tp_calc.parse_dt(self.date)
        same = t["id"] == self.parent_it["type_id"]
        labels = db.part_labels(t["id"])
        if same:
            ini = [lb[0].upper() for lb in labels]
            suf = ini[:n] if labels and n <= len(labels) and len(set(ini[:n])) == n \
                else [str(k + 1) for k in range(n)]
            names = [f"{self.parent_it['number']}.{s}" for s in suf]
            if labels:
                names = [f"{nm} ({labels[k % len(labels)]})" for k, nm in enumerate(names)]
            return same, None, names
        batch = f"{t['prefix']}{d:%d%m%Y}" if d else ""
        b = db.batch_by_number(batch)
        taken = {r["number"] for r in db.q("SELECT number FROM item WHERE batch_id=?", b["id"])} \
            if b else set()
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
        self.result.setText(text)

    def split(self):
        same, batch, _n = self._plan()
        ids = self.app.db.split_item(self.item_id, self.types[self.type_var.currentText()]["id"],
                                     batch, int(self.count.currentText()), split_date=self.date)
        self.accept()
        self.app.refresh(select=ids[0])


# ------------------------------------------------------------- карточка «?»
class InfoWindow(QDialog):
    def __init__(self, app, item_id):
        super().__init__(app)
        db = app.db
        it = db.item(item_id)
        batch = db.batch(it["batch_id"])
        t = db.one("SELECT * FROM item_type WHERE id=?", it["type_id"])
        self.setWindowTitle(f"Изделие {it['number']}")
        self.resize(680, 680)
        lay = QVBoxLayout(self)
        box = QPlainTextEdit(); box.setReadOnly(True)
        f = QFont("Consolas"); f.setStyleHint(QFont.Monospace); f.setPointSizeF(10)
        box.setFont(f)
        lay.addWidget(box)
        lines = [f"ИЗДЕЛИЕ  {it['number']}      тип: {t['name']}",
                 f"Статус: {it['status']}" + ("   (в работе)" if it["in_work"] else ""),
                 "", f"ПАРТИЯ  {batch['number']}",
                 f"  Рецептура: {batch['recipe'] or '-'}",
                 f"  Изделий в партии: {len(db.items(batch_id=batch['id']))}"]
        start = tp_calc.parse_dt(batch["tp_start"])
        if start:
            p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"], target=batch["cure_hours"])
            lines += ["", "ТП (расчёт)",
                      f"  Начало ТП:           {tp_calc.fmt_dt(p.tp_start)}",
                      f"  Начало отверждения:  {tp_calc.fmt_dt(p.cure_start)}",
                      f"  Конец отверждения:   {tp_calc.fmt_dt(p.cure_end)}  "
                      f"({p.cure_hours:g} ч{', удлинено' if p.extended else ''})",
                      f"  Подстатус сейчас:    {p.substatus()}"]
        chain, tree = db.lineage(item_id)
        lines += ["", "ПРОИСХОЖДЕНИЕ"]
        lines.append("  " + " → ".join(c["number"] for c in chain) + f" → {it['number']}"
                     if chain else "  исходное изделие")

        def walk(nodes, depth):
            for child, sub in nodes:
                lines.append("  " + "   " * depth + f"└ {child['number']}  [{child['status']}]")
                walk(sub, depth + 1)
        if tree:
            lines.append("  Потомки:")
            walk(tree, 1)
        lines += ["", "ЗНАЧЕНИЯ"]
        vals = db.values(item_id)
        for fld in db.fields(it["type_id"]):
            v = vals.get(fld["name"], "")
            if v:
                lines.append(f"  {fld['name']}: {v} {fld['unit'] or ''}".rstrip())
        lines += ["", "ЖУРНАЛ"]
        for h in db.history(it["number"])[:40]:
            change = f"{h['field']}: {h['old']} → {h['new']}" if h["field"] else h["new"]
            lines.append(f"  {h['ts'].replace('T', ' ')}  {h['action']}  {change}")
        box.setPlainText("\n".join(lines))


# ---------------------------------------------------------- полная таблица
class FullTableWindow(QDialog):
    def __init__(self, app):
        super().__init__(app)
        from table_qt import ItemTabs
        self.ItemTabs = ItemTabs
        self.app = app
        self.setWindowTitle("Полная таблица")
        self.resize(1500, 720)
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.types = {t["name"]: t for t in app.db.types()}
        self.type_var = QComboBox(); self.type_var.addItems(list(self.types))
        if app.current_type:
            self.type_var.setCurrentText(app.current_type["name"])
        self.type_var.currentIndexChanged.connect(lambda _i: self.fill())
        bar.addWidget(self.type_var)
        d = QPushButton("Удалить строку"); d.clicked.connect(self.delete_row)
        bar.addWidget(d); bar.addStretch(1)
        lay.addLayout(bar)
        self.holder = card(); self.hl = QVBoxLayout(self.holder)
        lay.addWidget(self.holder, 1)
        self.tabs = None
        self.fill()

    def fill(self):
        if self.tabs is not None:
            self.tabs.setParent(None)
            self.tabs.deleteLater()
        t = self.types[self.type_var.currentText()]
        self.tabs = self.ItemTabs(self.app, t, self.app.db.items(type_id=t["id"]), include_hidden=True)
        self.hl.addWidget(self.tabs)

    def delete_row(self):
        item_id = self.tabs.selected_item_id()
        if not item_id:
            return
        number = self.app.db.item(item_id)["number"]
        if QMessageBox.question(self, "Удаление", f"Удалить {number}?") == QMessageBox.Yes:
            self.app.db.delete_item(item_id)
            self.fill()
            self.app.refresh()


# --------------------------------------------------------------- настройки
class SettingsDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app, db = app, app.db
        self.setWindowTitle("Настройки")
        self.resize(760, 600)
        box = card(); lay = QVBoxLayout(self); lay.addWidget(box)
        lay.setSizeConstraint(QVBoxLayout.SetMinimumSize)
        g = QGridLayout(box); g.setContentsMargins(16, 16, 16, 16)
        g.setVerticalSpacing(12); g.setHorizontalSpacing(14)
        g.setColumnStretch(1, 1)
        g.addWidget(QLabel("Локальная база (рабочая)"), 0, 0)
        p = QLabel(db.path); p.setWordWrap(True); p.setStyleSheet(f"color: {MUTED};")
        g.addWidget(p, 0, 1, 1, 2)
        g.addWidget(QLabel("Папка на Google Диске"), 1, 0)
        self.folder = QLineEdit(db.get_setting("drive_folder", "") or "")
        self.folder.setPlaceholderText(r"G:\Мой диск\Учёт")
        g.addWidget(self.folder, 1, 1)
        b = QPushButton("Обзор"); b.clicked.connect(self.browse); g.addWidget(b, 1, 2)
        g.addWidget(QLabel("Автосинхронизация, мин (0 - выкл.)"), 2, 0)
        self.minutes = QLineEdit(db.get_setting("autosync_min", "10") or "10")
        self.minutes.setFixedWidth(90)
        st = QLabel(f"Состояние: {getattr(app, 'sync_text', '') or '-'}")
        st.setStyleSheet(f"color: {MUTED};")
        mr = QHBoxLayout(); mr.setSpacing(12)
        mr.addWidget(self.minutes); mr.addStretch(1); mr.addWidget(st)
        g.addLayout(mr, 2, 1, 1, 2)
        note = QLabel("Работа идёт с локальной базой. При запуске, при закрытии, по таймеру и по "
                      "кнопке «⟳» она сливается с копией на Диске: новые изделия с обеих сторон "
                      "объединяются, при правке одной и той же ячейки остаётся более позднее "
                      "значение, второе пишется в журнал. Резервные копии - в папке backup на Диске "
                      "(30 дней) и файл .bak рядом с локальной базой.")
        note.setWordWrap(True); note.setStyleSheet(f"color: {MUTED};")
        note.setMinimumHeight(note.fontMetrics().height() * 4)
        g.addWidget(note, 3, 0, 1, 3)
        g.addWidget(QLabel("Праздники 🔒 (ДД.ММ.ГГГГ через запятую)"), 4, 0)
        self.holidays = QPlainTextEdit(db.get_setting("holidays", "") or "")
        self.holidays.setFixedHeight(64)
        g.addWidget(self.holidays, 4, 1, 1, 2)
        g.addWidget(QLabel("Справочники"), 5, 0)
        r = QPushButton("Марки, ответственные, руководители 🔒")
        r.clicked.connect(lambda: ask_password(self, db, "Справочники") and RefsEditor(app).exec())
        g.addWidget(r, 5, 1, Qt.AlignLeft)
        g.addWidget(QLabel("Смена пароля"), 6, 0)
        pw = QHBoxLayout(); pw.setSpacing(8)
        self.pw_old, self.pw_new, self.pw_rep = QLineEdit(), QLineEdit(), QLineEdit()
        for e, ph in ((self.pw_old, "текущий"), (self.pw_new, "новый"), (self.pw_rep, "повтор")):
            e.setEchoMode(QLineEdit.Password); e.setPlaceholderText(ph); pw.addWidget(e)
        g.addLayout(pw, 6, 1, 1, 2)
        g.addWidget(QLabel("Масштаб интерфейса"), 7, 0)
        self.scale = QComboBox(); self.scale.addItems(SCALES)
        self.scale.setCurrentText(db.get_setting("qt_scale", "Авто") or "Авто")
        sc = QHBoxLayout(); sc.setSpacing(12)
        sc.addWidget(self.scale)
        sl = QLabel("сверх масштаба Windows; применяется после перезапуска")
        sl.setStyleSheet(f"color: {MUTED};")
        sc.addWidget(sl); sc.addStretch(1)
        g.addLayout(sc, 7, 1, 1, 2)
        g.setRowStretch(8, 1)
        self.layout().setSizeConstraint(QVBoxLayout.SetMinimumSize)
        s = QPushButton("Сохранить"); s.clicked.connect(self.save)
        lay.addWidget(s, 0, Qt.AlignHCenter)

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, "Папка Google Диска")
        if path:
            self.folder.setText(path)

    def save(self):
        db = self.app.db
        try:
            minutes = float(self.minutes.text().replace(",", "."))
        except ValueError:
            QMessageBox.critical(self, "Настройки", "Интервал - число минут")
            return
        folder = self.folder.text().strip()
        if folder and not Path(folder).is_dir():
            if QMessageBox.question(self, "Настройки", f"Папка не найдена:\n{folder}\n"
                                    "Сохранить всё равно?") != QMessageBox.Yes:
                return
        if self.pw_new.text():
            if not db.check_password(self.pw_old.text()):
                QMessageBox.critical(self, "Пароль", "Текущий пароль неверный")
                return
            if self.pw_new.text() != self.pw_rep.text():
                QMessageBox.critical(self, "Пароль", "Новый пароль и повтор не совпадают")
                return
            db.change_password(self.pw_new.text())
        db.set_setting("drive_folder", folder)
        db.set_setting("autosync_min", f"{minutes:g}")
        new_h = self.holidays.toPlainText().strip()
        if new_h != (db.get_setting("holidays", "") or "").strip():
            if not ask_password(self, db, "Изменение праздников"):
                return
            db.log("праздники", "настройки", "holidays", db.get_setting("holidays", ""), new_h)
        db.set_setting("holidays", new_h)
        if self.scale.currentText() != (db.get_setting("qt_scale", "Авто") or "Авто"):
            db.set_setting("qt_scale", self.scale.currentText())
            QMessageBox.information(self, "Масштаб", "Новый масштаб применится после перезапуска.")
        apply_holidays(db)
        self.accept()
        self.app.refresh(keep_table=True)
        if folder:
            self.app.cmd_sync(quiet=False)


# ------------------------------------------------------------- справочники
class RefsEditor(QDialog):
    KINDS = (("марка", "Марки НЕВА"), ("ответственный", "Ответственные"),
             ("руководитель", "Руководители смены"))

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle("Справочники")
        self.resize(820, 520)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.boxes = {}
        for kind, title in self.KINDS:
            col = QVBoxLayout()
            t = QLabel(title); t.setStyleSheet("font-weight: bold;"); t.setAlignment(Qt.AlignCenter)
            col.addWidget(t)
            if kind == "марка":
                lines = [f"{r['name']}; {r['num']:g}" if r["num"] else r["name"] for r in app.db.refs(kind)]
            else:
                lines = app.db.ref_names(kind)
            box = QPlainTextEdit("\n".join(lines))
            col.addWidget(box)
            row.addLayout(col)
            self.boxes[kind] = box
        lay.addLayout(row, 1)
        n = QLabel("По одному значению в строке. Для марки через «;» - минимум отверждения, ч "
                   "(напр. «НЕВА-3.4; 140»); меньше минимума конец отверждения ставится только с "
                   "паролем. Удалённое значение пропадёт из списков, но в заполненных ячейках останется.")
        n.setWordWrap(True); n.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(n)
        s = QPushButton("Сохранить"); s.clicked.connect(self.save)
        lay.addWidget(s, 0, Qt.AlignHCenter)

    def save(self):
        for kind, box in self.boxes.items():
            names, nums = [], {}
            for line in box.toPlainText().splitlines():
                if not line.strip():
                    continue
                name, _sep, num = line.partition(";")
                name = name.strip()
                names.append(name)
                if kind == "марка":
                    try:
                        nums[name] = float(num.replace(",", ".")) if num.strip() else 140.0
                    except ValueError:
                        QMessageBox.critical(self, "Справочники", f"Минимум отверждения не число: {line}")
                        return
            self.app.db.save_refs(kind, names, nums)
        self.accept()
        self.app.refresh()


# ----------------------------------------------------- расширенные параметры
class ExtraParams(QDialog):
    """Скрытые графы изделия (вкладка «доп»: температура и т.п.)."""

    def __init__(self, app, item_id):
        super().__init__(app)
        db = app.db
        it = db.item(item_id)
        fields = [f for f in db.fields(it["type_id"]) if f["grp"] == "доп"]
        self.setWindowTitle(f"Расширенные параметры - {it['number']}")
        self.resize(440, 140 + 46 * max(1, len(fields)))
        box = card(); lay = QVBoxLayout(self); lay.addWidget(box)
        lay.setSizeConstraint(QVBoxLayout.SetMinimumSize)
        g = QGridLayout(box); g.setContentsMargins(16, 16, 16, 16); g.setVerticalSpacing(10); g.setHorizontalSpacing(14)
        if not fields:
            g.addWidget(QLabel("Скрытых граф у этого типа нет"), 0, 0)
            return
        vals = db.values(item_id)
        entries = {}
        for r, f in enumerate(fields):
            g.addWidget(QLabel(f["name"] + (f", {f['unit']}" if f["unit"] else "")), r, 0)
            e = QLineEdit(vals.get(f["name"], "") or "")
            g.addWidget(e, r, 1)
            entries[f["name"]] = e
        whole = QCheckBox("Применить ко всей партии")
        g.addWidget(whole, len(fields), 0, 1, 2)

        def save():
            targets = db.items(batch_id=it["batch_id"]) if whole.isChecked() else [it]
            for t in targets:
                for name, e in entries.items():
                    db.set_value(t["id"], name, e.text().strip(), commit=False)
            db.con.commit()
            self.accept()
            app.refresh(select=item_id)
        s = QPushButton("Сохранить"); s.clicked.connect(save)
        lay.addWidget(s, 0, Qt.AlignHCenter)
