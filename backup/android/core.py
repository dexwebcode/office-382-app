# =====================================================================
#  core.py — мост между мобильным интерфейсом и логикой основного
#  приложения. Сам ничего не «знает» о базе: берёт готовые модули
#  db.py, lifecycle.py, tp_calc.py из папки Item_reg (на уровень выше).
#
#  Здесь только то, что в настольной версии жило внутри окна main.py
#  (расчётные значения, подпись этапа) — без tkinter.
# =====================================================================

import functools
import shutil
import sys
import threading
from datetime import datetime
from pathlib import Path

# --- подключаем модули настольного приложения -------------------------
ROOT = Path(__file__).resolve().parent.parent          # ...\Item_reg
if str(ROOT) not in sys.path:
    sys.path.insert(1, str(ROOT))

import db as dbmod                 # noqa: E402  (база: партии, изделия, деление)
import lifecycle as lc             # noqa: E402  (этапы и переходы статусов)
import tp_calc                     # noqa: E402  (план ТП, календарь, даты)
from db import GROUPS, GROUP_TITLES  # noqa: E402

DB_FILE = ROOT / "app_data" / "registry.sqlite"   # та же база, что у настольной версии
CALC_LOCKED = ("pct_nominal", "pct_short", "cure_hours")  # считает программа, руками не правят

# Flet вызывает обработчики нажатий в разных потоках, а одно соединение
# SQLite нельзя дёргать из двух потоков сразу. Все обращения к базе
# в интерфейсе идут под этой блокировкой.
LOCK = threading.RLock()


def open_db(path=None):
    """Открыть базу. Перед этим — своя резервная копия *.mobile.bak
    (настольную *.bak не трогаем). check_same_thread=False разрешает
    работу с соединением из потоков Flet (порядок обеспечивает LOCK)."""
    path = Path(path or DB_FILE)        # путь берётся при вызове, а не при загрузке модуля
    if path.exists():
        shutil.copy2(path, str(path) + ".mobile.bak")
    original = dbmod.sqlite3.connect
    dbmod.sqlite3.connect = functools.partial(original, check_same_thread=False)
    try:
        return dbmod.Database(str(path), backup=False)
    finally:
        dbmod.sqlite3.connect = original


# --------------------------------------------------- расчётные значения
# (перенесено из main.py настольной версии: item_plan / calc_values / display_values)
def item_plan(db, it, vals=None):
    """План ТП партии; факт из граф отверждения перекрывает расчёт."""
    batch = db.batch(it["batch_id"])
    t = db.type_row(it["type_id"])
    vals = vals if vals is not None else db.values(it["id"])
    start = tp_calc.parse_dt(batch["tp_start"])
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


def calc_values(db, it, vals):
    out = {}
    p = item_plan(db, it, vals={})
    if p is not None:
        out.update(cure_start=tp_calc.fmt_dt(p.cure_start), cure_end=tp_calc.fmt_dt(p.cure_end))
    fact = item_plan(db, it, vals)
    if fact is not None:
        out["cure_hours"] = f"{fact.cure_hours:g}"
    nominal = db.type_row(it["type_id"])["nominal_mass"]
    mass = to_float(vals.get("Масса топлива"))
    if nominal and mass and mass > 0:
        pct = mass / nominal * 100
        out.update(pct_nominal=f"{pct:.2f}", pct_short=f"{100 - pct:.2f}")
    return out


def display_values(db, it, fields):
    """{графа: значение} для показа: факт, а если его нет — расчёт."""
    vals = db.values(it["id"])
    calc = calc_values(db, it, vals)
    if it["status"] in (lc.PLAN, lc.WORK):        # отверждение не начато — расчёт не подставляем
        for key in ("cure_start", "cure_end", "cure_hours"):
            calc.pop(key, None)
    out = {}
    for f in fields:
        v = vals.get(f["name"], "") or ""
        if f["calc"] in CALC_LOCKED and calc.get(f["calc"]):
            v = calc[f["calc"]]
        elif not v and f["calc"] in calc:
            v = calc[f["calc"]]
        out[f["name"]] = v
    return out


def substatus(db, it):
    """Короткая подпись этапа для плитки."""
    st = it["status"]
    if st == lc.PLAN:
        p = item_plan(db, it, vals={})
        return f"План · {p.tp_start:%d.%m %H:%M}" if p else "План"
    if st == lc.WORK:
        t0 = tp_calc.parse_dt(it["tp_start"])
        return f"ТП с {t0:%d.%m %H:%M}" if t0 else "В работе"
    if st == lc.CURE:
        end = tp_calc.parse_dt(it["cure_end"])
        if end and datetime.now() >= end:
            return "Готово к снятию"
        return f"Отв. до {end:%d.%m %H:%M}" if end else "Отверждение"
    return st


# ------------------------------------------------------------ мелочи
def to_float(text):
    try:
        return float(str(text).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def item_date(db, it, vals=None):
    """Дата изделия для графиков: дата заливки, иначе начало ТП партии."""
    vals = vals if vals is not None else db.values(it["id"])
    return (tp_calc.parse_dt(vals.get("Дата заливки"))
            or tp_calc.parse_dt(it["tp_start"])
            or tp_calc.parse_dt(db.batch(it["batch_id"])["tp_start"]))
