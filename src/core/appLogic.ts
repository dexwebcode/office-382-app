// Прикладная логика поверх БД (порт расчётов из main.py).

import { addHours, fmtDt, hoursBetween, parseDt, parseNum } from "./datetime";
import { plan, substatusOf } from "./tpCalc";
import { PLAN, WORK } from "./consts";
import type { Database } from "../db/database";
import type { ItemRow, ItemValues, TpPlan, TypeFieldRow } from "./types";

/** План ТП изделия; факт из граф отверждения перекрывает расчёт. */
export function itemPlan(db: Database, it: ItemRow, vals?: ItemValues): TpPlan | null {
  const batch = db.batch(it.batch_id);
  const t = db.typeRow(it.type_id);
  const v = vals !== undefined ? vals : db.values(it.id);
  let start = parseDt(batch?.tp_start);
  const factS = parseDt(v["Начало отверждения"]);
  const factE = parseDt(v["Конец отверждения"]);
  if (start === null && factS === null) return null;
  if (start === null) start = addHours(factS!, -(t?.tp_hours ?? 8));
  const p = plan(start, t?.tp_hours ?? 8, t?.cure_min ?? 140, t?.cure_max ?? 150, batch?.cure_hours);
  if (factS) p.cure_start = factS;
  if (factE) p.cure_end = factE;
  if (factS || factE) {
    p.cure_hours = Math.round(((p.cure_end.getTime() - p.cure_start.getTime()) / 3600000) * 10) / 10;
    p.extended = p.cure_hours > (t?.cure_max ?? 150);
  }
  return p;
}

/** Значения, которые программа считает сама (если факт не введён). */
export function calcValues(db: Database, it: ItemRow, vals?: ItemValues): Record<string, string> {
  const v = db.values(it.id);
  const out: Record<string, string> = {};
  const p = itemPlan(db, it, {});
  if (p) {
    out.cure_start = fmtDt(p.cure_start, true);
    out.cure_end = fmtDt(p.cure_end, true);
  }
  const fact = itemPlan(db, it, v);
  if (fact) out.cure_hours = `${fact.cure_hours}`;
  const nominal = db.typeRow(it.type_id)?.nominal_mass;
  const mass = parseNum(v["Масса топлива"], 0);
  if (nominal && mass > 0) {
    const pct = (mass / nominal) * 100;
    out.pct_nominal = pct.toFixed(2);
    out.pct_short = (100 - pct).toFixed(2);
  } else {
    out.pct_nominal = "";
    out.pct_short = "";
  }
  return out;
}

/** Значения граф для таблицы: факт, а если нет — расчёт. */
export function displayValues(db: Database, it: ItemRow, fields: TypeFieldRow[]): string[] {
  const vals = db.values(it.id);
  const calc = calcValues(db, it, vals);
  if (it.status === PLAN || it.status === WORK) {
    for (const key of ["cure_start", "cure_end", "cure_hours"]) delete calc[key];
  }
  return fields.map((f) => {
    let v = vals[f.name] ?? "";
    if (f.calc && ["pct_nominal", "pct_short", "cure_hours"].includes(f.calc) && f.calc in calc) {
      v = calc[f.calc] || v;
    } else if (!v && f.calc && calc[f.calc]) {
      v = calc[f.calc];
    }
    return v;
  });
}

/** Подпись этапа на плитке (порт main.py substatus). */
export function substatus(db: Database, it: ItemRow, p: TpPlan | null): string {
  const st = it.status;
  if (st === PLAN && p) return `План · ${fmtDt(p.tp_start, false)} ${fmtTime(p.tp_start)}`;
  if (st === WORK) {
    const t0 = parseDt(it.tp_start);
    return t0 ? `ТП с ${fmtDt(t0, false)} ${fmtTime(t0)}` : "В работе";
  }
  if (st === "Отверждение") {
    const end = parseDt(it.cure_end);
    if (end && new Date() >= end) return "Готово к снятию";
    return end ? `Отв. до ${fmtDt(end, false)} ${fmtTime(end)}` : "Отверждение";
  }
  return "";
}

export function fmtTime(d: Date): string {
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

/** Дата изделия для графика: заливка, иначе родителя, иначе начало ТП. */
export function itemDate(db: Database, it: ItemRow, vals: ItemValues, p: TpPlan | null): Date | null {
  let d = parseDt(vals["Дата заливки"]);
  if (d === null && it.parent_id) {
    d = parseDt(db.values(it.parent_id)["Дата заливки"]);
  }
  return d ?? (p ? p.tp_start : null);
}

export function itemNumberShort(number: string, batchNumber: string): string {
  if (number.startsWith(batchNumber + ".")) return number.slice(batchNumber.length);
  return number;
}
