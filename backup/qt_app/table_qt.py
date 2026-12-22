# -*- coding: utf-8 -*-
"""
Нижняя таблица (вкладки по этапам), строка плана, меню ПКМ изделия и плана.

Таблица - QTableView на модели: колонки тянутся и переставляются мышью
(ширины и порядок запоминаются), Ctrl / Shift - несколько строк; правка одной
выделенной ячейки записывает значение всем выделенным. Двойной щелчок или
щелчок по уже выделенной ячейке - правка: статус и списки - выпадающий список,
даты - календарь, остальное - поле ввода. Углы скруглены (RoundCorners).
"""

import json
from datetime import datetime, timedelta, time as dtime

from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QTimer, QItemSelectionModel
from PySide6.QtGui import QColor, QFont, QFontMetrics, QBrush, QShortcut, QKeySequence
from PySide6.QtWidgets import (QTableView, QTabWidget, QHeaderView, QStyledItemDelegate,
                               QComboBox, QLineEdit, QMenu, QAbstractItemView, QMessageBox,
                               QStyle, QStyleOptionViewItem, QFrame, QVBoxLayout, QHBoxLayout,
                               QLabel, QPushButton, QWidget, QSizePolicy, QDialog,
                               QPlainTextEdit)

import tp_calc
import lifecycle as lc
from db import GROUPS, GROUP_TITLES
from common import ACCENT, PANEL, TEXT, RADIUS, ICON, ask_password, card, day_label, WEEKDAYS
from widgets import RoundCorners, DatePopup, ListPopup, TimePopup

DATE_TYPES = ("дата", "дата-время")
CLEAR = "✕ очистить"
CALC_LOCKED = ("pct_nominal", "pct_short", "cure_hours")

ABBR = [("Масса корпуса, оснастки, топлива", "М. корп.+осн.+топл."),
        ("Масса оснастки в сборе", "М. оснастки"), ("Масса корпуса", "М. корпуса"),
        ("Масса с топливом", "М. с топливом"), ("Масса топлива", "М. топлива"),
        ("Первичный % недовеса", "Перв. % недовеса"),
        ("% итогового недовеса", "% недовеса"), ("% от расчётного", "% от расч."),
        ("Начало отверждения", "Начало отв."), ("Конец отверждения", "Конец отв."),
        ("Отверждение, часов", "Отв., ч"), ("Расширенные комментарии", "Комментарии"),
        ("Дата заливки", "Заливка"), ("Дата отгрузки", "Отгрузка"),
        ("Дата испытания", "Испытание"), ("Дата сборки", "Сборка"),
        ("Ответственный", "Ответств.")]


def short_head(text, limit=14):
    if len(text) <= limit:
        return text
    for full, short in ABBR:
        if text.startswith(full):
            return short + text[len(full):]
    return text


# ===================================================================== модель
class ItemModel(QAbstractTableModel):
    def __init__(self, tabs, fields, grp):
        super().__init__()
        self.tabs, self.app, self.db = tabs, tabs.app, tabs.db
        self.fields, self.grp = fields, grp
        self.full = ["№", "Статус"] + [f["name"] + (f", {f['unit']}" if f["unit"] else "")
                                      for f in fields]
        self.heads = [("Исход" if h == "Статус" and grp == "применение" else short_head(h))
                      for h in self.full]
        self.rows = []
        self.reload()

    def reload(self, ids=None):
        """Перечитать строки (все или только ids) - без пересоздания таблицы."""
        if ids is None or not self.rows:
            self.beginResetModel()
            self.rows = []
            for it in self.tabs.items:
                it = self.db.item(it["id"])
                if it is None or it["deleted"]:
                    continue
                self.rows.append([it, [it["number"], it["status"]] +
                                  self.app.logic.display_values(it, self.fields)])
            self.endResetModel()
            return
        for r, (it, _v) in enumerate(self.rows):
            if it["id"] in ids:
                it = self.db.item(it["id"])
                self.rows[r] = [it, [it["number"], it["status"]] +
                                self.app.logic.display_values(it, self.fields)]
                self.dataChanged.emit(self.index(r, 0), self.index(r, self.columnCount() - 1))

    def rowCount(self, _p=QModelIndex()):
        return len(self.rows)

    def columnCount(self, _p=QModelIndex()):
        return len(self.full)

    def headerData(self, s, orient, role=Qt.DisplayRole):
        if orient != Qt.Horizontal:
            return None
        if role == Qt.DisplayRole:
            return self.heads[s]
        if role == Qt.ToolTipRole and self.heads[s] != self.full[s]:
            return self.full[s]
        return None

    def field(self, col):
        return self.fields[col - 2] if col >= 2 else None

    def locked(self, row, col):
        it = self.rows[row][0]
        f = self.field(col)
        if col == 0:
            return True
        if f is not None and f["calc"] in CALC_LOCKED:
            return True
        if col >= 2 and not lc.editable(it["status"]):          # в «Плане» данные не вносятся
            return True
        if f is not None and it["status"] == lc.WORK and \
                f["name"] in ("Начало отверждения", "Конец отверждения"):
            return True
        return False

    def flags(self, idx):
        fl = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if not self.locked(idx.row(), idx.column()):
            fl |= Qt.ItemIsEditable
        return fl

    def data(self, idx, role=Qt.DisplayRole):
        it, vals = self.rows[idx.row()]
        if role in (Qt.DisplayRole, Qt.EditRole):
            v = vals[idx.column()]
            return "" if v is None else str(v)
        if role == Qt.BackgroundRole:
            return QColor(self.tabs.status_colors.get(it["status"], "#FFFFFF"))
        if role == Qt.ForegroundRole:
            return QColor("black")
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignCenter)
        return None

    def setData(self, idx, value, role=Qt.EditRole):
        if role != Qt.EditRole:
            return False
        view = self.tabs.tables.get(self.grp)
        rows = sorted({i.row() for i in view.selectionModel().selectedRows()}) if view else []
        targets = rows if idx.row() in rows and len(rows) > 1 else [idx.row()]
        ids = [self.rows[r][0]["id"] for r in targets]
        QTimer.singleShot(0, lambda: self.tabs.apply_value(ids, idx.column(), str(value),
                                                           self.fields))
        return True


# ================================================================ делегат
class CellDelegate(QStyledItemDelegate):
    """Цвет строки по статусу; выделенная строка - темнее и жирным. Редакторы ячеек."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def paint(self, painter, opt, idx):
        o = QStyleOptionViewItem(opt)
        self.initStyleOption(o, idx)
        bg = QColor(idx.data(Qt.BackgroundRole))
        if self.view.selectionModel().isRowSelected(idx.row(), QModelIndex()):
            bg = bg.darker(122)
            o.font.setBold(True)
        o.state &= ~QStyle.State_Selected
        o.state &= ~QStyle.State_HasFocus
        o.backgroundBrush = QBrush(bg)
        painter.fillRect(o.rect, bg)
        o.palette.setColor(o.palette.ColorRole.Text, QColor("black"))
        super().paint(painter, o, idx)

    def createEditor(self, parent, opt, idx):
        m = self.view.model()
        col = idx.column()
        it = m.rows[idx.row()][0]
        values = None
        if col == 1:
            values = lc.choices(m.db, it["status"])
        else:
            f = m.field(col)
            ch = m.db.choices(f) if f else None
            if ch:
                values = [str(c) for c in ch] + [CLEAR]       # очистка - последним пунктом
        # фон редактора = цвет строки (выделенная - темнее), как в самой таблице
        bg = QColor(m.data(idx, Qt.BackgroundRole)).darker(122).name()
        if values is not None:
            cb = QComboBox(parent)
            cb.addItems(values)
            cb.setStyleSheet(f"QComboBox {{ background: {bg}; color: black; border: 2px solid #4F81BD;"
                             " border-radius: 6px; padding: 0 20px 0 6px; font-weight: bold; }"
                             f"QComboBox::down-arrow {{ image: url({ICON['down_dark']}); }}")
            cb.activated.connect(lambda _i, c=cb: (self.commitData.emit(c), self.closeEditor.emit(c)))
            return cb
        e = QLineEdit(parent)
        e.setAlignment(Qt.AlignCenter)
        # поле - ровно ячейка, без рамки: текст стоит там же, где в ячейке; видно курсор
        e.setStyleSheet(f"QLineEdit {{ background: {bg}; color: black; border: none;"
                        " border-radius: 0; padding: 0; margin: 0; font-weight: bold; }")
        return e

    def setEditorData(self, ed, idx):
        v = idx.data(Qt.EditRole) or ""
        if isinstance(ed, QComboBox):
            k = ed.findText(v)
            ed.setCurrentIndex(k)                       # пусто - ничего не выбрано
            QTimer.singleShot(0, ed.showPopup)
        else:
            ed.setText(v)
            ed.selectAll()

    def setModelData(self, ed, model, idx):
        new = ed.currentText() if isinstance(ed, QComboBox) else ed.text()
        if new == CLEAR:
            new = ""
        if new != (idx.data(Qt.EditRole) or ""):
            model.setData(idx, new)

    def updateEditorGeometry(self, ed, opt, idx):
        """Список не уже своего текста: в узкой колонке редактор шире ячейки (по центру)."""
        r = opt.rect
        if isinstance(ed, QComboBox):
            need = max([ed.fontMetrics().horizontalAdvance(ed.itemText(i))
                        for i in range(ed.count())] or [0]) + 44
            if need > r.width():
                r = r.adjusted(-(need - r.width()) // 2, 0, (need - r.width() + 1) // 2, 0)
        ed.setGeometry(r)


# ================================================================ таблица
class ItemTable(QTableView):
    def __init__(self, tabs, model, key):
        super().__init__()
        self.tabs, self.key = tabs, key
        self.setModel(model)
        self.setItemDelegate(CellDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked |
                             QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed)
        self.verticalHeader().hide()
        self.setShowGrid(True)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setFrameShape(QFrame.NoFrame)
        f = self.font(); f.setPointSizeF(10.5); self.setFont(f)
        self.verticalHeader().setDefaultSectionSize(QFontMetrics(f).height() + 14)
        h = self.horizontalHeader()
        h.setSectionsMovable(True)                 # колонки можно переставлять мышью
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setHighlightSections(False)
        h.setDefaultAlignment(Qt.AlignCenter)
        h.setMinimumSectionSize(30)
        h.setTextElideMode(Qt.ElideRight)
        self._base = self._measure()
        self._manual = False
        self._fitting = False
        saved = tabs.db.get_setting(key, "")
        if saved:
            try:
                st = json.loads(saved)
                if len(st.get("w", [])) == model.columnCount():
                    self._fitting = True
                    for c, w in enumerate(st["w"]):
                        self.setColumnWidth(c, w)
                    for vis, logical in enumerate(st.get("order", [])):
                        h.moveSection(h.visualIndex(logical), vis)
                    self._fitting = False
                    self._manual = bool(st.get("manual"))
            except (ValueError, TypeError):
                pass
        h.sectionResized.connect(self._user_resized)
        h.sectionMoved.connect(lambda *_a: self._save())
        h.sectionDoubleClicked.connect(lambda _c: self._reset_widths())
        self.corners = RoundCorners(self)
        model.modelReset.connect(self.corners.update)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.selectionModel().selectionChanged.connect(self._sel_changed)

    # ------------------------------------------------------------ ширины
    def _measure(self):
        m = self.model()
        f = QFont(self.font())
        fb = QFont(f); fb.setBold(True)
        cell, bold = QFontMetrics(f), QFontMetrics(fb)
        base, mins = [], []
        for c in range(m.columnCount()):
            hw = bold.horizontalAdvance(m.heads[c]) + 22          # заголовок не обрезаем
            cw = max([bold.horizontalAdvance(str(r[1][c] or "")) for r in m.rows] or [0])
            base.append(max(hw, min(cw, 260) + 22, 56))
            mins.append(hw)
        mins[0], mins[1] = base[0], base[1]                       # номер и статус не сжимаются
        self._mins = mins
        return base

    def _fit(self):
        """Колонки растягиваются на всю ширину (если пользователь не задал свои)."""
        if self._manual:
            return
        # по умолчанию таблица всегда ровно по ширине, без прокрутки: колонки
        # пропорционально растягиваются или сжимаются (длинное - с «…»).
        # Прокрутка появляется, только когда пользователь сам растянет колонки.
        avail = max(1, self.viewport().width())
        base = self._base
        total = sum(base)
        widths = [max(30, int(w * avail / total)) for w in base]
        widths[-1] += avail - sum(widths)
        self._fitting = True
        for c, w in enumerate(widths):
            self.setColumnWidth(c, max(30, w))
        self._fitting = False
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _user_resized(self, *_a):
        if self._fitting:
            return
        self._manual = True
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._save()

    def _reset_widths(self):
        """Двойной щелчок по заголовку - снова авто-ширины."""
        self._manual = False
        self._base = self._measure()
        self._fit()
        self._save()

    def _save(self):
        h = self.horizontalHeader()
        n = self.model().columnCount()
        st = {"w": [self.columnWidth(c) for c in range(n)],
              "order": [h.logicalIndex(v) for v in range(n)], "manual": self._manual}
        self.tabs.db.set_setting(self.key, json.dumps(st))

    # ----------------------------------------------------------- правка
    def edit(self, idx, trigger=QAbstractItemView.AllEditTriggers, event=None):
        """Даты - календарём, статус и списки - выпадающим списком под ячейкой
        (поля поверх ячейки не открываем - текст в ячейке не сдвигается)."""
        m = self.model()
        opening = trigger in (QAbstractItemView.DoubleClicked, QAbstractItemView.SelectedClicked,
                              QAbstractItemView.EditKeyPressed, QAbstractItemView.AnyKeyPressed,
                              QAbstractItemView.AllEditTriggers)
        if idx.isValid() and opening and not m.locked(idx.row(), idx.column()):
            values = self._choices(idx)
            if values is not None:
                rect = self.visualRect(idx)
                g = rect.translated(self.viewport().mapToGlobal(rect.topLeft()) - rect.topLeft())
                cur = idx.data(Qt.EditRole) or ""
                ListPopup(self, g, values, cur,
                          lambda v, i=idx: v != cur and m.setData(i, "" if v == CLEAR else v))
                return False
            f = m.field(idx.column())
            if f is not None and f["data_type"] == "текст":
                # текст (примечание, комментарии) - в отдельном окне, как в блокноте
                it = m.rows[idx.row()][0]
                cur = idx.data(Qt.EditRole) or ""
                dlg = TextEditDialog(self.tabs.app, f"{f['name']} - {it['number']}", cur)
                if dlg.exec() and dlg.text() != cur:
                    m.setData(idx, dlg.text())
                return False
        if idx.isValid() and idx.column() >= 2 and not m.locked(idx.row(), idx.column()):
            f = m.field(idx.column())
            if f and f["data_type"] in DATE_TYPES and trigger in (
                    QAbstractItemView.DoubleClicked, QAbstractItemView.SelectedClicked,
                    QAbstractItemView.EditKeyPressed):
                rect = self.visualRect(idx)
                pos = self.viewport().mapToGlobal(rect.bottomLeft())
                DatePopup(self, pos, idx.data(Qt.EditRole) or "",
                          f["data_type"] == "дата-время",
                          lambda text, i=idx: m.setData(i, text))
                return False
        if trigger is None:
            return super().edit(idx)
        return super().edit(idx, trigger, event)

    def _choices(self, idx):
        m = self.model()
        it = m.rows[idx.row()][0]
        if idx.column() == 1:
            return lc.choices(m.db, it["status"])
        f = m.field(idx.column())
        ch = m.db.choices(f) if f else None
        return [str(c) for c in ch] + [CLEAR] if ch else None

    # --------------------------------------------------------- выделение
    def _sel_changed(self, *_a):
        self.viewport().update()
        rows = sorted({i.row() for i in self.selectionModel().selectedRows()})
        if len(rows) == 1 and not self.tabs._quiet:
            item_id = self.model().rows[rows[0]][0]["id"]
            if item_id != self.tabs.app.selected_id:
                self.tabs.app.highlight_item(item_id)

    def select_ids(self, ids):
        m, sm = self.model(), self.selectionModel()
        sm.clearSelection()
        first = None
        for r, (it, _v) in enumerate(m.rows):
            if it["id"] in ids:
                sm.select(m.index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
                first = r if first is None else first
        if first is not None:
            self.scrollTo(m.index(first, 0))
        self.viewport().update()

    def _menu(self, pos):
        idx = self.indexAt(pos)
        if not idx.isValid():
            return
        m = self.model()
        if not self.selectionModel().isRowSelected(idx.row(), QModelIndex()):
            self.selectRow(idx.row())
        it = m.rows[idx.row()][0]
        menu = item_menu(self.tabs.app, it["id"])
        if not m.locked(idx.row(), idx.column()):
            name = m.full[idx.column()]
            value = idx.data(Qt.EditRole) or ""
            short = value if len(value) < 22 else value[:21] + "…"
            sel = [m.rows[i.row()][0]["id"] for i in self.selectionModel().selectedRows()]
            everyone = [r[0]["id"] for r in m.rows]
            menu.addSeparator()
            if len(sel) > 1:
                menu.addAction(f"«{name}» = {short or '(пусто)'} → выделенным ({len(sel)})",
                               lambda: self.tabs.apply_value(sel, idx.column(), value, m.fields))
            menu.addAction(f"«{name}» = {short or '(пусто)'} → всей партии ({len(everyone)})",
                           lambda: self.tabs.apply_value(everyone, idx.column(), value, m.fields))
        menu.exec(self.viewport().mapToGlobal(pos))


class ItemTabs(QTabWidget):
    """Вкладки по этапам: До отверждения | После отверждения | Сборка | Применение."""

    def __init__(self, app, type_row, items, select_ids=(), include_hidden=False):
        super().__init__()
        self.app, self.db, self.type_row = app, app.db, type_row
        self.items = list(items)
        self.fields = self.db.fields(type_row["id"])
        self.status_colors = {s["name"]: s["color"] for s in self.db.statuses()}
        self.tables = {}
        self._quiet = True
        self.setDocumentMode(False)                 # вкладки по центру (как в Tk-версии)
        for grp in (GROUPS if include_hidden else GROUPS[:-1]):
            fs = [f for f in self.fields if (f["grp"] or "сборка") == grp]
            if not fs:
                continue
            model = ItemModel(self, fs, grp)
            view = ItemTable(self, model, f"qcolw_{type_row['id']}_{grp}")
            self.tables[grp] = view
            holder = QWidget()
            lay = QVBoxLayout(holder)
            lay.setContentsMargins(4, 4, 4, 4)
            lay.addWidget(view)
            self.addTab(holder, GROUP_TITLES[grp])
        last = self.db.get_setting("table_tab")
        for k in range(self.count()):
            if self.tabText(k) == last:
                self.setCurrentIndex(k)
        self.currentChanged.connect(lambda _i: self.db.set_setting("table_tab",
                                                                    self.tabText(self.currentIndex())))
        self.select_items(set(select_ids))
        self._quiet = False

    def has_item(self, item_id):
        return any(item_id == it["id"] for it in self.items)

    def select_items(self, ids):
        self._quiet = True
        for v in self.tables.values():
            v.select_ids(set(ids))
        self._quiet = False

    def selected_item_id(self):
        w = self.currentWidget()
        for v in self.tables.values():
            if v.parent() is w:
                rows = v.selectionModel().selectedRows()
                return v.model().rows[rows[0].row()][0]["id"] if rows else None
        return None

    def reload(self, ids=None):
        for v in self.tables.values():
            v.model().reload(ids)
            v.corners.update()

    # -------------------------------------------------------------- правка
    def apply_value(self, ids, col, value, fields):
        """Записать значение графы col (1 - статус) всем изделиям ids."""
        app, db = self.app, self.db
        asked = {}

        def pw(reason):                      # пароль спрашиваем один раз на всю группу
            if "ok" not in asked:
                n = f"{len(ids)} шт.: " if len(ids) > 1 else ""
                asked["ok"] = ask_password(app, db, n + reason)
            return asked["ok"]
        if col == 1:
            changed = [i for i in ids if lc.change_status(db, i, value, ask_password=pw)]
            self.reload()
            if changed:
                app.soft_update(changed)
            return
        f = fields[col - 2]
        if f["data_type"] in DATE_TYPES and value and tp_calc.parse_dt(value) is None:
            QMessageBox.critical(app, "Дата", f"Не распознано: {value}")
            self.reload(ids)
            return
        done = []
        for item_id in ids:
            if f["name"] in ("Начало отверждения", "Конец отверждения") and value:
                when = tp_calc.parse_dt(value)
                ok = (lc.set_cure_start if f["name"].startswith("Начало") else lc.set_cure_end)(
                    db, item_id, when, ask_password=pw)
                if not ok:
                    continue
            else:
                db.set_value(item_id, f["name"], value)
            done.append(item_id)
        self.reload(ids)
        if done:
            app.soft_update(done)


# ===================================================== окно для длинного текста
class TextEditDialog(QDialog):
    """Окно как «Блокнот»: большой многострочный текст, размер меняется мышью.
    Ctrl+Enter - сохранить, Esc - отмена."""

    def __init__(self, parent, title, text):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(720, 460)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        lay = QVBoxLayout(self)
        self.edit = QPlainTextEdit(text)
        f = self.edit.font(); f.setPointSizeF(11); self.edit.setFont(f)
        self.edit.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.edit.setStyleSheet("QPlainTextEdit { border-radius: 8px; padding: 8px; }")
        lay.addWidget(self.edit, 1)
        row = QHBoxLayout()
        hint = QLabel("Ctrl+Enter - сохранить, Esc - отмена")
        hint.setStyleSheet("color: #9A9A9A;")
        row.addWidget(hint); row.addStretch(1)
        cancel = QPushButton("Отмена"); cancel.clicked.connect(self.reject)
        ok = QPushButton("Сохранить"); ok.clicked.connect(self.accept); ok.setDefault(False)
        row.addWidget(cancel); row.addWidget(ok)
        lay.addLayout(row)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.accept)
        QShortcut(QKeySequence("Ctrl+Enter"), self, activated=self.accept)
        self.edit.setFocus()
        self.edit.moveCursor(self.edit.textCursor().MoveOperation.End)

    def text(self):
        return self.edit.toPlainText().strip()


# ================================================================ меню ПКМ
def item_menu(app, item_id):
    """Общее меню ПКМ для строки таблицы и плитки."""
    import dialogs_qt as dq
    db = app.db
    it = db.item(item_id)
    menu = QMenu(app)
    for nxt in lc.forward(it["status"])[:3]:
        menu.addAction(f"→ {nxt}", lambda n=nxt: app.set_item_status(item_id, n))
    status = menu.addMenu("Статус")
    for name in lc.choices(db, it["status"])[1:]:
        status.addAction(name, lambda n=name: app.set_item_status(item_id, n))
    menu.addSeparator()
    # деление: каждый вариант отдельным пунктом; невозможные - серые, с причиной
    for t, why in db.split_options(item_id):
        act = menu.addAction(f"⑂ Разделить на {t['name']}…" + (f"   ⛔ {why}" if why else ""),
                             lambda tid=t["id"]: (setattr(app, "selected_id", item_id),
                                                  dq.SplitDialog(app, item_id, tid).exec()))
        act.setEnabled(not why)
    menu.addAction("Расширенные параметры…", lambda: dq.ExtraParams(app, item_id).exec())
    menu.addAction("Карточка изделия (?)", lambda: dq.InfoWindow(app, item_id).exec())
    batch = db.batch(it["batch_id"])
    menu.addSeparator()
    menu.addAction(f"Переименовать изделие {it['number']}… 🔒",
                   lambda: app.rename("item", item_id, it["number"]))
    menu.addAction(f"Переименовать партию {batch['number']}… 🔒",
                   lambda: app.rename("batch", batch["id"], batch["number"]))
    return menu


def plan_menu(app, item_id, global_pos):
    """Правый клик по плитке запланированной партии."""
    import dialogs_qt as dq
    db = app.db
    it = db.item(item_id)
    batch = db.batch(it["batch_id"])
    t = app.logic.type_row(it["type_id"])
    start = tp_calc.parse_dt(batch["tp_start"])
    menu = QMenu(app)

    def start_at(ns):
        plan_ids = [x["id"] for x in db.items(batch_id=batch["id"]) if x["status"] == lc.PLAN]
        dest = db.move_batch(batch["id"], f"{t['prefix']}{ns:%d%m%Y}", tp_calc.fmt_dt(ns),
                             ns.strftime(tp_calc.DATE_FMT))
        for x in plan_ids:
            lc.change_status(db, x, lc.WORK, when=ns)
        db.log("старт ТП", db.batch(dest)["number"], "tp_start", "", tp_calc.fmt_dt(ns))
        db.con.commit()
        app.refresh(select=item_id)

    def start_now():
        now = datetime.now().replace(second=0, microsecond=0)
        start_at(now.replace(minute=now.minute - now.minute % 5))

    def start_pick():
        DatePopup(app, global_pos, tp_calc.fmt_dt(datetime.now()), True,
                  lambda text: tp_calc.parse_dt(text) and start_at(tp_calc.parse_dt(text)),
                  allow_clear=False)

    menu.addAction("▶ В работу: начать ТП сейчас (вся партия)", start_now)
    menu.addAction("▶ В работу: начать ТП… (дата и время)", start_pick)
    menu.addSeparator()
    move = menu.addMenu(f"Перенести партию {batch['number']} на")
    today = datetime.now().date()
    for i in range(15):
        d = today + timedelta(days=i)
        ns = datetime.combine(d, start.time() if start else dtime(9))

        def do_move(ns=ns):
            db.move_batch(batch["id"], f"{t['prefix']}{ns:%d%m%Y}", tp_calc.fmt_dt(ns),
                          ns.strftime(tp_calc.DATE_FMT))
            app.refresh(select=item_id)
        mark = "  (выходной)" if d.weekday() not in tp_calc.WORK_DAYS else ""
        move.addAction(day_label(d) + mark, do_move)

    def remove():
        if QMessageBox.question(app, "План", f"Убрать {it['number']} из плана?") == QMessageBox.Yes:
            db.delete_item(item_id)
            app.selected_id = None
            app.refresh()
    menu.addAction(f"Убрать {it['number']} из плана", remove)
    menu.addSeparator()
    menu.addAction("Расширенные параметры…", lambda: dq.ExtraParams(app, item_id).exec())
    menu.exec(global_pos)


# ================================================================== план
class PlanBar(QFrame):
    """План одной строкой: День | ТП с | Шт | Отв., ч | Снятие (+ «＋ В план»)."""

    HEAD = ["День", "ТП с", "Шт", "Отв., ч", "Снятие"]
    STRETCH = [3, 2, 1, 2, 3]

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setProperty("card", True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        top = QHBoxLayout()
        t = QLabel("План"); t.setStyleSheet("font-weight: bold; font-size: 11pt;")
        top.addWidget(t)
        top.addStretch(1)
        self.warn = QLabel(""); self.warn.setStyleSheet("color: #E04040;")
        top.addWidget(self.warn)
        add = QPushButton("＋ В план"); add.clicked.connect(self.add)
        top.addWidget(add)
        lay.addLayout(top)
        today = datetime.now().date()
        self.days = [today + timedelta(days=i) for i in range(21)]
        times = sorted(set([f"{h:02d}:00" for h in range(7, 19)] + ["08:30", "09:30", "13:30"]))
        db = app.db
        nxt = next((i for i, d in enumerate(self.days[1:], 1)
                    if d.weekday() in tp_calc.WORK_DAYS and d not in tp_calc.HOLIDAYS), 1)
        self.day = self.days[nxt]                   # день ТП - выбирается календарём
        self.model = _PlanModel(self, [self._short(self.day), db.get_setting("plan_time", "09:00") or "09:00",
                                       "2", db.get_setting("plan_cure", "150") or "150", ""],
                                {1: times})
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setItemDelegate(_PlanDelegate(self.view, self.model))
        self.view.verticalHeader().hide()
        self.view.setFrameShape(QFrame.NoFrame)
        self.view.setShowGrid(False)
        self.view.setSelectionMode(QAbstractItemView.NoSelection)
        self.view.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # фон под строкой - цвета панели (была белая полоса под таблицей)
        self.view.setStyleSheet(f"QTableView {{ background: {PANEL}; gridline-color: #C8C8C8; }}")
        h = self.view.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Stretch)
        h.setSectionResizeMode(4, QHeaderView.ResizeToContents)   # «Снятие» - целиком
        h.setDefaultAlignment(Qt.AlignCenter)
        rh = QFontMetrics(self.view.font()).height() + 12
        self.view.verticalHeader().setDefaultSectionSize(rh)
        self.view.setFixedHeight(h.sizeHint().height() + rh)
        QTimer.singleShot(0, self._fit_height)
        self.corners = RoundCorners(self.view)
        self.view.clicked.connect(self._cell_clicked)
        lay.addWidget(self.view)
        self.update_preview()

    def _fit_height(self):
        """Высота - ровно заголовок + строка (без остатка снизу)."""
        v = self.view
        v.setFixedHeight(v.horizontalHeader().height() + v.rowHeight(0) + 2)   # +2 - запас под масштаб
        self.corners.update()

    def _vals(self):
        return self.model.vals

    def start(self):
        day, hhmm = self._vals()[0], self._vals()[1]
        hh, mm = map(int, str(hhmm).split(":"))
        return datetime.combine(self.day, dtime(hh, mm))

    @staticmethod
    def _short(d):
        return f"{WEEKDAYS[d.weekday()]} {d:%d.%m}"

    def _cell_clicked(self, idx):
        if idx.column() == 1:                        # время ТП - барабанами, как в будильнике
            rect = self.view.visualRect(idx)
            g = rect.translated(self.view.viewport().mapToGlobal(rect.topLeft()) - rect.topLeft())
            TimePopup(self, g, self.model.vals[1], lambda v: self.model.setData(idx, v))
            return
        if idx.column() != 0:
            return
        rect = self.view.visualRect(idx)
        DatePopup(self, self.view.viewport().mapToGlobal(rect.bottomLeft()),
                  self.day.strftime(tp_calc.DATE_FMT), False, self._set_day, allow_clear=False)

    def _set_day(self, text):
        d = tp_calc.parse_dt(text)
        if d:
            self.day = d.date()
            self.model.set_val(0, self._short(self.day))
            self.update_preview()

    def _num(self, col, default):
        try:
            return float(str(self._vals()[col]).replace(",", "."))
        except (ValueError, IndexError):
            return default

    def update_preview(self):
        t = self.app.current_type
        if not t:
            return
        try:
            start = self.start()
        except (KeyError, ValueError):
            return
        p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"], target=self._num(3, 150.0))
        self.model.set_val(4, f"{WEEKDAYS[p.cure_end.weekday()]} {p.cure_end:%d.%m %H:%M}")
        warn = []
        if p.extended:
            warn.append(f"снятие в нерабочее время -> {p.cure_hours:g} ч")
        if start.weekday() not in tp_calc.WORK_DAYS:
            warn.append("ТП в выходной")
        self.warn.setText("⚠ " + ", ".join(warn) if warn else "")

    def add(self):
        app, db, t = self.app, self.app.db, self.app.current_type
        n, cure = int(self._num(2, 0)), self._num(3, 150.0)
        if not t or n < 1 or cure <= 0:
            QMessageBox.critical(app, "План", "Количество и отверждение - положительные числа")
            return
        start = self.start()
        if start < datetime.now() - timedelta(hours=1):
            if QMessageBox.question(app, "План", "Это время уже прошло. Всё равно добавить?") \
                    != QMessageBox.Yes:
                return
        number = f"{t['prefix']}{start:%d%m%Y}"
        values = {"Дата заливки": start.strftime(tp_calc.DATE_FMT)}
        batch = db.batch_by_number(number)
        if batch:
            ids = [db.add_item(batch["id"], values=values, commit=False, status="План")
                   for _ in range(n)]
            db.con.commit()
        else:
            _bid, ids = db.create_batch(t["id"], number, tp_calc.fmt_dt(start), n_items=n,
                                        values=values, cure_hours=cure)
        db.set_setting("plan_time", self._vals()[1])
        db.set_setting("plan_cure", f"{cure:g}")
        app.refresh(select=ids[0])


class _PlanModel(QAbstractTableModel):
    def __init__(self, bar, vals, combos):
        super().__init__()
        self.bar, self.vals, self.combos = bar, vals, combos

    def rowCount(self, _p=QModelIndex()):
        return 1

    def columnCount(self, _p=QModelIndex()):
        return 5

    def headerData(self, s, o, role=Qt.DisplayRole):
        return PlanBar.HEAD[s] if o == Qt.Horizontal and role == Qt.DisplayRole else None

    def flags(self, idx):
        fl = Qt.ItemIsEnabled
        return fl | Qt.ItemIsEditable if idx.column() in (2, 3) else fl

    def data(self, idx, role=Qt.DisplayRole):
        if role in (Qt.DisplayRole, Qt.EditRole):
            return self.vals[idx.column()]
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignCenter)
        if role == Qt.ForegroundRole:
            return QColor("black")
        if role == Qt.BackgroundRole:
            return QColor("white")
        return None

    def set_val(self, col, v):
        self.vals[col] = v
        self.dataChanged.emit(self.index(0, col), self.index(0, col))

    def setData(self, idx, value, role=Qt.EditRole):
        self.set_val(idx.column(), str(value))
        try:
            self.bar.update_preview()
        except RuntimeError:                      # окно уже закрывается
            pass
        return True


class _PlanDelegate(QStyledItemDelegate):
    def __init__(self, view, model):
        super().__init__(view)
        self.model = model

    def createEditor(self, parent, opt, idx):
        values = self.model.combos.get(idx.column())
        if values:
            cb = QComboBox(parent)
            cb.addItems(values)
            cb.setStyleSheet("QComboBox { background: white; color: black; border: 2px solid #4F81BD;"
                             " border-radius: 6px; padding: 0 22px 0 6px; }")
            cb.activated.connect(lambda _i, c=cb: (self.commitData.emit(c), self.closeEditor.emit(c)))
            return cb
        e = QLineEdit(parent)
        e.setAlignment(Qt.AlignCenter)
        e.setStyleSheet("QLineEdit { background: #EAF1FB; color: black; border: none;"
                        " border-radius: 0; padding: 0; margin: 0; }")
        return e

    def setEditorData(self, ed, idx):
        v = idx.data(Qt.EditRole) or ""
        if isinstance(ed, QComboBox):
            ed.setCurrentIndex(max(0, ed.findText(v)))
            QTimer.singleShot(0, ed.showPopup)
        else:
            ed.setText(v)
            ed.selectAll()

    def setModelData(self, ed, model, idx):
        model.setData(idx, ed.currentText() if isinstance(ed, QComboBox) else ed.text())

    def updateEditorGeometry(self, ed, opt, idx):
        ed.setGeometry(opt.rect)

    def paint(self, painter, opt, idx):
        super().paint(painter, opt, idx)
        if idx.column() < self.model.columnCount() - 1:      # разделитель колонок (без сетки -
            painter.save()                                   # иначе линия под строкой)
            painter.setPen(QColor("#C8C8C8"))
            painter.drawLine(opt.rect.topRight(), opt.rect.bottomRight())
            painter.restore()
