# -*- coding: utf-8 -*-
"""
Учёт изделий - ПРЕВЬЮ на Qt (PySide6) для сравнения с версией на Tk.

Ограниченный функционал: внешний вид, плитки, график, таблица с правкой.
Логика (база, жизненный цикл, расчёт ТП) - та же, из папки проекта.

Работает на КОПИИ базы: qt_preview/preview.sqlite (создаётся из
app_data/registry.sqlite при первом запуске; чтобы взять свежую - удалите копию).

Запуск:  pip install PySide6   затем   python qt_preview/app_qt.py
Пароль - как в основной программе (по умолчанию 1234).

Что есть:
  * тулбар, полоса проектов, фильтр статуса, поиск по номеру;
  * строка плана (таблица в одну строку) и «＋ В план»;
  * поток плиток по партиям (Ctrl / Shift - несколько), ПКМ - статус, переименование 🔒;
  * подвижные разделители (QSplitter) - без рывков, положение запоминается;
  * график «Масса топлива - Дата заливки»: кольцо выбранного, пунктир партии, клик по точке;
  * таблица по вкладкам: колонки тянутся и переставляются мышью, Ctrl/Shift - несколько
    строк, правка одной выделенной ячейки -> всем выделенным; дата - календарь,
    варианты - список; ПКМ по ячейке - «→ выделенным / всей партии».
Нет: импорт/экспорт, синхронизация, деление, типы, справочники, гистограмма, Гантт.
"""

import json
import os
import shutil
import sys
from collections import defaultdict
from datetime import datetime, timedelta, time as dtime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from PySide6.QtCore import (Qt, QAbstractTableModel, QModelIndex, QRectF, QSize, QSettings,
                            QDateTime, Signal, QPoint, QItemSelectionModel)
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QBrush, QAction, QFontMetrics
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                               QPushButton, QLabel, QSplitter, QScrollArea, QFrame,
                               QTableView, QTabWidget, QHeaderView, QStyledItemDelegate,
                               QComboBox, QDateTimeEdit, QDateEdit, QLineEdit, QMenu,
                               QInputDialog, QMessageBox, QAbstractItemView, QSizePolicy,
                               QButtonGroup, QStyleOptionViewItem)

import matplotlib
matplotlib.use("QtAgg")
import matplotlib.dates as mdates
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
import numpy as np

import tp_calc
import lifecycle as lc
from db import Database, DB_PATH, GROUPS, GROUP_TITLES

# ----------------------------------------------------------------- палитра
BG = "#242424"          # окно
PANEL = "#2B2B2B"       # панели (как CTkFrame в тёмной теме)
PANEL2 = "#333333"
BTN = "#3B3B3B"
BTN_HOVER = "#4A4A4A"
TEXT = "#DCE4EE"
ACCENT = "#B0C4DE"      # lightsteelblue
RADIUS = 12

STYLE = f"""
QMainWindow, QWidget#root {{ background: {BG}; }}
QWidget {{ color: {TEXT}; font-size: 10pt; }}
QFrame.card {{ background: {PANEL}; border-radius: {RADIUS}px; }}
QPushButton {{ background: {BTN}; border: none; border-radius: 6px; padding: 5px 10px; }}
QPushButton:hover {{ background: {BTN_HOVER}; }}
QPushButton:checked {{ background: {ACCENT}; color: black; font-weight: bold; }}
QPushButton.project {{ background: white; color: black; font-weight: bold; padding: 6px; }}
QPushButton.project:checked {{ background: {ACCENT}; }}
QComboBox, QLineEdit {{ background: {PANEL2}; border: 1px solid #444; border-radius: 6px;
                        padding: 3px 8px; }}
QComboBox QAbstractItemView {{ background: white; color: black;
                               selection-background-color: {ACCENT}; selection-color: black; }}
QSplitter::handle {{ background: {BG}; }}
QSplitter::handle:horizontal {{ width: 8px; }}
QSplitter::handle:vertical {{ height: 8px; }}
QSplitter::handle:hover {{ background: #3A4656; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #5A5A5A; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #5A5A5A; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QTabWidget::pane {{ border: none; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: #E8E8E8; color: black; border-radius: 6px; padding: 4px 12px;
               margin: 2px; }}
QTabBar::tab:selected {{ background: {ACCENT}; font-weight: bold; }}
QTableView {{ background: {PANEL}; border: none; border-radius: {RADIUS}px;
              gridline-color: #9A9A9A; color: black; outline: 0; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {ACCENT}; color: black; font-weight: bold; border: none;
                        border-right: 1px solid #7F95B3; padding: 4px; }}
QHeaderView::section:first {{ border-top-left-radius: {RADIUS}px; }}
QHeaderView::section:last {{ border-top-right-radius: {RADIUS}px; border-right: none; }}
QMenu {{ background: #F0F0F0; color: black; border: 1px solid #999; }}
QMenu::item:selected {{ background: {ACCENT}; }}
QToolTip {{ background: #FFFFE0; color: black; border: 1px solid black; }}
"""


def card(widget_cls=QFrame):
    w = widget_cls()
    w.setProperty("class", "card")
    return w


# ------------------------------------------------- логика из основной программы
class Logic:
    """Расчёты основной программы (main.App) без её окна."""
    F_TP, F_CURE = "ТП, ч (факт)", "Отверждение, ч (факт)"

    def __init__(self, db):
        self.db = db
        self._calc_fields = []

    def type_row(self, type_id):
        return self.db.one("SELECT * FROM item_type WHERE id=?", type_id)


def _borrow():
    import main as tk_main                    # только функции; окно Tk не создаётся
    for name in ("item_plan", "calc_values", "display_values", "substatus", "_enrich"):
        setattr(Logic, name, tk_main.App.__dict__[name])
    return tk_main.sub_color


sub_color = _borrow()
from stats_panel import POINT_COLORS                 # цвета точек - как в основной программе


def ask_password(parent, reason, db):
    text, ok = QInputDialog.getText(parent, "Пароль", f"{reason}\nПароль:", QLineEdit.Password)
    if not ok:
        return False
    if db.check_password(text):
        return True
    QMessageBox.warning(parent, "Пароль", "Неверный пароль")
    return False


# ======================================================================= плитки
class TileFlow(QWidget):
    """Поток плиток, нарисованный QPainter'ом (одна поверхность - плавная прокрутка)."""
    clicked = Signal(int, str)            # item_id, mode ("" / "ctrl" / "shift")
    context = Signal(int, QPoint)

    TW, TH, GAP = 118, 98, 6

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.blocks = []                  # [(header_text, [spec...])]
        self.rects = {}                   # item_id -> QRectF
        self.setMouseTracking(True)
        self.f_head = QFont(); self.f_head.setBold(True); self.f_head.setPointSizeF(10.5)
        self.f_num = QFont(); self.f_num.setBold(True); self.f_num.setPointSizeF(10.5)
        self.f_small = QFont(); self.f_small.setPointSizeF(8)

    def set_blocks(self, blocks):
        self.blocks = blocks
        self._layout()
        self.update()

    def _cols(self):
        return max(1, (self.width() - 8 + self.GAP) // (self.TW + self.GAP))

    def _layout(self):
        self.rects, self.heads = {}, []
        y, cols = 6, self._cols()
        fh = QFontMetrics(self.f_head).height()
        for head, specs in self.blocks:
            y += 10
            self.heads.append((head, y))
            y += fh + 4
            for k, s in enumerate(specs):
                r, c = divmod(k, cols)
                self.rects[s["id"]] = QRectF(4 + c * (self.TW + self.GAP),
                                             y + r * (self.TH + self.GAP), self.TW, self.TH)
            y += ((len(specs) + cols - 1) // cols) * (self.TH + self.GAP)
        self.setMinimumHeight(y + 10)

    def resizeEvent(self, e):
        self._layout()
        super().resizeEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self.f_head)
        p.setPen(QColor(TEXT))
        fm = QFontMetrics(self.f_head)
        for head, y in self.heads:
            p.drawText(6, y + fm.ascent(), head)
        sel, multi = self.app.selected_id, self.app.multi_sel
        for _head, specs in self.blocks:
            for s in specs:
                r = self.rects.get(s["id"])
                if r is None:
                    continue
                if s["id"] == sel:
                    pen = QPen(QColor("#C00000"), 3)
                elif s["id"] in multi:
                    pen = QPen(QColor("#E07B00"), 3)
                elif s["planned"]:
                    pen = QPen(QColor("#2F5597"), 2)
                else:
                    pen = QPen(QColor("#7F7F7F"), 1)
                p.setPen(pen)
                p.setBrush(QColor(s["color"]))
                p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 10, 10)
                y = r.top() + 8
                for k, (text, fg) in enumerate(s["lines"][:5]):
                    f = self.f_num if k == 0 else self.f_small
                    p.setFont(f)
                    p.setPen(QColor(fg))
                    fmm = QFontMetrics(f)
                    p.drawText(int(r.left() + 9), int(y + fmm.ascent()),
                               fmm.elidedText(text, Qt.ElideRight, int(r.width() - 14)))
                    y += fmm.height() + (2 if k == 0 else 0)
        p.end()

    def _hit(self, pos):
        for i, r in self.rects.items():
            if r.contains(pos):
                return i
        return None

    def mousePressEvent(self, e):
        i = self._hit(e.position())
        if i is None:
            return
        if e.button() == Qt.RightButton:
            self.context.emit(i, e.globalPosition().toPoint())
            return
        mods = e.modifiers()
        mode = "ctrl" if mods & Qt.ControlModifier else "shift" if mods & Qt.ShiftModifier else ""
        self.clicked.emit(i, mode)

    def mouseMoveEvent(self, e):
        self.setCursor(Qt.PointingHandCursor if self._hit(e.position()) else Qt.ArrowCursor)

    def ensure_visible(self, item_id, area):
        r = self.rects.get(item_id)
        if r:
            area.ensureVisible(int(r.center().x()), int(r.center().y()), 10, int(self.TH))


# ======================================================================== график
class Chart(QFrame):
    picked = Signal(int)

    def __init__(self):
        super().__init__()
        self.setProperty("class", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(RADIUS, RADIUS, RADIUS, 6)
        top = QHBoxLayout()
        for t, on in (("Разброс", True), ("Гистограмма", False), ("Этапы (Гантт)", False)):
            b = QPushButton(t)
            b.setCheckable(True)
            b.setChecked(on)
            b.setEnabled(on)
            top.addWidget(b)
        top.addStretch(1)
        top.addWidget(QLabel("Ось X: Дата заливки    Ось Y: Масса топлива"))
        lay.addLayout(top)
        self.fig = Figure(facecolor=PANEL)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setStyleSheet(f"background: {PANEL};")
        lay.addWidget(self.canvas, 1)
        self.tb = NavigationToolbar2QT(self.canvas, self)
        self.tb.setStyleSheet(f"background: {PANEL}; border: none;")
        lay.addWidget(self.tb)
        self.canvas.mpl_connect("button_press_event", self._click)
        self.pts, self.batch_of = {}, {}
        self._ring = self._mates = None

    def set_data(self, rows, status_colors):
        ax = self.ax
        ax.clear()
        ax.set_facecolor("#2F2F2F")
        for side in ax.spines.values():
            side.set_color("#888")
        ax.tick_params(colors=TEXT, labelsize=8)
        ax.grid(alpha=0.25)
        xs, ys, cs, ids = [], [], [], []
        self.batch_of = {}
        for it, vals, _plan in rows:
            x = tp_calc.parse_dt(vals.get("Дата заливки"))
            try:
                y = float(str(vals.get("Масса топлива", "")).replace(",", "."))
            except ValueError:
                continue
            if x is None or y <= 0:
                continue
            xs.append(mdates.date2num(x)); ys.append(y); ids.append(it["id"])
            cs.append(status_colors.get(it["status"], "#4BACC6"))
            self.batch_of[it["id"]] = it["batch_id"]
        self.pts = {i: (x, y) for i, x, y in zip(ids, xs, ys)}
        if xs:
            ax.scatter(xs, ys, c=cs, edgecolors="k", linewidths=0.6, s=46, zorder=3)
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m.%y"))
        ax.set_xlabel("Дата заливки", color=TEXT)
        ax.set_ylabel("Масса топлива", color=TEXT)
        self._mates = ax.scatter([], [], s=170, facecolors="none", edgecolors="red",
                                 linewidths=1.4, linestyle=(0, (2, 2)), zorder=4)
        self._ring = ax.scatter([], [], s=170, facecolors="none", edgecolors="red",
                                linewidths=2, zorder=5)
        self.fig.tight_layout()
        self.canvas.draw_idle()

    def highlight(self, item_id):
        if self._ring is None:
            return
        p = self.pts.get(item_id)
        self._ring.set_offsets([p] if p else np.empty((0, 2)))
        b = self.batch_of.get(item_id)
        mates = [self.pts[i] for i, bb in self.batch_of.items()
                 if b is not None and bb == b and i != item_id and i in self.pts]
        self._mates.set_offsets(mates or np.empty((0, 2)))
        self.canvas.draw_idle()

    def _click(self, ev):
        if ev.inaxes is not self.ax or not self.pts or self.tb.mode:
            return
        tr = self.ax.transData
        best, dist = None, 1e9
        for i, (x, y) in self.pts.items():
            px_, py_ = tr.transform((x, y))
            d = (px_ - ev.x) ** 2 + (py_ - ev.y) ** 2
            if d < dist:
                best, dist = i, d
        if best is not None and dist < 30 ** 2:
            self.picked.emit(best)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        try:
            self.fig.tight_layout()
        except Exception:
            pass


# ======================================================================= таблица
class ItemModel(QAbstractTableModel):
    def __init__(self, app, items, fields, grp):
        super().__init__()
        self.app, self.db = app, app.db
        self.items, self.fields, self.grp = items, fields, grp
        self.heads = ["№", "Исход" if grp == "применение" else "Статус"] + \
            [f["name"] + (f", {f['unit']}" if f["unit"] else "") for f in fields]
        self.reload()

    def reload(self):
        self.rows = []
        for it in self.items:
            it = self.db.item(it["id"])
            self.rows.append((it, [it["number"], it["status"]] +
                              self.app.logic.display_values(it, self.fields)))
        self.layoutChanged.emit()

    def rowCount(self, _p=QModelIndex()):
        return len(self.rows)

    def columnCount(self, _p=QModelIndex()):
        return len(self.heads)

    def headerData(self, s, orient, role=Qt.DisplayRole):
        if orient == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return self.heads[s]
            if role == Qt.ToolTipRole:
                return self.heads[s]
        return None

    def field(self, col):
        return self.fields[col - 2] if col >= 2 else None

    def locked(self, row, col):
        it = self.rows[row][0]
        f = self.field(col)
        if col == 0:
            return True
        if f and f["calc"] in ("pct_nominal", "pct_short", "cure_hours"):
            return True
        if col >= 2 and not lc.editable(it["status"]):
            return True
        if f and it["status"] == lc.WORK and f["name"] in ("Начало отверждения", "Конец отверждения"):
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
            return str(vals[idx.column()] or "")
        if role == Qt.BackgroundRole:
            return QColor(self.app.status_colors.get(it["status"], "#FFFFFF"))
        if role == Qt.ForegroundRole:
            return QColor("black")
        if role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        return None

    def setData(self, idx, value, role=Qt.EditRole):
        if role != Qt.EditRole:
            return False
        view = self.app.table_views.get(self.grp)
        rows = {i.row() for i in view.selectionModel().selectedIndexes()} if view else set()
        targets = rows if idx.row() in rows and len(rows) > 1 else {idx.row()}
        ids = [self.rows[r][0]["id"] for r in sorted(targets)]
        self.app.apply_value(ids, idx.column(), str(value), self.fields)
        return True


class CellDelegate(QStyledItemDelegate):
    """Редакторы: список вариантов / календарь / строка. Выделенная строка - жирная и темнее."""

    def __init__(self, app, model):
        super().__init__()
        self.app, self.model = app, model

    def initStyleOption(self, opt, idx):
        super().initStyleOption(opt, idx)
        view = self.app.table_views.get(self.model.grp)
        if view and view.selectionModel().isRowSelected(idx.row(), QModelIndex()):
            opt.font.setBold(True)
            opt.backgroundBrush = QBrush(QColor(self.model.data(idx, Qt.BackgroundRole)).darker(122))

    def paint(self, painter, opt, idx):
        o = QStyleOptionViewItem(opt)
        self.initStyleOption(o, idx)
        from PySide6.QtWidgets import QStyle
        o.state &= ~QStyle.State_Selected
        o.state &= ~QStyle.State_HasFocus
        painter.fillRect(o.rect, o.backgroundBrush)
        super().paint(painter, o, idx)

    def createEditor(self, parent, opt, idx):
        col = idx.column()
        it = self.model.rows[idx.row()][0]
        if col == 1:
            cb = QComboBox(parent)
            cb.addItems(lc.choices(self.app.db, it["status"]))
            return cb
        f = self.model.field(col)
        ch = self.app.db.choices(f) if f else None
        if ch:
            cb = QComboBox(parent)
            cb.setEditable(False)
            cb.addItems([""] + [str(c) for c in ch])
            return cb
        if f and f["data_type"] in ("дата", "дата-время"):
            w = QDateTimeEdit(parent) if f["data_type"] == "дата-время" else QDateEdit(parent)
            w.setCalendarPopup(True)
            w.setDisplayFormat("dd.MM.yyyy HH:mm" if f["data_type"] == "дата-время" else "dd.MM.yyyy")
            return w
        e = QLineEdit(parent)
        e.setAlignment(Qt.AlignCenter)
        return e

    def setEditorData(self, ed, idx):
        v = idx.data(Qt.EditRole) or ""
        if isinstance(ed, QComboBox):
            k = ed.findText(v)
            ed.setCurrentIndex(max(0, k))
            ed.showPopup()
        elif isinstance(ed, QDateTimeEdit):
            d = tp_calc.parse_dt(v) or datetime.now()
            ed.setDateTime(QDateTime(d))
        else:
            ed.setText(v)

    def setModelData(self, ed, model, idx):
        if isinstance(ed, QComboBox):
            model.setData(idx, ed.currentText())
        elif isinstance(ed, QDateTimeEdit):
            d = ed.dateTime().toPython()
            f = self.model.field(idx.column())
            text = tp_calc.fmt_dt(d) if f["data_type"] == "дата-время" else d.strftime(tp_calc.DATE_FMT)
            if text != (idx.data(Qt.EditRole) or ""):
                model.setData(idx, text)
        else:
            if ed.text() != (idx.data(Qt.EditRole) or ""):
                model.setData(idx, ed.text())


class ItemTable(QTableView):
    def __init__(self, app, model, key):
        super().__init__()
        self.app, self.key = app, key
        self.setModel(model)
        self.setItemDelegate(CellDelegate(app, model))
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked |
                             QAbstractItemView.EditKeyPressed)
        self.verticalHeader().hide()
        self.setShowGrid(True)
        self.setCornerButtonEnabled(False)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        h = self.horizontalHeader()
        h.setSectionsMovable(True)                 # колонки можно переставлять мышью
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setStretchLastSection(True)
        h.setHighlightSections(False)
        self.verticalHeader().setDefaultSectionSize(30)
        self.resizeColumnsToContents()
        for c in range(model.columnCount()):          # запас под жирный шрифт выделенной строки
            self.setColumnWidth(c, self.columnWidth(c) + 28)
        st = app.settings.value(key)
        if st:
            h.restoreState(st)
        h.sectionResized.connect(lambda *_a: app.settings.setValue(key, h.saveState()))
        h.sectionMoved.connect(lambda *_a: app.settings.setValue(key, h.saveState()))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.selectionModel().selectionChanged.connect(self._sel_changed)

    def _sel_changed(self, *_a):
        self.viewport().update()
        rows = sorted({i.row() for i in self.selectionModel().selectedRows()})
        if len(rows) == 1:
            self.app.select(self.model().rows[rows[0]][0]["id"], from_table=True)

    def _menu(self, pos):
        idx = self.indexAt(pos)
        if not idx.isValid():
            return
        m = self.model()
        it = m.rows[idx.row()][0]
        menu = self.app.item_menu(it["id"])
        if not m.locked(idx.row(), idx.column()):
            name = m.heads[idx.column()]
            value = idx.data(Qt.EditRole) or ""
            short = value if len(value) < 22 else value[:21] + "…"
            sel = [m.rows[i.row()][0]["id"] for i in self.selectionModel().selectedRows()]
            everyone = [r[0]["id"] for r in m.rows]
            menu.addSeparator()
            if len(sel) > 1:
                menu.addAction(f"«{name}» = {short or '(пусто)'} → выделенным ({len(sel)})",
                               lambda: self.app.apply_value(sel, idx.column(), value, m.fields))
            menu.addAction(f"«{name}» = {short or '(пусто)'} → всей партии ({len(everyone)})",
                           lambda: self.app.apply_value(everyone, idx.column(), value, m.fields))
        menu.exec(self.viewport().mapToGlobal(pos))


# ===================================================================== план
class PlanRow(QFrame):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setProperty("class", "card")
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
        row = QHBoxLayout(); row.setSpacing(0)
        holder = QFrame()
        holder.setStyleSheet(f"QFrame {{ background: white; border-radius: {RADIUS}px; }}"
                             "QLabel { color: black; }")
        g = QVBoxLayout(holder); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(0)
        head = QFrame(); head.setStyleSheet(
            f"background: {ACCENT}; border-top-left-radius: {RADIUS}px;"
            f"border-top-right-radius: {RADIUS}px; border-bottom-left-radius: 0;"
            "border-bottom-right-radius: 0;")
        hl = QHBoxLayout(head); hl.setContentsMargins(6, 3, 6, 3)
        body = QFrame(); body.setStyleSheet("background: transparent;")
        bl = QHBoxLayout(body); bl.setContentsMargins(6, 3, 6, 5)
        today = datetime.now().date()
        self.days = [today + timedelta(days=i) for i in range(21)]
        wd = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
        self.day = QComboBox(); self.day.addItems([f"{wd[d.weekday()]} {d:%d.%m}" for d in self.days])
        self.day.setCurrentIndex(1)
        self.tm = QComboBox(); self.tm.addItems([f"{h:02d}:00" for h in range(7, 19)])
        self.tm.setCurrentText(app.db.get_setting("plan_time", "09:00") or "09:00")
        self.n = QLineEdit("2"); self.cure = QLineEdit(app.db.get_setting("plan_cure", "150") or "150")
        self.end = QLabel("")
        for w in (self.day, self.tm, self.n, self.cure):
            w.setStyleSheet("background: white; color: black; border: none;")
        self.n.setAlignment(Qt.AlignCenter); self.cure.setAlignment(Qt.AlignCenter)
        self.end.setAlignment(Qt.AlignCenter)
        for title, w, st in (("День", self.day, 3), ("ТП с", self.tm, 2), ("Шт", self.n, 1),
                             ("Отв., ч", self.cure, 2), ("Снятие", self.end, 3)):
            lb = QLabel(title); lb.setAlignment(Qt.AlignCenter)
            lb.setStyleSheet("font-weight: bold; background: transparent;")
            hl.addWidget(lb, st); bl.addWidget(w, st)
        g.addWidget(head); g.addWidget(body)
        lay.addWidget(holder)
        for w in (self.day, self.tm):
            w.currentIndexChanged.connect(self.preview)
        for w in (self.n, self.cure):
            w.textChanged.connect(self.preview)
        self.preview()

    def start(self):
        d = self.days[self.day.currentIndex()]
        hh, mm = map(int, self.tm.currentText().split(":"))
        return datetime.combine(d, dtime(hh, mm))

    def preview(self):
        t = self.app.current_type
        if not t:
            return
        try:
            cure = float(self.cure.text().replace(",", "."))
        except ValueError:
            return
        p = tp_calc.plan(self.start(), t["tp_hours"], t["cure_min"], t["cure_max"], target=cure)
        self.end.setText(f"{p.cure_end:%d.%m %H:%M}")
        self.warn.setText(f"⚠ снятие в нерабочее время -> {p.cure_hours:g} ч" if p.extended else "")

    def add(self):
        app, db, t = self.app, self.app.db, self.app.current_type
        try:
            n, cure = int(self.n.text()), float(self.cure.text().replace(",", "."))
        except ValueError:
            QMessageBox.warning(self, "План", "Количество и отверждение - числа")
            return
        start = self.start()
        number = f"{t['prefix']}{start:%d%m%Y}"
        values = {"Дата заливки": start.strftime(tp_calc.DATE_FMT)}
        b = db.batch_by_number(number)
        if b:
            ids = [db.add_item(b["id"], values=values, commit=False, status="План") for _ in range(n)]
            db.con.commit()
        else:
            _bid, ids = db.create_batch(t["id"], number, tp_calc.fmt_dt(start), n_items=n,
                                        values=values, cure_hours=cure)
        app.refresh(select=ids[0])


# ================================================================== окно
class Main(QMainWindow):
    def __init__(self, db_path):
        super().__init__()
        self.setWindowTitle("Учёт изделий — превью Qt")
        self.db = Database(db_path)
        self.logic = Logic(self.db)
        self.settings = QSettings(os.path.join(HERE, "preview.ini"), QSettings.IniFormat)
        self.status_colors = {s["name"]: s["color"] for s in self.db.statuses()}
        self.current_type = (self.db.types() or [None])[0]
        self.selected_id, self.multi_sel = None, set()
        self.table_views = {}
        self.order = []

        root = QWidget(); root.setObjectName("root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(8, 6, 8, 8); v.setSpacing(6)
        v.addLayout(self._toolbar())
        v.addLayout(self._projects())

        self.split = QSplitter(Qt.Horizontal)
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0); ll.setSpacing(6)
        self.plan = PlanRow(self)
        ll.addWidget(self.plan)
        tiles_card = card(); tl = QVBoxLayout(tiles_card); tl.setContentsMargins(6, 6, 2, 6)
        cap = QLabel("Изделия"); cap.setAlignment(Qt.AlignCenter)
        cap.setStyleSheet(f"background: {PANEL2}; border-radius: 6px; padding: 4px;")
        tl.addWidget(cap)
        self.tiles = TileFlow(self)
        self.tiles.clicked.connect(self._tile_click)
        self.tiles.context.connect(lambda i, pt: self.item_menu(i).exec(pt))
        self.area = QScrollArea(); self.area.setWidgetResizable(True)
        self.area.setWidget(self.tiles); self.area.setFrameShape(QFrame.NoFrame)
        self.area.setStyleSheet(f"background: {PANEL};")
        tl.addWidget(self.area, 1)
        ll.addWidget(tiles_card, 1)

        self.vsplit = QSplitter(Qt.Vertical)
        self.chart = Chart()
        self.chart.picked.connect(lambda i: self.select(i))
        self.table_card = card()
        tv = QVBoxLayout(self.table_card); tv.setContentsMargins(RADIUS, 8, RADIUS, RADIUS)
        self.table_title = QLabel("Выберите изделие на плитках или на графике")
        self.table_title.setStyleSheet("font-weight: bold;")
        tv.addWidget(self.table_title)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        tv.addWidget(self.tabs, 1)
        self.vsplit.addWidget(self.chart); self.vsplit.addWidget(self.table_card)
        self.split.addWidget(left); self.split.addWidget(self.vsplit)
        self.split.setStretchFactor(1, 1)
        self.vsplit.setStretchFactor(0, 3); self.vsplit.setStretchFactor(1, 2)
        for name, sp in (("split", self.split), ("vsplit", self.vsplit)):
            st = self.settings.value(name)
            if st:
                sp.restoreState(st)
            sp.splitterMoved.connect(lambda *_a, n=name, s=sp: self.settings.setValue(n, s.saveState()))
        if not self.settings.value("split"):
            self.split.setSizes([500, 1300])
        if not self.settings.value("vsplit"):
            self.vsplit.setSizes([560, 400])
        v.addWidget(self.split, 1)
        self.refresh()

    # ------------------------------------------------------------- верх
    def _toolbar(self):
        h = QHBoxLayout()
        for t in ("＋ Партия", "✕ Удалить 🔒", "⑂ Разделить", "⚒ В работе", "▦ Полная таблица 🔒",
                  "Типы 🔒", "Импорт Excel", "Экспорт Excel", "⟳ Синхронизировать", "⚙ Настройки"):
            b = QPushButton(t)
            b.clicked.connect(lambda _c=False, t=t: QMessageBox.information(
                self, "Превью", f"«{t}» - в превью не подключено"))
            h.addWidget(b)
        h.addStretch(1)
        self.filter = QComboBox(); self.filter.addItems(["Все"] + list(self.status_colors))
        self.filter.setMinimumWidth(160)
        self.filter.currentIndexChanged.connect(lambda *_a: self.refresh())
        h.addWidget(self.filter)
        self.search = QLineEdit(); self.search.setPlaceholderText("Поиск по номеру")
        self.search.returnPressed.connect(self._search)
        h.addWidget(self.search)
        return h

    def _projects(self):
        h = QHBoxLayout()
        lb = QLabel("Проект:"); lb.setStyleSheet("font-weight: bold;")
        h.addWidget(lb)
        grp = QButtonGroup(self); grp.setExclusive(True)
        for t in self.db.types():
            b = QPushButton(t["name"]); b.setCheckable(True); b.setProperty("class", "project")
            b.setChecked(self.current_type and t["id"] == self.current_type["id"])
            b.clicked.connect(lambda _c=False, t=t: self._set_type(t))
            grp.addButton(b); h.addWidget(b, 1)
        return h

    def _set_type(self, t):
        self.current_type = t
        self.selected_id, self.multi_sel = None, set()
        self.plan.preview()
        self.refresh()

    def _search(self):
        it = self.db.item_by_number(self.search.text().strip())
        if it:
            if it["type_id"] != self.current_type["id"]:
                self.current_type = self.logic.type_row(it["type_id"])
            self.refresh(select=it["id"])

    # ------------------------------------------------------ данные
    def refresh(self, select=None):
        if select is not None:
            self.selected_id = select
        t = self.current_type
        flt = self.filter.currentText()
        items = [it for it in self.db.items(type_id=t["id"])
                 if flt == "Все" or it["status"] == flt]
        self.rows = [self.logic._enrich(it) for it in items]
        by_batch = defaultdict(list)
        for r in self.rows:
            by_batch[r[0]["batch_id"]].append(r)
        start = {b: tp_calc.parse_dt(self.db.batch(b)["tp_start"]) or datetime.min for b in by_batch}
        blocks, self.order = [], []
        fields = [f["name"] for f in self.db.fields(t["id"]) if f["on_tile"]]
        for b in sorted(by_batch, key=lambda b: (start[b], b), reverse=True):
            batch = self.db.batch(b)
            head = f"Партия {batch['number']}" + (f"   {batch['recipe']}" if batch["recipe"] else "")
            specs = []
            for it, vals, plan in by_batch[b]:
                specs.append(self._spec(it, vals, plan, batch, fields))
                self.order.append(it["id"])
            blocks.append((head, specs))
        self.tiles.set_blocks(blocks)
        self.chart.set_data(self.rows, POINT_COLORS)
        self.chart.highlight(self.selected_id)
        self._build_table()
        if self.selected_id:
            self.tiles.ensure_visible(self.selected_id, self.area)

    def _spec(self, it, vals, plan, batch, fields):
        planned = it["status"] == lc.PLAN
        color = "#EAF1FB" if planned else self.status_colors.get(it["status"], "#FFFFFF")
        bn = batch["number"]
        short = it["number"][len(bn) + 1:] if it["number"].startswith(bn + ".") else it["number"]
        sub = self.logic.substatus(it, plan)
        lines = [(short, "black"), (sub or it["status"], sub_color(sub))]
        for name in fields:
            v = vals.get(name, "")
            if v:
                lines.append((str(v), "black"))
        return {"id": it["id"], "color": color, "lines": lines, "planned": planned}

    # ------------------------------------------------------ выбор
    def _tile_click(self, item_id, mode):
        if mode == "ctrl":
            self.multi_sel ^= {item_id}
            if self.selected_id:
                self.multi_sel.add(self.selected_id)
        elif mode == "shift" and self.selected_id in self.order:
            a, b = self.order.index(self.selected_id), self.order.index(item_id)
            self.multi_sel = set(self.order[min(a, b):max(a, b) + 1])
        else:
            self.multi_sel = set()
        self.select(item_id if mode != "shift" else self.selected_id)

    def select(self, item_id, from_table=False):
        old = self.db.item(self.selected_id) if self.selected_id else None
        self.selected_id = item_id
        self.tiles.update()
        self.tiles.ensure_visible(item_id, self.area)
        self.chart.highlight(item_id)
        it = self.db.item(item_id)
        if from_table:
            return
        if old is None or old["batch_id"] != it["batch_id"] or not self.table_views:
            self._build_table()
        else:
            self._select_rows()

    def _select_rows(self):
        want = self.multi_sel | {self.selected_id}
        for view in self.table_views.values():
            m = view.model()
            sm = view.selectionModel()
            sm.blockSignals(True)
            sm.clearSelection()
            for r, (it, _v) in enumerate(m.rows):
                if it["id"] in want:
                    sm.select(m.index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
            sm.blockSignals(False)
            view.viewport().update()

    def _build_table(self):
        cur = self.tabs.currentIndex()
        self.tabs.clear()
        self.table_views = {}
        if not self.selected_id:
            self.table_title.setText("Выберите изделие на плитках или на графике")
            return
        it = self.db.item(self.selected_id)
        batch = self.db.batch(it["batch_id"])
        self.table_title.setText(f"Партия {batch['number']} - ввод данных")
        items = self.db.items(batch_id=batch["id"])
        fields = self.db.fields(it["type_id"])
        for grp in GROUPS[:-1]:
            fs = [f for f in fields if (f["grp"] or "сборка") == grp]
            if not fs:
                continue
            model = ItemModel(self, items, fs, grp)
            view = ItemTable(self, model, f"cols_{it['type_id']}_{grp}")
            self.table_views[grp] = view
            self.tabs.addTab(view, GROUP_TITLES[grp])
        self.tabs.setCurrentIndex(max(0, cur))
        self._select_rows()

    # ------------------------------------------------------ правка
    def apply_value(self, ids, col, value, fields):
        asked = {}

        def pw(reason):
            if "ok" not in asked:
                asked["ok"] = ask_password(self, (f"{len(ids)} шт.: " if len(ids) > 1 else "") + reason,
                                           self.db)
            return asked["ok"]
        if col == 1:
            for i in ids:
                lc.change_status(self.db, i, value, ask_password=pw)
        else:
            f = fields[col - 2]
            for i in ids:
                if f["name"] in ("Начало отверждения", "Конец отверждения") and value:
                    when = tp_calc.parse_dt(value)
                    (lc.set_cure_start if f["name"].startswith("Начало") else lc.set_cure_end)(
                        self.db, i, when, ask_password=pw)
                else:
                    self.db.set_value(i, f["name"], value)
        for view in self.table_views.values():
            view.model().reload()
        keep = self.selected_id
        self.refresh_light(keep)

    def refresh_light(self, keep):
        """После правки: плитки и график, таблицу не пересоздаём."""
        t = self.current_type
        flt = self.filter.currentText()
        items = [it for it in self.db.items(type_id=t["id"]) if flt == "Все" or it["status"] == flt]
        self.rows = [self.logic._enrich(it) for it in items]
        by_batch = defaultdict(list)
        for r in self.rows:
            by_batch[r[0]["batch_id"]].append(r)
        start = {b: tp_calc.parse_dt(self.db.batch(b)["tp_start"]) or datetime.min for b in by_batch}
        fields = [f["name"] for f in self.db.fields(t["id"]) if f["on_tile"]]
        blocks = []
        for b in sorted(by_batch, key=lambda b: (start[b], b), reverse=True):
            batch = self.db.batch(b)
            head = f"Партия {batch['number']}" + (f"   {batch['recipe']}" if batch["recipe"] else "")
            blocks.append((head, [self._spec(it, v, p, batch, fields) for it, v, p in by_batch[b]]))
        self.tiles.set_blocks(blocks)
        self.chart.set_data(self.rows, POINT_COLORS)
        self.chart.highlight(keep)

    def item_menu(self, item_id):
        it = self.db.item(item_id)
        m = QMenu(self)
        for nxt in lc.forward(it["status"])[:3]:
            m.addAction(f"→ {nxt}", lambda n=nxt: self.apply_value([item_id], 1, n, []))
        sub = m.addMenu("Статус")
        for name in lc.choices(self.db, it["status"])[1:]:
            sub.addAction(name, lambda n=name: self.apply_value([item_id], 1, n, []))
        m.addSeparator()
        batch = self.db.batch(it["batch_id"])
        m.addAction(f"Переименовать изделие {it['number']}… 🔒",
                    lambda: self._rename("item", item_id, it["number"]))
        m.addAction(f"Переименовать партию {batch['number']}… 🔒",
                    lambda: self._rename("batch", batch["id"], batch["number"]))
        return m

    def _rename(self, kind, obj_id, current):
        what = "изделия" if kind == "item" else "партии"
        if not ask_password(self, f"переименование {what} {current}", self.db):
            return
        new, ok = QInputDialog.getText(self, "Переименование", f"Новый номер {what}:", text=current)
        if not ok or not new:
            return
        try:
            (self.db.rename_item if kind == "item" else self.db.rename_batch)(obj_id, new)
        except ValueError as err:
            QMessageBox.warning(self, "Переименование", str(err))
            return
        self.refresh(select=self.selected_id)


def main():
    src = DB_PATH
    copy = os.path.join(HERE, "preview.sqlite")
    if not os.path.exists(copy):
        if not os.path.exists(src):
            print("Нет базы", src, "- запустите сначала основную программу")
            return
        shutil.copy2(src, copy)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    w = Main(copy)
    w.resize(1700, 1000)
    w.showMaximized() if "--test" not in sys.argv else w.show()
    if "--test" in sys.argv:
        from PySide6.QtCore import QTimer
        def shot():
            ids = list(w.chart.pts)
            if ids:
                w.select(ids[3])
            QTimer.singleShot(600, lambda: (w.grab().save(sys.argv[-1]), app.quit()))
        QTimer.singleShot(800, shot)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
