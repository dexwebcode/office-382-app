// Общие помощники для всех модулей команд.
import { useApp } from "../store";
import { setHolidays } from "../../../core/tpCalc";

export function getDb() {
  const db = useApp.getState().db;
  if (!db) throw new Error("База не готова");
  return db;
}

/** ID выбранных изделий: мультивыделение или одно выбранное. */
export function selectedIds(): number[] {
  const st = useApp.getState();
  if (!st.db || st.selectedItemId === null) return [];
  const base = st.multiSel.length ? st.multiSel : [st.selectedItemId];
  return base.filter((id) => st.db!.item(id));
}

export function applyHolidaysFromSettings() {
  const db = getDb();
  const days = new Set<string>();
  for (const part of (db.getSetting("holidays", "") ?? "").replace(/;/g, ",").split(",")) {
    const s = part.trim();
    if (/^\d{1,2}.\d{1,2}.\d{4}$/.test(s)) days.add(s);
  }
  setHolidays(days);
}