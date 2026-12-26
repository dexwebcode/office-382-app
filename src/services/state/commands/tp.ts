// Старт технологического процесса партии: партия переносится на выбранное время,
// её плановые изделия переходят в «В работе». Разница двух команд только в дате:
// startTpNow берёт текущий момент, startTpAt — ту, что выбрал пользователь.

import { useApp } from "../store";
import { changeStatus } from "../../../core/lifecycle";
import { PLAN } from "../../../core/consts";
import { fmtDt } from "../../../core/datetime";
import { getDb } from "./shared";

export async function startTpAt(batchId: number, itemId: number, when: Date) {
  const db = getDb();
  const st = useApp.getState();
  const batch = db.batch(batchId);
  if (!batch) return;
  const t = db.typeRow(batch.type_id);
  // Только те изделия партии, что ещё в «Плане»: начатые и отверждённые не трогаем.
  const planIds = db.itemsByBatch(batchId).filter((x) => x.status === PLAN).map((x) => x.id);
  // Номер новой партии = префикс типа + дата начала (ДДММГГГГ).
  const newNumber = `${t?.prefix ?? ""}${String(when.getDate()).padStart(2, "0")}${String(when.getMonth() + 1).padStart(2, "0")}${when.getFullYear()}`;
  const dest = db.moveBatch(batchId, newNumber, fmtDt(when, true), fmtDt(when, false));
  for (const id of planIds) {
    await changeStatus(db, id, "В работе", undefined, when);
  }
  db.log("старт ТП", db.batch(dest)?.number ?? newNumber, "tp_start", "", fmtDt(when, true));
  db.commit();
  st.refresh();
  st.selectItem(itemId);
  st.showToast(`ТП начат: ${newNumber}`);
}

/** «▶ В работу: начать ТП сейчас (вся партия)» — минуты округлены вниз до 5. */
export async function startTpNow(batchId: number, itemId: number) {
  const now = new Date();
  now.setSeconds(0, 0);
  now.setMinutes(now.getMinutes() - (now.getMinutes() % 5));
  await startTpAt(batchId, itemId, now);
}
