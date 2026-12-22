# -*- coding: utf-8 -*-
"""
Автотесты жизненного цикла изделия (ПРАВКИ_v3.md).
Запуск:  python -m pytest -q tests
"""

import os
import sys
from datetime import datetime, date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lifecycle as lc          # noqa: E402
import tp_calc                  # noqa: E402
from db import Database         # noqa: E402

ALLOW = lambda reason: True     # noqa: E731  - пароль введён верно
DENY = lambda reason: False     # noqa: E731  - пароль не введён / неверный


@pytest.fixture
def db(tmp_path):
    d = Database(str(tmp_path / "t.sqlite"), backup=False)
    fields = [{"name": n, "data_type": dt, "calc": c} for n, dt, c in [
        ("Марка", "марка", ""), ("Дата заливки", "дата", ""),
        ("Начало отверждения", "дата-время", "cure_start"),
        ("Конец отверждения", "дата-время", "cure_end"),
        ("Отверждение, часов", "число", "cure_hours"), ("Температура", "число", ""),
        ("Масса топлива", "число", ""), ("% от расчётного", "число", "pct_nominal"),
        ("Дата сборки", "дата", ""), ("Дата отгрузки", "дата", ""), ("Дата испытания", "дата", ""),
        ("Ответственный", "ответственный", "")]]
    d.save_type("Подельник", "ПДЛНК", 8, 140, 150, fields, nominal_mass=2066)
    d.upgrade_v2()
    d.set_setting("review_2025", "1")
    d.set_setting("review_outcomes", "1")
    d.set_setting("review_parker_li", "1")
    d.review_v3()
    tp_calc.HOLIDAYS.clear()
    return d


def make_plan(db, start="02.11.2026 09:00", n=2, recipe="НЕВА-3.4", cure=None):
    t = db.type_by_name("Подельник")
    s = tp_calc.parse_dt(start)
    _b, ids = db.create_batch(t["id"], f"ПДЛНК{s:%d%m%Y}", start, recipe=recipe, n_items=n,
                              values={"Дата заливки": s.strftime("%d.%m.%Y")}, cure_hours=cure)
    return ids


# ------------------------------------------------------------------ план
def test_new_batch_is_plan(db):
    ids = make_plan(db)
    assert all(db.item(i)["status"] == lc.PLAN for i in ids)
    assert not lc.editable(lc.PLAN)                 # массы в плане не вносятся
    assert lc.editable(lc.WORK)


def test_plan_can_be_moved(db):
    ids = make_plan(db, "02.11.2026 09:00")
    b = db.item(ids[0])["batch_id"]
    dest = db.move_batch(b, "ПДЛНК03112026", "03.11.2026 10:00", "03.11.2026")
    assert db.batch(dest)["tp_start"] == "03.11.2026 10:00"
    assert db.item(ids[0])["number"] == "ПДЛНК03112026.01"
    assert db.item(ids[0])["status"] == lc.PLAN


def test_plan_only_forward_to_work(db):
    assert lc.forward(lc.PLAN) == [lc.WORK]
    assert lc.needs_password(lc.PLAN, lc.CURE)       # перескочить этап - по паролю
    assert lc.needs_password(lc.PLAN, lc.STOCK)


# --------------------------------------------------------------- в работе
def test_to_work_records_tp_start(db):
    i = make_plan(db)[0]
    t0 = datetime(2026, 10, 29, 9, 30)
    assert lc.change_status(db, i, lc.WORK, when=t0)
    it = db.item(i)
    assert it["status"] == lc.WORK
    assert it["tp_start"] == "29.10.2026 09:30"     # фиксируется, в таблице не показывается
    assert db.values(i)["Дата заливки"] == "29.10.2026"


def test_skip_stage_without_password_refused(db):
    i = make_plan(db)[0]
    assert not lc.change_status(db, i, lc.CURE, ask_password=DENY)
    assert db.item(i)["status"] == lc.PLAN


# ------------------------------------------------------------ отверждение
def test_cure_auto_end_with_weekend(db):
    i = make_plan(db, cure=150)[0]
    lc.change_status(db, i, lc.WORK, when=datetime(2026, 10, 30, 9, 0))   # пт
    lc.change_status(db, i, lc.CURE, when=datetime(2026, 10, 30, 17, 0))  # пт 17:00
    it = db.item(i)
    assert it["cure_start"] == "30.10.2026 17:00"
    # 150 ч -> чт 05.11 23:00 -> ночь -> пт 06.11 08:00
    assert it["cure_end"] == "06.11.2026 08:00"
    v = db.values(i)
    assert v["Начало отверждения"] == "30.10.2026 17:00"
    assert v["Конец отверждения"] == "06.11.2026 08:00"
    assert v["Отверждение, часов"] == "159"


def test_cure_respects_holiday(db):
    tp_calc.HOLIDAYS.add(date(2026, 11, 4))
    i = make_plan(db, cure=140)[0]
    lc.change_status(db, i, lc.WORK, when=datetime(2026, 10, 29, 9, 0))
    lc.change_status(db, i, lc.CURE, when=datetime(2026, 10, 29, 17, 0))
    # 140 ч -> ср 04.11 13:00, но 04.11 праздник -> чт 05.11 08:00
    assert db.item(i)["cure_end"] == "05.11.2026 08:00"


def test_recipe_minimum_applies(db):
    db.save_refs("марка", db.ref_names("марка"), nums={"НЕВА-3.5": 160.0})
    i = make_plan(db, recipe="НЕВА-3.5", cure=150)[0]
    assert lc.min_cure(db, i) == 160.0
    lc.change_status(db, i, lc.WORK, when=datetime(2026, 11, 2, 9, 0))
    lc.change_status(db, i, lc.CURE, when=datetime(2026, 11, 2, 17, 0))
    start = tp_calc.parse_dt(db.item(i)["cure_start"])
    end = tp_calc.parse_dt(db.item(i)["cure_end"])
    assert lc.hours(start, end) >= 160


def test_neva34_minimum_is_140(db):
    i = make_plan(db, recipe="НЕВА-3.4")[0]
    assert lc.min_cure(db, i) == 140.0


def test_manual_end_below_minimum_needs_password(db):
    i = make_plan(db)[0]
    lc.change_status(db, i, lc.WORK, when=datetime(2026, 11, 2, 9, 0))
    lc.change_status(db, i, lc.CURE, when=datetime(2026, 11, 2, 17, 0))
    short = datetime(2026, 11, 8, 8, 0)               # 135 ч < 140
    assert not lc.set_cure_end(db, i, short, ask_password=DENY)
    assert db.item(i)["cure_end"] != "08.11.2026 08:00"
    assert lc.set_cure_end(db, i, short, ask_password=ALLOW)
    assert db.values(i)["Отверждение, часов"] == "135"


def test_manual_end_above_minimum_free(db):
    i = make_plan(db)[0]
    lc.change_status(db, i, lc.WORK, when=datetime(2026, 11, 2, 9, 0))
    lc.change_status(db, i, lc.CURE, when=datetime(2026, 11, 2, 17, 0))
    assert lc.set_cure_end(db, i, datetime(2026, 11, 9, 9, 0), ask_password=DENY)  # 160 ч


def test_cure_start_edit_needs_password(db):
    i = make_plan(db)[0]
    lc.change_status(db, i, lc.WORK, when=datetime(2026, 11, 2, 9, 0))
    lc.change_status(db, i, lc.CURE, when=datetime(2026, 11, 2, 17, 0))
    assert not lc.set_cure_start(db, i, datetime(2026, 11, 2, 12, 0), ask_password=DENY)
    assert lc.set_cure_start(db, i, datetime(2026, 11, 2, 12, 0), ask_password=ALLOW)
    assert db.item(i)["cure_start"] == "02.11.2026 12:00"


# ----------------------------------------------- в наличии / брак / исход
def test_after_cure_stock_or_defect(db):
    assert set(lc.forward(lc.CURE)) == {lc.STOCK, lc.DEFECT}
    i, j = make_plan(db)
    for x in (i, j):
        lc.change_status(db, x, lc.WORK)
        lc.change_status(db, x, lc.CURE)
    assert lc.change_status(db, i, lc.STOCK)
    assert lc.change_status(db, j, lc.DEFECT)
    assert db.item(i)["status"] == lc.STOCK and db.item(j)["status"] == lc.DEFECT


def test_outcomes_after_stock(db):
    # одни исходы для всех изделий: ЛИ, стенд, брак, авария, утилизация (+ отгружено)
    for o in ("Отгружено", "ЛИ — успешно", "Стенд — успешно", "Авария", "Брак", "Утилизирован"):
        assert o in lc.forward(lc.STOCK)
    names = [s["name"] for s in db.statuses()]
    for gone in ("Успешно отработал", "ЛИ — детонация", "Стенд — нештатно", "Использован"):
        assert gone not in names


def test_shipped_then_crash_without_password(db):
    i = make_plan(db)[0]
    for st in (lc.WORK, lc.CURE, lc.STOCK, lc.SHIPPED):
        assert lc.change_status(db, i, st, ask_password=DENY)
    # пришла информация об аварии - смена без пароля
    assert lc.change_status(db, i, lc.CRASH, ask_password=DENY)
    assert db.item(i)["status"] == lc.CRASH
    assert lc.change_status(db, i, lc.SCRAP, ask_password=DENY)


def test_success_can_become_crash(db):
    i = make_plan(db)[0]
    for st in (lc.WORK, lc.CURE, lc.STOCK, lc.FLIGHT_OK):
        lc.change_status(db, i, st)
    assert lc.change_status(db, i, lc.CRASH, ask_password=DENY)


def test_old_statuses_merged(tmp_path):
    d = Database(str(tmp_path / "old.sqlite"), backup=False)
    d.save_type("Паркер", "ДУ", 8, 140, 150, [{"name": "Дата заливки", "data_type": "дата"}])
    t = d.type_by_name("Паркер")
    b = d.insert_batch(t["id"], "ДУ010125", "01.01.2025 09:00")
    ids = [d.add_item(b, status=s) for s in ("ЛИ — детонация", "Стенд — нештатно", "Использован")]
    d.set_setting("review_v3b", "")
    d.review_v3b()
    assert [d.item(i)["status"] for i in ids] == ["Авария", "Авария", "Отгружено"]


def test_backward_needs_password(db):
    i = make_plan(db)[0]
    lc.change_status(db, i, lc.WORK)
    lc.change_status(db, i, lc.CURE)
    assert not lc.change_status(db, i, lc.WORK, ask_password=DENY)
    assert db.item(i)["status"] == lc.CURE
    assert lc.change_status(db, i, lc.WORK, ask_password=ALLOW)
    it = db.item(i)
    assert it["status"] == lc.WORK and it["cure_start"] == "" and it["cure_end"] == ""


def test_choices_mark_locked(db):
    ch = lc.choices(db, lc.CURE)
    assert ch[0] == lc.CURE and ch[1:3] == [lc.STOCK, lc.DEFECT]
    assert (lc.PLAN + lc.LOCK_MARK) in ch and lc.clean(lc.PLAN + lc.LOCK_MARK) == lc.PLAN


# -------------------------------------------------------------- графики
def test_durations_from_recorded_moments(db):
    i = make_plan(db, cure=150)[0]
    lc.change_status(db, i, lc.WORK, when=datetime(2026, 11, 2, 9, 0))
    lc.change_status(db, i, lc.CURE, when=datetime(2026, 11, 2, 17, 30))
    tp_h, cure_h = lc.durations(db, i)
    assert tp_h == 8.5
    assert cure_h == lc.hours(datetime(2026, 11, 2, 17, 30), tp_calc.parse_dt(db.item(i)["cure_end"]))


def test_durations_for_imported_record(db):
    i = make_plan(db)[0]
    db.set_value(i, "Начало отверждения", "14.09.2026 15:30")
    db.set_value(i, "Конец отверждения", "20.09.2026 06:00")
    tp_h, cure_h = lc.durations(db, i)
    assert tp_h is None and cure_h == 134.5


# --------------------------------------------------------- защита данных
def test_reference_minimum_stored_and_synced_field(db):
    db.save_refs("марка", ["НЕВА-3.4", "НЕВА-3.5"], nums={"НЕВА-3.4": 140.0, "НЕВА-3.5": 155.0})
    rows = {r["name"]: r["num"] for r in db.refs("марка")}
    assert rows == {"НЕВА-3.4": 140.0, "НЕВА-3.5": 155.0}
    assert db.history("марка")                         # правка справочника в журнале


def test_status_change_logged(db):
    i = make_plan(db)[0]
    lc.change_status(db, i, lc.WORK)
    assert any(h["action"] == "статус" and h["new"] == lc.WORK
               for h in db.history(db.item(i)["number"]))


# ------------------------------------------------------ деления оси времени
@pytest.mark.parametrize("start,end,expect", [
    ((2026, 9, 1), (2026, 10, 31), "1-е и 15-е"),     # 2 месяца
    ((2026, 10, 1), (2026, 10, 15), "дни"),            # 2 недели
    ((2025, 4, 1), (2026, 6, 1), "месяцы"),            # 14 месяцев
    ((2023, 1, 1), (2026, 6, 1), "кварталы"),          # 3,5 года
])
def test_date_axis_ticks(start, end, expect):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    from matplotlib.figure import Figure
    from stats_panel import set_date_axis
    ax = Figure().add_subplot(111)
    a, b = mdates.date2num(datetime(*start)), mdates.date2num(datetime(*end))
    ax.set_xlim(a, b)
    set_date_axis(ax, a, b)
    ticks = [mdates.num2date(t) for t in ax.xaxis.get_major_locator()() if a <= t <= b]
    days = {t.day for t in ticks}
    if expect == "1-е и 15-е":
        assert days == {1, 15} and len(ticks) >= 4            # было ~5 делений на 2 месяца
    elif expect == "дни":
        assert len(ticks) >= 7                                # каждый день или через день
    elif expect == "месяцы":
        assert days == {1} and len(ticks) >= 12
    else:
        assert days == {1} and {t.month for t in ticks} <= {1, 4, 7, 10}
