// Рабочий календарь и расчёт ТП/отверждения (порт tp_calc.py).

import { addDays, addHours, dateKey, parseDt } from "./datetime";
import type { TpPlan } from "./types";

export const SHIFT_START = { h: 8, m: 0 };
export const SHIFT_END = { h: 17, m: 0 };
export const WORK_DAYS = new Set([1, 2, 3, 4, 5]); // пн-пт (JS getDay)

/** Праздники как «dd.MM.yyyy» (заполняются из настроек). */
export let HOLIDAYS = new Set<string>();

export function setHolidays(days: Set<string>) {
  HOLIDAYS = days;
}

export function isWorkMoment(moment: Date): boolean {
  if (!WORK_DAYS.has(moment.getDay())) return false;
  if (HOLIDAYS.has(dateKey(moment))) return false;
  const t = moment.getHours() * 60 + moment.getMinutes();
  return SHIFT_START.h * 60 <= t && t <= SHIFT_END.h * 60;
}

/** Первый рабочий момент не раньше moment (порт next_work_moment). */
export function nextWorkMoment(moment: Date): Date {
  let probe = new Date(moment);
  for (let i = 0; i < 90; i++) {
    if (isWorkMoment(probe)) return probe;
    const t = probe.getHours() * 60 + probe.getMinutes();
    if (
      WORK_DAYS.has(probe.getDay()) &&
      !HOLIDAYS.has(dateKey(probe)) &&
      t < SHIFT_START.h * 60
    ) {
      const r = new Date(probe);
      r.setHours(SHIFT_START.h, SHIFT_START.m, 0, 0);
      return r;
    }
    probe = addDays(new Date(probe.getFullYear(), probe.getMonth(), probe.getDate()), 1);
    probe.setHours(SHIFT_START.h, SHIFT_START.m, 0, 0);
  }
  return new Date(moment);
}

/**
 * План ТП: cure_start = tp_start + tp_hours; конец отверждения = cure_start + need,
 * сдвинутый на рабочий момент. extended — отверждение удлинилось из-за календаря.
 */
export function plan(
  tpStart: Date,
  tpHours = 8,
  cureMin = 140,
  cureMax = 150,
  target?: number | null,
): TpPlan {
  const cureStart = addHours(tpStart, tpHours);
  const need = target ? target : cureMin;
  const end = nextWorkMoment(addHours(cureStart, need));
  const hours = Math.round(((end.getTime() - cureStart.getTime()) / 3600000) * 10) / 10;
  const limit = target ? target : cureMax;
  return {
    tp_start: tpStart,
    cure_start: cureStart,
    cure_end: end,
    cure_hours: hours,
    extended: hours > limit + 0.05,
  };
}

/** Подпись этапа на плитке по плану (порт TpPlan.substatus). */
export function substatusOf(plan: TpPlan, now = new Date()): string {
  if (now < plan.tp_start) return "Запланировано";
  if (now < plan.cure_start) return "ТП";
  if (now < plan.cure_end) return "На отверждении";
  return "Готово";
}

export function parsePlanText(text: string): Date | null {
  return parseDt(text);
}
