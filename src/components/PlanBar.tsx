// Строка «План» над плитками (порт plan_bar.PlanBar).

import { useMemo, useState } from "react";
import { useApp } from "../state/store";
import { addDays, fmtDt, parseDt, shortDay } from "../core/datetime";
import { plan, WORK_DAYS, HOLIDAYS } from "../core/tpCalc";

const TIMES = Array.from({ length: 13 }, (_, i) => `${String(i + 7).padStart(2, "0")}:00`).concat([
  "08:30",
  "09:30",
  "13:30",
]);

function nextWorkDay(): Date {
  const today = new Date();
  for (let i = 1; i < 21; i++) {
    const d = addDays(today, i);
    if (WORK_DAYS.has(d.getDay()) && !HOLIDAYS.has(fmtDt(d, false))) return d;
  }
  return addDays(today, 1);
}

export function PlanBar() {
  const db = useApp((s) => s.db)!;
  const currentTypeId = useApp((s) => s.currentTypeId);
  const refresh = useApp((s) => s.refresh);
  const selectItem = useApp((s) => s.selectItem);
  const showToast = useApp((s) => s.showToast);
  const version = useApp((s) => s.version);
  void version;

  const t = currentTypeId !== null ? db.typeRow(currentTypeId) : undefined;
  const [dayShort, setDayShort] = useState(() => shortDay(nextWorkDay()));
  const [time, setTime] = useState(db.getSetting("plan_time", "09:00") ?? "09:00");
  const [count, setCount] = useState("2");
  const [cure, setCure] = useState(db.getSetting("plan_cure", "150") ?? "150");

  const days = useMemo(() => {
    const today = new Date();
    return Array.from({ length: 21 }, (_, i) => addDays(today, i));
  }, [version]);

  const start = useMemo(() => {
    const d = days.find((x) => shortDay(x) === dayShort) ?? days[0];
    return parseDt(`${fmtDt(d, false)} ${time}`);
  }, [dayShort, time, days]);

  const cureNum = parseFloat(cure.replace(",", ".")) || 150;
  const countNum = parseInt(count, 10) || 0;

  const preview = useMemo(() => {
    if (!t || !start) return { text: "", warn: false };
    const p = plan(start, t.tp_hours ?? 8, t.cure_min ?? 140, t.cure_max ?? 150, cureNum);
    const warn: string[] = [];
    if (p.extended) warn.push(`снятие в нерабочее время -> ${p.cure_hours} ч`);
    if (!WORK_DAYS.has(start.getDay())) warn.push("ТП в выходной");
    return { text: `${shortDay(p.cure_end)} ${fmtTime(p.cure_end)}`, warn: warn.length > 0, warnText: warn.join(", ") };
  }, [t, start, cureNum]);

  const add = () => {
    if (!db || !t || !start) return;
    if (countNum < 1 || cureNum <= 0) {
      showToast("Количество и отверждение — положительные числа");
      return;
    }
    const number = `${t.prefix}${String(start.getDate()).padStart(2, "0")}${String(start.getMonth() + 1).padStart(2, "0")}${start.getFullYear()}`;
    const values = { "Дата заливки": fmtDt(start, false) };
    const existing = db.batchByNumber(number);
    let firstId: number;
    if (existing) {
      const ids = Array.from({ length: countNum }, () => db.addItem(existing.id, null, "План", null, values, false));
      db.commit();
      firstId = ids[0];
    } else {
      const { ids } = db.createBatch(t.id, number, fmtDt(start, true), "", "", countNum, values, cureNum, "План");
      firstId = ids[0];
    }
    db.setSetting("plan_time", time);
    db.setSetting("plan_cure", `${cureNum}`);
    refresh();
    selectItem(firstId);
    showToast(`В план добавлено: ${countNum} шт. (${number})`);
  };

  return (
    <div className="plan-bar">
      <div className="head">
        <span className="title">План</span>
        <span className="plan-warn" style={{ margin: 0, flex: 1 }}>
          {preview.warn ? `⚠ ${preview.warnText}` : ""}
        </span>
        <button className="btn small primary" onClick={add}>
          ＋ В план
        </button>
      </div>
      <div className="plan-row">
        <label>День</label>
        <select value={dayShort} onChange={(e) => setDayShort(e.target.value)}>
          {days.map((d) => (
            <option key={fmtDt(d, false)}>{shortDay(d)}</option>
          ))}
        </select>
        <label>ТП с</label>
        <select value={time} onChange={(e) => setTime(e.target.value)}>
          {TIMES.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <label>Шт</label>
        <input type="number" min={1} value={count} onChange={(e) => setCount(e.target.value)} />
        <label>Отв., ч</label>
        <input type="number" min={1} value={cure} onChange={(e) => setCure(e.target.value)} />
        <label>Снятие</label>
        <span className="snyatie">{preview.text || "—"}</span>
      </div>
    </div>
  );
}

export function fmtTime(d: Date): string {
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
