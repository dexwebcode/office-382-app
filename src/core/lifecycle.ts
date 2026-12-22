// Жизненный цикл изделия (порт lifecycle.py).
//   План ─▶ В работе ─▶ Отверждение ─▶ В наличии ─▶ исход
//     │                                └──▶ Брак

import {
  CRASH,
  CURE,
  DEFAULT_MIN_CURE,
  DEFAULT_TARGET_CURE,
  DEFECT,
  FLIGHT_OK,
  LOCK_MARK,
  PLAN,
  SCRAP,
  SHIPPED,
  STAND_OK,
  STOCK,
  WORK,
} from "./consts";
import { addHours, fmtDt, hoursBetween, nowRounded, parseDt } from "./datetime";
import { nextWorkMoment } from "./tpCalc";
import type { Database } from "../db/database";
import type { ItemValues } from "./types";

export const STAGES = [PLAN, WORK, CURE, STOCK];
export const OUTCOMES = [SHIPPED, FLIGHT_OK, STAND_OK, CRASH, SCRAP];
export const SERVICE = ["Идёт на Лунь", "Разделено", "Тест"];

// этапы и исходы — модульные константы (как в lifecycle.py)
export {
  PLAN,
  WORK,
  CURE,
  STOCK,
  DEFECT,
  SHIPPED,
  CRASH,
  SCRAP,
  STAND_OK,
  FLIGHT_OK,
  LOCK_MARK,
};

/** Допустимые переходы вперёд (без пароля). */
export const NEXT: Record<string, string[]> = {
  [PLAN]: [WORK],
  [WORK]: [CURE, DEFECT],
  [CURE]: [STOCK, DEFECT],
  [STOCK]: [SHIPPED, FLIGHT_OK, STAND_OK, CRASH, DEFECT, SCRAP, "Идёт на Лунь"],
  [SHIPPED]: [FLIGHT_OK, STAND_OK, CRASH, SCRAP],
  [FLIGHT_OK]: [CRASH, SCRAP],
  [STAND_OK]: [CRASH, SCRAP],
  [CRASH]: [SCRAP],
  [DEFECT]: [SCRAP, "Тест"],
  Тест: [SCRAP, DEFECT],
  "Идёт на Лунь": ["Разделено", STOCK],
};

export function forward(current: string): string[] {
  return NEXT[current] ?? [];
}

/** Варианты списка «Статус»: текущий, допустимые вперёд, остальные с замком. */
export function choices(db: Database, current: string): string[] {
  const names = db.statuses().map((s) => s.name);
  const fwd = forward(current).filter((s) => names.includes(s));
  const rest = names.filter((s) => s !== current && !fwd.includes(s));
  return [current, ...fwd, ...rest.map((s) => s + LOCK_MARK)];
}

export function clean(name: string): string {
  return name.replace(LOCK_MARK, "").trim();
}

export function needsPassword(current: string, next: string): boolean {
  return next !== current && !forward(current).includes(next);
}

export function editable(status: string): boolean {
  return status !== PLAN;
}

export type AskPassword = (reason: string) => Promise<boolean> | boolean;

/** Смена статуса с побочными действиями этапа. Возвращает true, если сменили. */
export async function changeStatus(
  db: Database,
  itemId: number,
  newRaw: string,
  askPassword?: AskPassword,
  when?: Date,
): Promise<boolean> {
  const next = clean(newRaw);
  const it = db.item(itemId);
  if (!it) return false;
  const cur = it.status;
  if (next === cur) return false;
  if (needsPassword(cur, next)) {
    if (!askPassword || !(await askPassword(`${it.number}: «${cur}» → «${next}»`))) {
      return false;
    }
  }
  const moment = when ?? nowRounded();
  if (next === WORK) {
    if (cur === PLAN || !it.tp_start) {
      db.setStageTimes(itemId, { tp_start: fmtDt(moment, true) });
      db.setValue(itemId, "Дата заливки", fmtDt(moment, false), false, false);
      const t = db.typeRow(it.type_id);
      const cure0 = addHours(moment, t?.tp_hours ?? 8);
      db.setValue(itemId, "Начало отверждения", fmtDt(cure0, true), false, false);
    }
    if (cur === CURE) {
      clearCure(db, itemId);
    }
  } else if (next === CURE) {
    if (!it.tp_start) db.setStageTimes(itemId, { tp_start: "" });
    startCure(db, itemId, moment);
  } else if (next === PLAN) {
    db.setStageTimes(itemId, { tp_start: "", cure_start: "", cure_end: "" });
    clearCure(db, itemId);
  }
  db.setStatus(itemId, next);
  return true;
}

export function startCure(db: Database, itemId: number, moment: Date) {
  const end = autoCureEnd(db, itemId, moment);
  db.setStageTimes(itemId, { cure_start: fmtDt(moment, true), cure_end: fmtDt(end, true) });
  writeCureFields(db, itemId, moment, end);
}

export function clearCure(db: Database, itemId: number) {
  db.setStageTimes(itemId, { cure_start: "", cure_end: "" });
  for (const name of ["Начало отверждения", "Конец отверждения", "Отверждение, часов"]) {
    db.setValue(itemId, name, "", false, false);
  }
  db.commit();
}

function writeCureFields(db: Database, itemId: number, start: Date, end: Date) {
  db.setValue(itemId, "Начало отверждения", fmtDt(start, true), false, false);
  db.setValue(itemId, "Конец отверждения", fmtDt(end, true), false, false);
  db.setValue(itemId, "Отверждение, часов", `${hoursBetween(start, end)}`, false, false);
  db.commit();
}

export function recipeOf(db: Database, itemId: number): string {
  const it = db.item(itemId);
  if (!it) return "";
  return (db.values(itemId)["Марка"] || db.batch(it.batch_id)?.recipe || "").trim();
}

/** Минимум отверждения по марке (справочник 🔒), иначе 140 ч. */
export function minCure(db: Database, itemId: number): number {
  const row = db
    .refs("марка")
    .find((r) => r.name === recipeOf(db, itemId));
  return row && row.num ? row.num : DEFAULT_MIN_CURE;
}

export function targetCure(db: Database, itemId: number): number {
  const it = db.item(itemId);
  const batch = it ? db.batch(it.batch_id) : undefined;
  return batch?.cure_hours ?? DEFAULT_TARGET_CURE;
}

export function autoCureEnd(db: Database, itemId: number, start: Date): Date {
  const need = Math.max(targetCure(db, itemId), minCure(db, itemId));
  return nextWorkMoment(addHours(start, need));
}

/** Ручной конец отверждения: не меньше минимума марки, иначе — пароль. */
export async function setCureEnd(
  db: Database,
  itemId: number,
  end: Date,
  askPassword?: AskPassword,
): Promise<boolean> {
  const it = db.item(itemId);
  if (!it) return false;
  const start = parseDt(it.cure_start) || parseDt(db.values(itemId)["Начало отверждения"]);
  if (!start) return false;
  const h = hoursBetween(start, end);
  const mn = minCure(db, itemId);
  if (h < mn) {
    if (
      !askPassword ||
      !(await askPassword(`${it.number}: отверждение ${h} ч меньше минимума марки ${mn} ч`))
    ) {
      return false;
    }
  }
  db.setStageTimes(itemId, { cure_start: fmtDt(start, true), cure_end: fmtDt(end, true) });
  writeCureFields(db, itemId, start, end);
  db.log("конец отверждения", it.number, "cure_end", it.cure_end, fmtDt(end, true));
  db.commit();
  return true;
}

/** Начало отверждения фиксирует программа; ручная правка — только с паролем. */
export async function setCureStart(
  db: Database,
  itemId: number,
  start: Date,
  askPassword?: AskPassword,
): Promise<boolean> {
  const it = db.item(itemId);
  if (!it) return false;
  if (!askPassword || !(await askPassword(`${it.number}: правка начала отверждения`))) {
    return false;
  }
  const end = parseDt(it.cure_end) || autoCureEnd(db, itemId, start);
  db.setStageTimes(itemId, { cure_start: fmtDt(start, true), cure_end: fmtDt(end, true) });
  writeCureFields(db, itemId, start, end);
  db.log("начало отверждения", it.number, "cure_start", it.cure_start, fmtDt(start, true));
  db.commit();
  return true;
}

/** (ТП, ч; отверждение, ч) по зафиксированным моментам — для графиков. */
export function durations(db: Database, itemId: number, vals?: ItemValues): [number | null, number | null] {
  const it = db.item(itemId);
  if (!it) return [null, null];
  const v = vals ?? db.values(itemId);
  const tp0 = parseDt(it.tp_start);
  const c0 = parseDt(it.cure_start) || parseDt(v["Начало отверждения"]);
  const c1 = parseDt(it.cure_end) || parseDt(v["Конец отверждения"]);
  const tpH = tp0 && c0 && c0 > tp0 ? hoursBetween(tp0, c0) : null;
  const cureH = c0 && c1 && c1 > c0 ? hoursBetween(c0, c1) : null;
  return [tpH, cureH];
}
