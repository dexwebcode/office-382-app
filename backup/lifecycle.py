# -*- coding: utf-8 -*-
"""
Жизненный цикл изделия (см. ПРАВКИ_v3.md).

    План ──▶ В работе ──▶ Отверждение ──▶ В наличии ──▶ исход
      │                                └──▶ Брак
      └──▶ удалить (без пароля)

* «В работе»   - программа фиксирует начало ТП (item.tp_start, в таблице не показывается).
* «Отверждение» - конец ТП = начало отверждения (item.cure_start); конец отверждения
                  считается сам: начало + норма партии (по умолчанию 150 ч), но не меньше
                  минимума марки, затем перенос на рабочее время.
* Конец отверждения можно поставить вручную; меньше минимума марки - только с паролем.
* Переход назад по цепочке и правка зафиксированных моментов - только с паролем.

Функции принимают ask_password(reason) -> bool; без него действия «под паролем» запрещены.
"""

from datetime import datetime

import tp_calc

PLAN, WORK, CURE, STOCK, DEFECT = "План", "В работе", "Отверждение", "В наличии", "Брак"
STAGES = [PLAN, WORK, CURE, STOCK]
# исходы - одни для всех изделий; «Отгружено» - для серии (итог ещё неизвестен)
SHIPPED, CRASH, SCRAP = "Отгружено", "Авария", "Утилизирован"
STAND_OK, FLIGHT_OK = "Стенд — успешно", "ЛИ — успешно"
OUTCOMES = [SHIPPED, FLIGHT_OK, STAND_OK, CRASH, SCRAP]
SERVICE = ["Идёт на Лунь", "Разделено", "Тест"]
LOCK_MARK = " 🔒"

DEFAULT_MIN_CURE = 140.0        # ч, если у марки минимум не задан
DEFAULT_TARGET_CURE = 150.0     # ч, норма партии по умолчанию

# допустимые переходы вперёд (без пароля)
NEXT = {
    PLAN: [WORK],
    WORK: [CURE, DEFECT],
    CURE: [STOCK, DEFECT],
    STOCK: [SHIPPED, FLIGHT_OK, STAND_OK, CRASH, DEFECT, SCRAP, "Идёт на Лунь"],
    SHIPPED: [FLIGHT_OK, STAND_OK, CRASH, SCRAP],     # пришла информация об аварии -> авария
    FLIGHT_OK: [CRASH, SCRAP],
    STAND_OK: [CRASH, SCRAP],
    CRASH: [SCRAP],
    DEFECT: [SCRAP, "Тест"],
    "Тест": [SCRAP, DEFECT],
    "Идёт на Лунь": ["Разделено", STOCK],
}


def now():
    return datetime.now().replace(second=0, microsecond=0)


# ------------------------------------------------------------------ переходы
def forward(current):
    return NEXT.get(current, [])


def choices(db, current):
    """Варианты для списка «Статус»: текущий, затем допустимые вперёд, затем
    остальные с замком (переход назад/в сторону - по паролю)."""
    names = [s["name"] for s in db.statuses()]
    fwd = [s for s in forward(current) if s in names]
    rest = [s for s in names if s != current and s not in fwd]
    return [current] + fwd + [s + LOCK_MARK for s in rest]


def clean(name):
    return name.replace(LOCK_MARK, "").strip()


def needs_password(current, new):
    return new != current and new not in forward(current)


def change_status(db, item_id, new, ask_password=None, when=None):
    """Смена статуса с побочными действиями этапа. Возвращает True, если сменили."""
    new = clean(new)
    it = db.item(item_id)
    cur = it["status"]
    if new == cur:
        return False
    if needs_password(cur, new):
        if not (ask_password and ask_password(f"{it['number']}: «{cur}» → «{new}»")):
            return False
    moment = when or now()
    if new == WORK:
        if cur == PLAN or not it["tp_start"]:
            db.set_stage_times(item_id, tp_start=tp_calc.fmt_dt(moment))
            db.set_value(item_id, "Дата заливки", moment.strftime(tp_calc.DATE_FMT),
                         commit=False, log=False)
            # начало отверждения - сразу по норме ТП типа (конец ТП), сохраняется в БД;
            # при переводе в «Отверждение» заменится фактическим моментом
            t = db.one("SELECT tp_hours FROM item_type WHERE id=?", it["type_id"])
            cure0 = moment + tp_calc.timedelta(hours=float(t["tp_hours"] or 8))
            db.set_value(item_id, "Начало отверждения", tp_calc.fmt_dt(cure0),
                         commit=False, log=False)
        if cur in (CURE,):                         # назад из отверждения
            clear_cure(db, item_id)
    elif new == CURE:
        if not it["tp_start"]:                     # начало ТП не зафиксировано
            db.set_stage_times(item_id, tp_start="")
        start_cure(db, item_id, moment)
    elif new == PLAN:                              # назад в план
        db.set_stage_times(item_id, tp_start="", cure_start="", cure_end="")
        clear_cure(db, item_id)
    db.set_status(item_id, new)
    return True


def start_cure(db, item_id, moment):
    end = auto_cure_end(db, item_id, moment)
    db.set_stage_times(item_id, cure_start=tp_calc.fmt_dt(moment), cure_end=tp_calc.fmt_dt(end))
    _write_cure_fields(db, item_id, moment, end)


def clear_cure(db, item_id):
    db.set_stage_times(item_id, cure_start="", cure_end="")
    for name in ("Начало отверждения", "Конец отверждения", "Отверждение, часов"):
        db.set_value(item_id, name, "", commit=False, log=False)
    db.con.commit()


def _write_cure_fields(db, item_id, start, end):
    db.set_value(item_id, "Начало отверждения", tp_calc.fmt_dt(start), commit=False, log=False)
    db.set_value(item_id, "Конец отверждения", tp_calc.fmt_dt(end), commit=False, log=False)
    db.set_value(item_id, "Отверждение, часов", f"{hours(start, end):g}", commit=False, log=False)
    db.con.commit()


# ---------------------------------------------------------------- отверждение
def hours(a, b):
    return round((b - a).total_seconds() / 3600, 1)


def recipe_of(db, item_id):
    it = db.item(item_id)
    return (db.values(item_id).get("Марка") or db.batch(it["batch_id"])["recipe"] or "").strip()


def min_cure(db, item_id):
    """Минимум отверждения по марке (справочник 🔒), иначе 140 ч."""
    row = db.one("SELECT num FROM ref WHERE kind='марка' AND name=? AND deleted=0",
                 recipe_of(db, item_id))
    return float(row["num"]) if row and row["num"] else DEFAULT_MIN_CURE


def target_cure(db, item_id):
    batch = db.batch(db.item(item_id)["batch_id"])
    return float(batch["cure_hours"] or DEFAULT_TARGET_CURE)


def auto_cure_end(db, item_id, start):
    need = max(target_cure(db, item_id), min_cure(db, item_id))
    return tp_calc.next_work_moment(start + tp_calc.timedelta(hours=need))


def set_cure_end(db, item_id, end, ask_password=None):
    """Ручной конец отверждения: не меньше минимума марки, иначе - пароль."""
    it = db.item(item_id)
    start = tp_calc.parse_dt(it["cure_start"]) or \
        tp_calc.parse_dt(db.values(item_id).get("Начало отверждения"))
    if start is None:
        return False
    h, mn = hours(start, end), min_cure(db, item_id)
    if h < mn and not (ask_password and ask_password(
            f"{it['number']}: отверждение {h:g} ч меньше минимума марки {mn:g} ч")):
        return False
    db.set_stage_times(item_id, cure_start=tp_calc.fmt_dt(start), cure_end=tp_calc.fmt_dt(end))
    _write_cure_fields(db, item_id, start, end)
    db.log("конец отверждения", it["number"], "cure_end", it["cure_end"], tp_calc.fmt_dt(end))
    db.con.commit()
    return True


def set_cure_start(db, item_id, start, ask_password=None):
    """Начало отверждения фиксирует программа; ручная правка - только с паролем."""
    it = db.item(item_id)
    if not (ask_password and ask_password(f"{it['number']}: правка начала отверждения")):
        return False
    end = tp_calc.parse_dt(it["cure_end"]) or auto_cure_end(db, item_id, start)
    db.set_stage_times(item_id, cure_start=tp_calc.fmt_dt(start), cure_end=tp_calc.fmt_dt(end))
    _write_cure_fields(db, item_id, start, end)
    db.log("начало отверждения", it["number"], "cure_start", it["cure_start"], tp_calc.fmt_dt(start))
    db.con.commit()
    return True


# ----------------------------------------------------------- для графиков
def durations(db, item_id, vals=None):
    """(ТП, ч; отверждение, ч) по зафиксированным моментам. Для старых записей
    из книги отверждение берётся из граф «Начало/Конец отверждения»."""
    it = db.item(item_id)
    vals = vals if vals is not None else db.values(item_id)
    tp0 = tp_calc.parse_dt(it["tp_start"])
    c0 = tp_calc.parse_dt(it["cure_start"]) or tp_calc.parse_dt(vals.get("Начало отверждения"))
    c1 = tp_calc.parse_dt(it["cure_end"]) or tp_calc.parse_dt(vals.get("Конец отверждения"))
    tp_h = hours(tp0, c0) if tp0 and c0 and c0 > tp0 else None
    cure_h = hours(c0, c1) if c0 and c1 and c1 > c0 else None
    return tp_h, cure_h


def editable(status):
    """Можно ли вносить данные изделия (массы и т.п.) - не в «Плане»."""
    return status != PLAN
