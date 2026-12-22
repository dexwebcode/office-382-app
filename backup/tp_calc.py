# -*- coding: utf-8 -*-
"""
Расчёт дат по шаблону ТП.

Вводится одно значение - дата и время начала ТП партии. Остальное:
    окончание ТП / начало отверждения = начало ТП + длительность ТП (8 ч);
    окно снятия                       = начало отверждения + [140; 150] ч;
    конец отверждения                 = первый рабочий момент не раньше 140 ч.
Если окно 140-150 ч целиком приходится на нерабочее время (выходные,
праздники, ночь), конец переносится на начало ближайшей смены, а партия
помечается как «удлинено».
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, date, time

# ---------------------------------------------------------------- календарь
WORK_DAYS = {0, 1, 2, 3, 4}          # пн-пт
SHIFT_START = time(8, 0)
SHIFT_END = time(17, 0)
HOLIDAYS: set[date] = set()           # заполняется из настроек

DATE_FMT = "%d.%m.%Y"
DATETIME_FMT = "%d.%m.%Y %H:%M"


def is_work_moment(moment: datetime) -> bool:
    return (moment.weekday() in WORK_DAYS
            and moment.date() not in HOLIDAYS
            and SHIFT_START <= moment.time() <= SHIFT_END)


def next_work_moment(moment: datetime) -> datetime:
    """Первый рабочий момент не раньше moment."""
    probe = moment
    for _ in range(60):                       # не дальше двух месяцев
        if is_work_moment(probe):
            return probe
        if (probe.weekday() in WORK_DAYS and probe.date() not in HOLIDAYS
                and probe.time() < SHIFT_START):
            return datetime.combine(probe.date(), SHIFT_START)
        probe = datetime.combine(probe.date() + timedelta(days=1), SHIFT_START)
    return moment


@dataclass
class TpPlan:
    tp_start: datetime
    cure_start: datetime
    cure_end: datetime
    cure_hours: float
    extended: bool          # отверждение дольше максимума из-за календаря

    def substatus(self, now: datetime | None = None) -> str:
        now = now or datetime.now()
        if now < self.tp_start:
            return "Запланировано"
        if now < self.cure_start:
            return "ТП"
        if now < self.cure_end:
            return "На отверждении"
        return "Готово"


def plan(tp_start: datetime, tp_hours: float = 8,
         cure_min: float = 140, cure_max: float = 150,
         target: float | None = None) -> TpPlan:
    """
    target - заданное время отверждения партии (по умолчанию 150 ч, можно менять).
    Без target снимаем не раньше cure_min. Если снятие попадает на нерабочее время,
    оно переносится на начало смены, а партия помечается «удлинено».
    """
    cure_start = tp_start + timedelta(hours=tp_hours)
    need = float(target) if target else cure_min
    end = next_work_moment(cure_start + timedelta(hours=need))
    hours = (end - cure_start).total_seconds() / 3600
    limit = float(target) if target else cure_max
    return TpPlan(tp_start, cure_start, end, round(hours, 1), hours > limit + 0.05)


def parse_dt(text) -> datetime | None:
    if isinstance(text, datetime):
        return text
    if not text:
        return None
    text = str(text).strip()
    for fmt in (DATETIME_FMT, DATE_FMT, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None


def fmt_dt(value: datetime | None, with_time=True) -> str:
    if value is None:
        return ""
    if with_time and (value.hour or value.minute):
        return value.strftime(DATETIME_FMT)
    return value.strftime(DATE_FMT)


if __name__ == "__main__":
    for start in ("27.10.2026 09:00", "29.10.2026 09:00", "30.10.2026 15:00"):
        p = plan(parse_dt(start))
        print(start, "->", fmt_dt(p.cure_end), p.cure_hours, "ч",
              "УДЛИНЕНО" if p.extended else "")
