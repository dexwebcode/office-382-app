# -*- coding: utf-8 -*-
"""Общее для Qt-версии: пути, палитра и стиль, пароль, расчёты (как в main.App)."""

import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)                 # db, lifecycle, tp_calc, sync, excel_io - общие

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox, QFrame

import tp_calc
import lifecycle as lc

# ------------------------------------------------------------------ палитра
# как в Tk-версии (theme.json, тёмная тема): окно gray14, панели gray17,
# кнопки #333333, выбор и наведение - lightsteelblue
BG = "#242424"
PANEL = "#2B2B2B"
PANEL2 = "#333333"
BTN = "#333333"
BTN_HOVER = "#B0C4DE"
TEXT = "#DCE4EE"
MUTED = "#9A9A9A"
ACCENT = "#B0C4DE"
RADIUS = 12

ALL = "Все"
SUB_COLORS = {"План": "#2F5597", "ТП": "#C55A11", "В работе": "#C55A11",
              "Отв.": "#2F5597", "Отверждение": "#2F5597", "Готово": "#548235"}

# точки на графике - насыщенные различимые цвета (как stats_panel.POINT_COLORS)
POINT_COLORS = {"План": "#A6A6A6", "В работе": "#BF9000", "Отверждение": "#5BC0BE",
                "В наличии": "#F2C14E", "Идёт на Лунь": "#2F75D0",
                "Успешно отработал": "#2E9E44", "Тест": "#E8743B", "Брак": "#8C8C8C",
                "Разделено": "#8E5CC6", "Авария": "#D62728", "Утилизирован": "#8C5A2B",
                "Использован": "#17BECF", "Отгружено": "#2CA7A0",
                "Стенд — успешно": "#2E9E44", "ЛИ — успешно": "#9ACD32",
                "Стенд — нештатно": "#FF6F91", "ЛИ — детонация": "#B2182B"}

# значки-стрелки для списков и календаря (svg рядом с программой)
ICONS = os.path.join(HERE, "icons")
_SVG = {
    "down": '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            '<path d="M2.5 4.5 L6 8 L9.5 4.5" fill="none" stroke="{c}" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "left": '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">'
            '<path d="M8.5 3 L4.5 7 L8.5 11" fill="none" stroke="{c}" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "right": '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">'
             '<path d="M5.5 3 L9.5 7 L5.5 11" fill="none" stroke="{c}" stroke-width="2" '
             'stroke-linecap="round" stroke-linejoin="round"/></svg>',
}


def _icons():
    os.makedirs(ICONS, exist_ok=True)
    out = {}
    for name, svg in _SVG.items():
        for tag, color in (("", "#DCE4EE"), ("_dark", "#202020")):
            path = os.path.join(ICONS, f"{name}{tag}.svg")
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(svg.replace("{c}", color))
            except OSError:
                pass
            out[name + tag] = path.replace("\\", "/")
    return out


ICON = _icons()

STYLE = f"""
QMainWindow, QDialog, QWidget#root {{ background: {BG}; }}
QWidget {{ color: {TEXT}; font-size: 10pt; }}
QFrame[card="true"] {{ background: {PANEL}; border-radius: {RADIUS}px; }}
QLabel {{ background: transparent; }}
QPushButton {{ background: {BTN}; color: {TEXT}; border: none; border-radius: 8px;
               padding: 5px 10px; }}
QPushButton:hover {{ background: {BTN_HOVER}; color: black; }}
QPushButton:checked {{ background: {ACCENT}; color: black; font-weight: bold; }}
QPushButton:disabled {{ color: #777; }}
QPushButton[seg="true"] {{ background: #D9D9D9; color: black; border-radius: 6px; padding: 4px 10px; }}
QPushButton[seg="true"]:checked {{ background: {ACCENT}; font-weight: bold; }}
QPushButton[seg="true"]:hover {{ background: #BFBFBF; }}
QPushButton[project="true"] {{ background: white; color: black; font-weight: bold;
                               font-size: 11pt; padding: 6px; border-radius: 6px; }}
QPushButton[project="true"]:checked {{ background: {ACCENT}; }}
QPushButton[project="true"]:hover {{ background: #E6ECF4; }}
QComboBox, QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QTimeEdit {{
    background: {PANEL2}; color: {TEXT}; border: 1px solid #484848; border-radius: 8px;
    padding: 4px 9px; selection-background-color: {ACCENT}; selection-color: black; }}
QComboBox:hover, QLineEdit:hover, QTimeEdit:hover {{ border-color: {ACCENT}; }}
QComboBox:on {{ border-color: {ACCENT}; }}
QComboBox {{ padding-right: 26px; combobox-popup: 0; }}   /* список - под полем, без стрелок-прокрутки */
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 24px; border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url({ICON["down"]}); width: 12px; height: 12px; }}
QComboBox::down-arrow:on {{ top: 1px; }}
/* выпадающий список: скруглённая тёмная панель, пункты - скруглённые «таблетки» */
QComboBox QAbstractItemView {{ background: {PANEL2}; color: {TEXT}; border: 1px solid #555;
    border-radius: 10px; padding: 4px; outline: 0;
    selection-background-color: {ACCENT}; selection-color: black; }}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 2px 10px; border-radius: 6px; }}
QComboBox QAbstractItemView::item:hover {{ background: #46505E; color: {TEXT}; }}
QComboBox QAbstractItemView::item:selected {{ background: {ACCENT}; color: black; }}
QTimeEdit::up-button, QTimeEdit::down-button {{ width: 0; border: none; }}
QCheckBox {{ spacing: 6px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid #777;
                        background: {PANEL2}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QSplitter::handle {{ background: {BG}; }}
QSplitter::handle:hover {{ background: #3A4656; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #5A5A5A; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #5A5A5A; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {ACCENT}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    width: 0; height: 0; background: none; }}
QTabWidget::pane {{ border: none; }}
QTabWidget::tab-bar {{ alignment: center; }}
QTabBar {{ qproperty-drawBase: 0; background: transparent; }}
QTabBar::tab {{ background: #F2F2F2; color: black; border-radius: 6px; padding: 4px 12px;
               font-weight: bold;  /* у всех вкладок один шрифт - ширина не скачет */
               margin: 3px 2px; }}
QTabBar::tab:selected {{ background: {ACCENT}; }}
QTabBar::tab:hover {{ background: #D9D9D9; }}
QTableView {{ background: {PANEL}; border: none; gridline-color: #9A9A9A; color: black;
              outline: 0; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: {ACCENT}; color: black; font-weight: bold; border: none;
                        border-right: 1px solid #7F95B3; padding: 5px 4px; }}
QHeaderView::section:last {{ border-right: none; }}
QTableCornerButton::section {{ background: {ACCENT}; border: none; }}
QMenu {{ background: #F0F0F0; color: black; border: 1px solid #999; padding: 3px; }}
QMenu::item {{ padding: 5px 22px 5px 18px; }}
QMenu::item:selected {{ background: {ACCENT}; }}
QMenu::item:disabled {{ color: #888; }}
QMenu::separator {{ height: 1px; background: #C8C8C8; margin: 3px 6px; }}
QToolTip {{ background: #FFFFE0; color: black; border: 1px solid black; }}
/* календарь - тёмный, как панели */
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: #333333; border-radius: 8px; }}
QCalendarWidget QToolButton {{ color: {TEXT}; background: transparent; border: none;
    border-radius: 6px; padding: 4px 8px; font-weight: bold; font-size: 10.5pt; }}
QCalendarWidget QToolButton:hover {{ background: {ACCENT}; color: black; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
QCalendarWidget QToolButton#qt_calendar_prevmonth {{ qproperty-icon: url({ICON["left"]}); }}
QCalendarWidget QToolButton#qt_calendar_nextmonth {{ qproperty-icon: url({ICON["right"]}); }}
QCalendarWidget QSpinBox {{ background: {PANEL2}; color: {TEXT}; border-radius: 6px; }}
QCalendarWidget QAbstractItemView {{ background: {PANEL}; color: {TEXT}; outline: 0;
    selection-background-color: {ACCENT}; selection-color: black; border: none; }}
QCalendarWidget QAbstractItemView:disabled {{ color: #666; }}
QMessageBox QLabel {{ color: {TEXT}; }}
"""


def card(cls=QFrame):
    """Скруглённая панель (как CTkFrame)."""
    w = cls()
    w.setProperty("card", True)
    w.setAttribute(Qt.WA_StyledBackground, True)
    return w


def sub_color(text):
    """Цвет подписи этапа на плитке - по первому слову."""
    for key, color in SUB_COLORS.items():
        if text.startswith(key):
            return color
    return "#404040"


def ask_password(parent, db, reason=""):
    """True, если введён верный пароль. Неверный - сообщение и False."""
    text, ok = QInputDialog.getText(parent, "Пароль", f"{reason}\nВведите пароль:".strip(),
                                    QLineEdit.Password)
    if not ok:
        return False
    if db.check_password(text):
        return True
    QMessageBox.critical(parent, "Пароль", "Неверный пароль")
    return False


def apply_holidays(db):
    """Праздники из настроек -> календарь расчёта ТП."""
    tp_calc.HOLIDAYS.clear()
    for part in (db.get_setting("holidays", "") or "").replace(";", ",").split(","):
        d = tp_calc.parse_dt(part.strip())
        if d:
            tp_calc.HOLIDAYS.add(d.date())


# ---------------------------------------------------------------- расчёты
class Logic:
    """Те же расчёты, что в main.App (Tk-версия), без окна."""
    F_TP, F_CURE = "ТП, ч (факт)", "Отверждение, ч (факт)"

    def __init__(self, db):
        self.db = db
        self._calc_fields = []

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
        vals = self.db.values(it["id"]) if vals is None else vals
        out = {}
        p = self.item_plan(it, vals={})
        if p is not None:
            out.update(cure_start=tp_calc.fmt_dt(p.cure_start), cure_end=tp_calc.fmt_dt(p.cure_end))
        fact = self.item_plan(it, vals)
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
        """Значения граф для таблицы: факт, а если его нет - расчёт."""
        vals = self.db.values(it["id"])
        calc = self.calc_values(it, vals)
        if it["status"] in (lc.PLAN, lc.WORK):
            for key in ("cure_start", "cure_end", "cure_hours"):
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

    def enrich(self, it):
        vals = self.db.values(it["id"])
        plan = self.item_plan(it, vals)
        calc = self.calc_values(it, vals)
        for f in self._calc_fields:
            if f["calc"] in ("pct_nominal", "pct_short", "cure_hours") and calc.get(f["calc"]):
                vals[f["name"]] = calc[f["calc"]]
        tp_h, cure_h = lc.durations(self.db, it["id"], vals)
        vals[self.F_TP] = f"{tp_h:g}" if tp_h is not None else ""
        vals[self.F_CURE] = f"{cure_h:g}" if cure_h is not None else ""
        return (it, vals, plan)


WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def day_label(d) -> str:
    from datetime import timedelta
    today = datetime.now().date()
    tail = " (сегодня)" if d == today else " (завтра)" if d == today + timedelta(days=1) else ""
    return f"{WEEKDAYS[d.weekday()]} {d:%d.%m}{tail}"
