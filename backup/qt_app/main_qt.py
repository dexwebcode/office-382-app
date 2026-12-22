# -*- coding: utf-8 -*-
# ПАРОЛЬ по умолчанию: 1234 (задаётся в db.py при создании базы; сменить - «Настройки»).
"""
Учёт изделий - Qt-версия (PySide6). Тот же функционал и та же база, что у Tk-версии
(main.py в папке выше): db.py, lifecycle.py, tp_calc.py, sync.py, excel_io.py - общие.

    ┌ панель инструментов ──────────────────────────────────────────────┐
    │ проекты (типы изделий)                                             │
    │ план (строка)     ║ статистика (разброс / гистограмма / Гантт)     │
    │ плитки изделий    ╠════════════════════════════════════════════════│
    │ (по партиям)      ║ таблица выбранной партии (вкладки по этапам)   │
    └───────────────────┴────────────────────────────────────────────────┘
Разделители ║ и ═ - тянуть мышью (положение запоминается).

Запуск:   pip install PySide6 matplotlib openpyxl
          python qt_app/main_qt.py
"""

import json
import os
import sys
from datetime import datetime

import common                                   # noqa: F401  (пути к общим модулям)
from common import (ALL, BG, PANEL, PANEL2, TEXT, ACCENT, RADIUS, STYLE, Logic, card, sub_color,
                    ask_password, apply_holidays, day_label)

from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QColor, QPalette, QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                               QPushButton, QLabel, QSplitter, QScrollArea, QFrame, QComboBox,
                               QLineEdit, QMenu, QMessageBox, QButtonGroup, QFileDialog,
                               QInputDialog)

import tp_calc
import lifecycle as lc
import sync
import excel_io
from db import Database

from widgets import TileFlow
from stats_qt import StatsPanel
from table_qt import ItemTabs, PlanBar, item_menu, plan_menu
import dialogs_qt as dq


class MainWindow(QMainWindow):

    def __init__(self, db_path=None):
        super().__init__()
        self.db = Database(db_path) if db_path else Database()
        self.logic = Logic(self.db)
        apply_holidays(self.db)
        self.setWindowTitle("Учёт изделий")
        self.current_type = None
        self.selected_id = None
        self.multi_sel = set()
        self.item_tabs = None
        self.sync_text = ""

        root = QWidget(); root.setObjectName("root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(self._toolbar())
        body = QWidget(); bl = QVBoxLayout(body); bl.setContentsMargins(8, 6, 8, 8); bl.setSpacing(6)
        bl.addLayout(self._projects())
        v.addWidget(body, 1)

        self.split = QSplitter(Qt.Horizontal); self.split.setHandleWidth(8)
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0); ll.setSpacing(6)
        self.plan_bar = None
        tiles_card = card(); tl = QVBoxLayout(tiles_card); tl.setContentsMargins(6, 6, 2, 6)
        cap = QLabel("Изделия"); cap.setAlignment(Qt.AlignCenter)
        cap.setStyleSheet(f"background: #3A3A3A; border-radius: 6px; padding: 4px;")
        tl.addWidget(cap)
        self.tiles = TileFlow()
        self.tiles.clicked.connect(self._tile_click)
        self.tiles.double.connect(lambda i: dq.InfoWindow(self, i).exec())
        self.tiles.context.connect(self._tile_menu)
        self.tiles.area_context.connect(self._area_menu)
        self.area = QScrollArea(); self.area.setWidgetResizable(True)
        self.area.setWidget(self.tiles); self.area.setFrameShape(QFrame.NoFrame)
        self.area.setStyleSheet(f"QScrollArea, QScrollArea > QWidget > QWidget {{ background: {PANEL}; }}")
        self.area.verticalScrollBar().setSingleStep(30)
        tl.addWidget(self.area, 1)
        self._left_layout = ll
        ll.addWidget(tiles_card, 1)

        self.vsplit = QSplitter(Qt.Vertical); self.vsplit.setHandleWidth(8)
        self.stats = StatsPanel(self)
        self.stats.picked.connect(self.select_item)
        self.stats.context.connect(lambda i, pos: (self.select_item(i), self._tile_menu(i, pos)))
        self.table_card = card()
        tv = QVBoxLayout(self.table_card); tv.setContentsMargins(RADIUS - 4, 6, RADIUS - 4, RADIUS - 4)
        self.table_title = QLabel("")
        self.table_title.setStyleSheet("font-weight: bold; font-size: 10.5pt; padding-left: 4px;")
        tv.addWidget(self.table_title)
        self.table_holder = QVBoxLayout(); tv.addLayout(self.table_holder, 1)
        self.vsplit.addWidget(self.stats); self.vsplit.addWidget(self.table_card)
        self.split.addWidget(left); self.split.addWidget(self.vsplit)
        self.split.setStretchFactor(1, 1)
        self.split.setCollapsible(0, False); self.split.setCollapsible(1, False)
        self.vsplit.setCollapsible(0, False); self.vsplit.setCollapsible(1, False)
        bl.addWidget(self.split, 1)
        for key, sp, default in (("qt_split", self.split, [520, 1300]),
                                 ("qt_vsplit", self.vsplit, [560, 380])):
            try:
                sizes = json.loads(self.db.get_setting(key, "") or "null") or default
            except ValueError:
                sizes = default
            sp.setSizes(sizes)
            sp.splitterMoved.connect(lambda *_a, k=key, s=sp: self.db.set_setting(k, json.dumps(s.sizes())))

        types = self.db.types()
        self.current_type = types[0] if types else None
        self.plan_bar = PlanBar(self)
        ll.insertWidget(0, self.plan_bar)
        self.refresh_types()
        self._sync_timer = QTimer(self, singleShot=True)
        self._sync_timer.timeout.connect(lambda: self.cmd_sync(quiet=True))
        QTimer.singleShot(800, lambda: self.cmd_sync(quiet=True))      # синхронизация при запуске

    # ---------------------------------------------------------------- верх
    def _toolbar(self):
        bar = QFrame(); bar.setStyleSheet(f"QFrame {{ background: #2B2B2B; }}")
        h = QHBoxLayout(bar); h.setContentsMargins(6, 5, 6, 5); h.setSpacing(4)

        def btn(text, cmd):
            b = QPushButton(text); b.clicked.connect(cmd); h.addWidget(b)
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
        btn("⚙ Настройки", lambda: dq.SettingsDialog(self).exec())
        h.addStretch(1)
        self.status_filter = QComboBox(); self.status_filter.setMinimumWidth(170)
        self.status_filter.addItems([ALL] + [s["name"] for s in self.db.statuses()])
        self.status_filter.activated.connect(lambda _i: self.refresh(keep_table=True))
        h.addWidget(self.status_filter)
        self.search = QLineEdit(); self.search.setPlaceholderText("Поиск по номеру")
        self.search.setFixedWidth(180)
        self.search.textChanged.connect(lambda _t: self.refresh(keep_table=True))
        h.addWidget(self.search)
        q = QPushButton("?"); q.setFixedWidth(32); q.setStyleSheet("font-weight: bold;")
        q.clicked.connect(self.cmd_info)
        h.addSpacing(6); h.addWidget(q)
        return bar

    def _projects(self):
        self.proj = QHBoxLayout(); self.proj.setSpacing(6)
        lb = QLabel("Проект:"); lb.setStyleSheet("font-weight: bold; font-size: 11pt;")
        self.proj.addWidget(lb)
        self.proj_grp = QButtonGroup(self); self.proj_grp.setExclusive(True)
        self.proj_btns = {}
        return self.proj

    def _rebuild_projects(self):
        for b in list(self.proj_btns.values()):
            self.proj_grp.removeButton(b)
            b.setParent(None)
            b.deleteLater()
        self.proj_btns = {}
        for t in self.db.types():
            b = QPushButton(t["name"]); b.setCheckable(True); b.setProperty("project", True)
            b.clicked.connect(lambda _c=False, n=t["name"]: self.on_type(n))
            self.proj_grp.addButton(b); self.proj.addWidget(b, 1)
            self.proj_btns[t["name"]] = b
        if self.current_type and self.current_type["name"] in self.proj_btns:
            self.proj_btns[self.current_type["name"]].setChecked(True)

    def _sync_state(self, text, color=None):
        self.sync_text = text
        self.sync_btn.setStyleSheet(f"background: {color}; color: white;" if color else "")
        self.sync_btn.setToolTip(text)
        QApplication.processEvents()

    # -------------------------------------------------------- синхронизация
    def cmd_sync(self, quiet=False):
        self._sync_timer.stop()
        folder = self.db.get_setting("drive_folder")
        if not folder:
            self._sync_state("Google Диск не настроен")
            if not quiet:
                QMessageBox.information(self, "Синхронизация", "Укажите папку Google Диска в настройках")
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
            row = self.db.item(self.selected_id) if self.selected_id else None
            if row is None or row["deleted"]:
                self.selected_id = None
            self.refresh_types()
        if not quiet or not report.ok or report.conflicts or report.duplicates:
            (QMessageBox.information if report.ok else QMessageBox.critical)(
                self, "Синхронизация", report.summary())
        minutes = float(self.db.get_setting("autosync_min", "10") or 0)
        if minutes > 0:
            self._sync_timer.start(int(minutes * 60000))

    def closeEvent(self, e):
        if self.db.get_setting("drive_folder"):
            self._sync_state("Синхронизация перед выходом…", "#7F7F7F")
            report = sync.synchronize(self.db, self.db.get_setting("drive_folder"))
            if not report.ok and QMessageBox.question(
                    self, "Синхронизация", report.summary() + "\n\nВсё равно закрыть? "
                    "Изменения останутся в локальной базе и уйдут на Диск при следующем запуске.") \
                    != QMessageBox.Yes:
                e.ignore()
                return
        self.db.close()
        e.accept()

    # ------------------------------------------------------------ данные
    def type_row(self, type_id):
        return self.logic.type_row(type_id)

    def refresh_types(self, select=None):
        types = self.db.types()
        if select is not None:
            self.current_type = self.type_row(select)
        elif self.current_type is None and types:
            self.current_type = types[0]
        elif self.current_type is not None:
            self.current_type = self.type_row(self.current_type["id"])
        self._rebuild_projects()
        if self.plan_bar:
            self.plan_bar.update_preview()
        self.refresh()

    def on_type(self, name):
        self.current_type = self.db.type_by_name(name)
        self.multi_sel.clear()
        self.selected_id = None
        self.plan_bar.update_preview()
        self.refresh()

    def visible_items(self):
        if not self.current_type:
            return []
        status = self.status_filter.currentText()
        text = self.search.text().strip().upper()
        return [it for it in self.db.items(type_id=self.current_type["id"])
                if (status == ALL or it["status"] == status)
                and (not text or text in it["number"].upper())]

    def refresh(self, select=None, keep_table=False):
        if select is not None:
            it = self.db.item(select)
            if it and (not self.current_type or it["type_id"] != self.current_type["id"]):
                self.current_type = self.type_row(it["type_id"])
                if self.current_type["name"] in self.proj_btns:
                    self.proj_btns[self.current_type["name"]].setChecked(True)
            self.selected_id = select
        items = self.visible_items()
        fields = self.db.fields(self.current_type["id"]) if self.current_type else []
        self.logic._calc_fields = [f for f in fields if f["calc"]]
        self.rows = [self.logic.enrich(it) for it in items]
        self._draw_tiles()
        virtual = [{"name": n, "data_type": "число"} for n in (Logic.F_TP, Logic.F_CURE)]
        self.stats.set_items(self.rows, list(fields) + virtual)
        if not keep_table:
            self._draw_table()
        if self.selected_id:
            QTimer.singleShot(0, lambda: self._see_tile(self.selected_id))

    def soft_update(self, ids):
        """После правки: только плитки этих изделий и график; таблица не пересоздаётся."""
        ids = [ids] if isinstance(ids, int) else list(ids)
        flt = self.status_filter.currentText()
        for item_id in ids:
            it = self.db.item(item_id)
            if it is None or it["deleted"] or (flt != ALL and it["status"] != flt):
                self.refresh(keep_table=True)
                return
            row = self.logic.enrich(it)
            self.stats.replace_item(row)
            for k, r in enumerate(self.rows):
                if r[0]["id"] == item_id:
                    self.rows[k] = row
            batch = self.db.batch(it["batch_id"])
            self.tiles.update_spec(self._tile_spec(it, row[1], row[2], batch))
        self.stats.redraw()

    # ------------------------------------------------------------- плитки
    def _draw_tiles(self):
        tile_fields = [f["name"] for f in self.db.fields(self.current_type["id"]) if f["on_tile"]] \
            if self.current_type else []
        self._tile_fields = tile_fields
        by_batch = {}
        for row in self.rows:
            by_batch.setdefault(row[0]["batch_id"], []).append(row)
        start_of = {b: tp_calc.parse_dt(self.db.batch(b)["tp_start"]) or datetime.min for b in by_batch}
        order = sorted(by_batch, key=lambda b: (start_of[b], b), reverse=True)
        now = datetime.now()
        blocks = []
        for b in order:
            batch = self.db.batch(b)
            start = start_of[b]
            text = f"Партия {batch['number']}"
            if start > now:
                cure = f" · {batch['cure_hours']:g} ч" if batch["cure_hours"] else ""
                text = (f"План · {day_label(start.date()).split(' (')[0]} "
                        f"{start:%H:%M}{cure} · {batch['number']}")
            if batch["recipe"]:
                text += f"   {batch['recipe']}"
            blocks.append((b, text, [self._tile_spec(it, v, p, batch) for it, v, p in by_batch[b]]))
        self.tiles.selected, self.tiles.multi = self.selected_id, self.multi_sel
        self.tiles.set_blocks(blocks, note="Нет изделий")
        self.area.verticalScrollBar().setValue(0)

    def _tile_spec(self, it, vals, plan, batch):
        planned = it["status"] == lc.PLAN
        color = "#EAF1FB" if planned else self.db.status_color(it["status"])
        bn = batch["number"]
        short = it["number"][len(bn) + 1:] if it["number"].startswith(bn + ".") else it["number"]
        sub = self.logic.substatus(it, plan)
        lines = [(short, "black"), (sub or it["status"], sub_color(sub))]
        for name in self._tile_fields:
            v = vals.get(name, "")
            if not v and name == "Конец отверждения" and plan and it["status"] not in (lc.PLAN, lc.WORK):
                v = tp_calc.fmt_dt(plan.cure_end)
            if v:
                lines.append((str(v), "black"))
        if it["parent_id"]:
            lines.append(("← " + self.db.item(it["parent_id"])["number"], "#5B3F99"))
        kids = self.db.children(it["id"])
        if kids:
            lines.append((f"→ {len(kids)} шт.", "#5B3F99"))
        return {"id": it["id"], "color": color, "lines": lines, "planned": planned}

    def _see_tile(self, item_id):
        r = self.tiles.rect_of(item_id)
        if r is not None:
            self.area.ensureVisible(int(r.center().x()), int(r.center().y()), 10, int(r.height()))

    def _repaint_tiles(self):
        self.tiles.selected, self.tiles.multi = self.selected_id, self.multi_sel
        self.tiles.update()

    def _tile_click(self, item_id, mode):
        order = self.tiles.order()
        if mode == "ctrl":
            if item_id in self.multi_sel:
                self.multi_sel.discard(item_id)
                self._sync_multi()
                return
            self.multi_sel.add(item_id)
            if self.selected_id and not self.multi_sel - {item_id}:
                self.multi_sel.add(self.selected_id)
        elif mode == "shift" and self.selected_id in order and item_id in order:
            a, b = order.index(self.selected_id), order.index(item_id)
            self.multi_sel = set(order[min(a, b):max(a, b) + 1])
            self._sync_multi()
            return
        else:
            self.multi_sel.clear()
        self.select_item(item_id)

    def _sync_multi(self):
        self._repaint_tiles()
        if self.multi_sel and self.item_tabs is not None:
            self.item_tabs.select_items(self.multi_sel)

    def select_item(self, item_id):
        it = self.db.item(item_id)
        if it is None:
            return
        if self.current_type and it["type_id"] != self.current_type["id"]:
            self.refresh(select=item_id)
            return
        self.selected_id = item_id
        self._repaint_tiles()
        self._see_tile(item_id)
        self.stats.highlight(item_id)
        tabs = self.item_tabs
        if tabs is not None and tabs.has_item(item_id):
            tabs.select_items(self.multi_sel if item_id in self.multi_sel else {item_id})
        else:
            self._draw_table()

    def highlight_item(self, item_id):
        """Изделие выбрано в таблице: рамка плитки и кольцо на графике, таблицу не трогаем."""
        self.selected_id = item_id
        self._repaint_tiles()
        self._see_tile(item_id)
        self.stats.highlight(item_id)

    # ------------------------------------------------------------- таблица
    def _draw_table(self):
        if self.item_tabs is not None:
            self.item_tabs.setParent(None)
            self.item_tabs.deleteLater()
            self.item_tabs = None
        it = self.db.item(self.selected_id) if self.selected_id else None
        if not it or it["deleted"]:
            self.table_title.setText("Выберите изделие на плитках или на графике")
            return
        batch = self.db.batch(it["batch_id"])
        self.table_title.setText(f"Партия {batch['number']} - ввод данных")
        sel = self.multi_sel if it["id"] in self.multi_sel else {it["id"]}
        self.item_tabs = ItemTabs(self, self.type_row(it["type_id"]),
                                  self.db.items(batch_id=batch["id"]), select_ids=sel)
        self.table_holder.addWidget(self.item_tabs)

    # ------------------------------------------------------------- меню
    def _tile_menu(self, item_id, pos):
        it = self.db.item(item_id)
        if len(self.multi_sel) > 1 and item_id in self.multi_sel:
            menu = QMenu(self)
            n = len(self.multi_sel)
            first = self.db.item(next(iter(self.multi_sel)))
            for nxt in lc.forward(first["status"])[:3]:
                menu.addAction(f"→ {nxt} ({n} шт.)", lambda s=nxt: self._status_many(s))
            sub = menu.addMenu(f"Статус для {n} шт.")
            for st in self.db.statuses():
                sub.addAction(st["name"], lambda s=st["name"]: self._status_many(s))
            lock = "" if all(self._is_planned(i) for i in self.multi_sel) else " 🔒"
            menu.addAction(f"✕ Удалить выделенные ({n}){lock}", self.cmd_delete)
            menu.addAction("Снять выделение", self._clear_multi)
            menu.exec(pos)
        elif it["status"] == lc.PLAN:
            plan_menu(self, item_id, pos)
        else:
            item_menu(self, item_id).exec(pos)

    def _area_menu(self, batch_id, pos):
        menu = QMenu(self)
        menu.addAction("＋ Новая партия…", self.cmd_new_batch)
        menu.addAction("＋ В план (по строке плана)", self.plan_bar.add)
        if batch_id:
            b = self.db.batch(batch_id)
            menu.addSeparator()
            menu.addAction(f"＋ Изделие в партию {b['number']}", lambda: self._add_to_batch(batch_id))
        if self.multi_sel:
            menu.addSeparator()
            lock = "" if all(self._is_planned(i) for i in self.multi_sel) else " 🔒"
            menu.addAction(f"✕ Удалить выделенные ({len(self.multi_sel)}){lock}", self.cmd_delete)
            menu.addAction("Снять выделение", self._clear_multi)
        menu.exec(pos)

    def _clear_multi(self):
        self.multi_sel.clear()
        self._repaint_tiles()

    def _is_planned(self, item_id):
        it = self.db.item(item_id)
        return bool(it) and it["status"] == lc.PLAN

    def set_item_status(self, item_id, status):
        if lc.change_status(self.db, item_id, status,
                            ask_password=lambda r: ask_password(self, self.db, r)):
            self.refresh(select=item_id)

    def _status_many(self, status):
        granted = []

        def pw(reason):
            if not granted:
                granted.append(ask_password(self, self.db, f"{len(self.multi_sel)} шт.: {reason}"))
            return granted[0]
        for i in [x for x in self.tiles.order() if x in self.multi_sel]:
            lc.change_status(self.db, i, status, ask_password=pw)
        self.refresh()

    def _add_to_batch(self, batch_id):
        first = self.db.items(batch_id=batch_id)
        values = {}
        if first:
            v = self.db.values(first[0]["id"]).get("Дата заливки")
            if v:
                values["Дата заливки"] = v
        status = first[0]["status"] if first and first[0]["status"] in (lc.PLAN, lc.WORK) else lc.STOCK
        new_id = self.db.add_item(batch_id, values=values, status=status)
        self.refresh(select=new_id)

    def rename(self, kind, obj_id, current):
        what = "изделия" if kind == "item" else "партии"
        if not ask_password(self, self.db, f"переименование {what} {current}"):
            return
        new, ok = QInputDialog.getText(self, "Переименование", f"Новый номер {what}:", text=current)
        if not ok or not new:
            return
        try:
            done = (self.db.rename_item if kind == "item" else self.db.rename_batch)(obj_id, new)
        except ValueError as err:
            QMessageBox.critical(self, "Переименование", str(err))
            return
        if done:
            self.refresh(select=self.selected_id)

    # ------------------------------------------------------------- команды
    def _need_selection(self):
        if not self.selected_id:
            QMessageBox.information(self, "Изделие", "Выберите изделие")
            return False
        return True

    def cmd_new_batch(self):
        if not self.db.types():
            QMessageBox.information(self, "Новая партия", "Сначала создайте тип изделия")
            return
        dq.NewBatchDialog(self).exec()

    def cmd_delete(self):
        order = self.tiles.order()
        ids = [i for i in order if i in self.multi_sel] or ([self.selected_id] if self.selected_id else [])
        if not ids:
            QMessageBox.information(self, "Изделие", "Выберите изделие")
            return
        numbers = [self.db.item(i)["number"] for i in ids]
        shown = ", ".join(numbers[:12]) + (f" … (всего {len(numbers)})" if len(numbers) > 12 else "")
        only_plan = all(self._is_planned(i) for i in ids)
        if (only_plan or ask_password(self, self.db, f"Удаление: {len(ids)} шт.")) and \
                QMessageBox.question(self, "Удаление", f"Удалить {len(ids)} шт.?\n{shown}") == QMessageBox.Yes:
            for i in ids:
                self.db.delete_item(i)
            self.multi_sel.clear()
            self.selected_id = None
            self.refresh()

    def cmd_split(self):
        if self._need_selection():
            it = self.db.item(self.selected_id)
            opts = self.db.split_options(it["id"])
            if not opts:
                QMessageBox.information(self, "Деление", f"Для типа «{self.type_row(it['type_id'])['name']}» "
                                        "деление не предусмотрено.\nЕго можно включить в шаблоне типа: "
                                        "«Типы 🔒» → «Делится на».")
                return
            if all(why for _t, why in opts):
                QMessageBox.information(self, "Деление", f"{it['number']} разделить нельзя:\n" +
                                        "\n".join(f"на {t['name']}: {why}" for t, why in opts))
                return
            dq.SplitDialog(self, self.selected_id).exec()

    def cmd_in_work(self):
        if self._need_selection():
            it = self.db.item(self.selected_id)
            self.db.set_in_work(it["id"], not it["in_work"])
            self.refresh(select=it["id"], keep_table=True)

    def cmd_full_table(self):
        if ask_password(self, self.db, "Полная таблица"):
            dq.FullTableWindow(self).exec()

    def cmd_types(self):
        if ask_password(self, self.db, "Редактор типов"):
            dq.TypeChooser(self).exec()

    def cmd_import(self):
        path, _f = QFileDialog.getOpenFileName(self, "Импорт", "", "Excel (*.xlsx)")
        if path:
            report = excel_io.import_workbook(self.db, path)
            QMessageBox.information(self, "Импорт", "\n".join(f"{k}: {v}" for k, v in report.items()))
            self.refresh_types()

    def cmd_export(self):
        path, _f = QFileDialog.getSaveFileName(self, "Экспорт", f"Учёт_{datetime.now():%d%m%Y}.xlsx",
                                               "Excel (*.xlsx)")
        if path:
            excel_io.export_workbook(self.db, path)

    def cmd_info(self):
        if self._need_selection():
            dq.InfoWindow(self, self.selected_id).exec()


def dark_palette():
    p = QPalette()
    for role, color in ((QPalette.Window, BG), (QPalette.WindowText, TEXT), (QPalette.Base, PANEL2),
                        (QPalette.AlternateBase, PANEL), (QPalette.Text, TEXT), (QPalette.Button, "#333333"),
                        (QPalette.ButtonText, TEXT), (QPalette.Highlight, ACCENT),
                        (QPalette.HighlightedText, "black"), (QPalette.ToolTipBase, "#FFFFE0"),
                        (QPalette.ToolTipText, "black"), (QPalette.PlaceholderText, "#8A8A8A")):
        p.setColor(role, QColor(color))
    return p


def main(argv=None, db_path=None):
    argv = argv if argv is not None else sys.argv
    # дополнительный масштаб из настроек (поверх масштаба Windows, который Qt учитывает сам)
    try:
        probe = Database(db_path, backup=False) if db_path else Database(backup=False)
        scale = probe.get_setting("qt_scale", "Авто") or "Авто"
        probe.close()
        if scale != "Авто":
            os.environ["QT_SCALE_FACTOR"] = str(float(scale.replace("%", "").strip()) / 100)
    except Exception:
        pass
    app = QApplication(argv)
    from PySide6.QtCore import QLocale
    QLocale.setDefault(QLocale(QLocale.Russian, QLocale.Russia))   # календарь по-русски
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    app.setStyleSheet(STYLE)
    from widgets import RoundPopups
    app._round_popups = RoundPopups(app)          # скруглённые выпадающие списки везде
    app.installEventFilter(app._round_popups)
    w = MainWindow(db_path)
    w.resize(1700, 980)
    w.showMaximized()
    return app, w


if __name__ == "__main__":
    app, w = main()
    sys.exit(app.exec())
