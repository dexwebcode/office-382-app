# -*- coding: utf-8 -*-
"""
Импорт книги «Лаборатория учет» в БД и экспорт обратно в Excel.

Импорт:
  * лист = тип изделия, префикс берётся из скобок в названии листа: «Подельник (ПДЛНК)»;
  * строка заголовков = колонки типа, тип данных определяется по содержимому;
  * номер «ПДЛНК19082026.02» -> партия «ПДЛНК19082026», изделие .02;
  * цвет заливки строки -> статус (зелёный, голубой, персиковый, серый);
  * «Разделена на 2 луня ЛН131026.04» в примечании -> связь родитель-потомок.
"""

import re
from datetime import datetime, timedelta

import openpyxl
from openpyxl.styles import PatternFill

import tp_calc
from db import Database, CALC_FIELDS

SKIP_HEADERS = {"Дата последнего изменения"}
RENAME = {"Отвественный": "Ответственный", "№": "№"}

# тема Office: 9 - зелёный (accent6), 4 - синий (accent1), 5 - оранжевый (accent2),
# 2 - светло-серый (lt2), 0 - белый (lt1, с затемнением - серый)
THEME_STATUS = {9: "Успешно отработал", 4: "Идёт на Лунь", 8: "Идёт на Лунь",
                5: "Тест", 2: "Брак", 6: "Брак"}

ITEM_RE = re.compile(r"^(.*?)(?:\.(\d+))?$")
CHILD_RE = re.compile(r"(ЛН)(\d{6,8})\.(\d{2})")


def _status_from_fill(cell) -> str:
    fill = cell.fill
    if not fill or fill.fill_type != "solid":
        return "В наличии"
    color = fill.fgColor
    if color.type == "theme":
        if color.theme == 0:
            return "Брак" if (color.tint or 0) < -0.05 else "В наличии"
        return THEME_STATUS.get(color.theme, "В наличии")
    rgb = (color.rgb or "").upper()[-6:]
    if not rgb or rgb == "FFFFFF":
        return "В наличии"
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    if abs(r - g) < 12 and abs(g - b) < 12:
        return "Брак"
    if g > r and g > b:
        return "Успешно отработал"
    if b > r:
        return "Идёт на Лунь"
    return "Тест"


def _guess_type(name, column_values):
    vals = [v for v in column_values if v not in (None, "", "НД")]
    if not vals:                              # пустая колонка - по названию
        low = name.lower()
        if low.startswith(("начало", "конец")):
            return "дата-время"
        if low.startswith("дата"):
            return "дата"
        if any(k in low for k in ("масса", "%", "час", "температур")):
            return "число"
        return "текст"
    n_dt = sum(isinstance(v, datetime) for v in vals)
    n_num = sum(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals)
    if n_dt >= 0.6 * len(vals):
        with_time = any(v.hour or v.minute for v in vals if isinstance(v, datetime))
        return "дата-время" if with_time else "дата"
    if n_num >= 0.6 * len(vals):
        return "число"
    return "текст"


def _cell_text(value, data_type, mass=False):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return tp_calc.fmt_dt(value, with_time=(data_type == "дата-время"))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < 0 and mass:                  # «нет данных» в книге -> 0
            return "0"
        return f"{value:.6g}" if isinstance(value, float) else str(value)
    return str(value).strip()


def import_workbook(db: Database, path: str, log=print) -> dict:
    wb = openpyxl.load_workbook(path, data_only=True)
    report = {}
    notes_for_split = []
    for ws in wb.worksheets:
        m = re.match(r"\s*(.*?)\s*\((.+)\)", ws.title)
        type_name, prefix = (m.group(1), m.group(2)) if m else (ws.title, ws.title[:3])
        header = []
        for cell in ws[1]:
            name = str(cell.value).strip() if cell.value is not None else ""
            if not name or name in SKIP_HEADERS:
                break
            header.append((cell.column - 1, RENAME.get(name, name)))
        if not header:
            continue
        rows = [r for r in ws.iter_rows(min_row=2)
                if r[0].value not in (None, "") and str(r[0].value).strip()]
        fields = []
        for col, name in header[1:]:
            dtype = _guess_type(name, [r[col].value for r in rows if col < len(r)])
            calc = next((k for k, v in CALC_FIELDS.items() if v == name), "")
            on_tile = int(name in ("Масса топлива", "Конец отверждения"))
            fields.append({"name": name, "data_type": dtype, "calc": calc,
                           "on_tile": on_tile})
        existing = db.type_by_name(type_name)
        type_id = db.save_type(type_name, prefix, 8, 140, 150, fields,
                               type_id=existing["id"] if existing else None)
        tdef = db.one("SELECT * FROM item_type WHERE id=?", type_id)
        dtypes = {f["name"]: f["data_type"] for f in fields}
        n_new = 0
        for r in rows:
            number = str(r[0].value).strip()
            if db.item_by_number(number):
                continue
            batch_no = ITEM_RE.match(number).group(1)
            values = {name: _cell_text(r[col].value if col < len(r) else None,
                                       dtypes[name], "масс" in name.lower())
                      for col, name in header[1:]}
            batch = db.batch_by_number(batch_no)
            if batch is None:
                cure = tp_calc.parse_dt(values.get("Начало отверждения"))
                pour = tp_calc.parse_dt(values.get("Дата заливки"))
                tp_start = (cure - timedelta(hours=tdef["tp_hours"])) if cure else pour
                recipe = ""
                note = values.get("Примечание", "")
                mr = re.search(r"НЕВА-[\d.]+\d", note)
                if mr:
                    recipe = mr.group(0)
                batch = db.batch(db.insert_batch(type_id, batch_no,
                                                 tp_calc.fmt_dt(tp_start), recipe))
            item_id = db.add_item(batch["id"], number=number,
                                  status=_status_from_fill(r[0]),
                                  values=values, commit=False)
            n_new += 1
            if "ЛН" in values.get("Примечание", ""):
                notes_for_split.append((item_id, values["Примечание"]))
        db.con.commit()
        report[type_name] = n_new
        log(f"{ws.title}: {len(fields)} колонок, новых изделий {n_new}")

    # связи деления из примечаний
    linked = 0
    for parent_id, note in notes_for_split:
        for prefix, digits, idx in CHILD_RE.findall(note):
            if len(digits) == 6:                      # ддммгг -> ддммгггг
                digits = digits[:4] + "20" + digits[4:]
            child = db.item_by_number(f"{prefix}{digits}.{idx}")
            if child:
                db.set_parent(child["id"], parent_id)
                linked += 1
    db.con.commit()
    db.upgrade_v2()                 # марка, позиция, вкладки, проценты - как в v2
    db.set_setting("review_2025", "")
    db.set_setting("review_outcomes", "")
    db.set_setting("review_parker_li", "")
    db.set_setting("review_v3", "")
    db.review_statuses()            # авария / утилизирован / использован по записям книги
    db.review_v3()                  # этапы: план / в работе / отверждение
    db.set_setting("review_v3b", "")
    db.review_v3b()                 # общий набор исходов
    db.set_setting("review_v4", "")
    db.review_v4()                  # «Руководитель смены» у новых типов
    db.set_setting("review_v4b", "")
    db.review_v4b()
    report["связей деления"] = linked
    log(f"Связей деления найдено: {linked}")
    return report


def export_workbook(db: Database, path: str):
    """Каждый тип - свой лист, строки окрашены по статусу, как в исходной книге."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for t in db.types():
        ws = wb.create_sheet(f"{t['name']} ({t['prefix']})"[:31])
        fields = [f["name"] for f in db.fields(t["id"])]
        ws.append(["№", "Партия", "Статус", *fields, "Родитель"])
        for it in db.items(type_id=t["id"]):
            vals = db.values(it["id"])
            parent = db.item(it["parent_id"]) if it["parent_id"] else None
            batch = db.batch(it["batch_id"])
            ws.append([it["number"], batch["number"], it["status"],
                       *[vals.get(f, "") for f in fields],
                       parent["number"] if parent else ""])
            color = db.status_color(it["status"]).lstrip("#")
            if color.upper() != "FFFFFF":
                for cell in ws[ws.max_row]:
                    cell.fill = PatternFill("solid", fgColor=color)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 16
    wb.save(path)
