// Действия тулбара и меню (порт команд main.py).

import { useApp, requestPassword, requestConfirm } from "../state/store";
import { changeStatus, editable, forward } from "../core/lifecycle";
import { PLAN } from "../core/consts";
import { downloadWorkbook, importWorkbook } from "../db/excel";
import { setHolidays } from "../core/tpCalc";
import { fmtDt } from "../core/datetime";

function getDb() {
  const db = useApp.getState().db;
  if (!db) throw new Error("База не готова");
  return db;
}

export function applyHolidaysFromSettings() {
  const db = getDb();
  const days = new Set<string>();
  for (const part of (db.getSetting("holidays", "") ?? "").replace(/;/g, ",").split(",")) {
    const s = part.trim();
    if (/^\d{1,2}\.\d{1,2}\.\d{4}$/.test(s)) days.add(s);
  }
  setHolidays(days);
}

/** ID выбранных изделий: мультивыделение или одно выбранное. */
export function selectedIds(): number[] {
  const st = useApp.getState();
  if (!st.db || st.selectedItemId === null) return [];
  const base = st.multiSel.length ? st.multiSel : [st.selectedItemId];
  return base.filter((id) => st.db!.item(id));
}

export const commands = {
  newBatch() {
    useApp.getState().openModal({ kind: "newBatch" });
  },

  async deleteSelected() {
    const db = getDb();
    const st = useApp.getState();
    const ids = selectedIds();
    if (!ids.length) return;
    const items = ids.map((id) => db.item(id)!);
    const names = items.map((i) => i.number).join(", ");
    const needPw = items.some((i) => i.status !== PLAN);
    if (needPw) {
      const ok = await requestPassword(`Удаление: ${items.length} шт.\n${names}`);
      if (!ok) return;
    }
    const ok = await requestConfirm({
      title: "Удаление",
      message: `Удалить изделия:\n${names}?`,
      danger: true,
    });
    if (!ok) return;
    for (const id of ids) db.deleteItem(id);
    st.selectItem(null);
    st.refresh();
    st.showToast(`Удалено: ${ids.length} шт.`);
  },

  split() {
    const st = useApp.getState();
    if (st.selectedItemId === null) return;
    st.openModal({ kind: "split", props: { itemId: st.selectedItemId } });
  },

  async toggleInWork() {
    const db = getDb();
    const st = useApp.getState();
    const ids = selectedIds();
    if (!ids.length) return;
    const it = db.item(ids[0])!;
    const target = !it.in_work;
    for (const id of ids) db.setInWork(id, target);
    st.refresh();
    st.showToast(target ? "⚒ В работе" : "⚒ Снято с работы");
  },

  fullTable() {
    useApp.getState().openModal({ kind: "fullTable" });
  },

  async types() {
    const ok = await requestPassword("Редактор типов");
    if (ok) useApp.getState().openModal({ kind: "typeSelect" });
  },

  async importExcel(file: File) {
    const db = getDb();
    const st = useApp.getState();
    const buf = await file.arrayBuffer();
    const report = importWorkbook(db, buf, (line) => console.log("[import]", line));
    applyHolidaysFromSettings();
    st.refresh();
    const total = Object.values(report.byType).reduce((a, b) => a + b, 0);
    st.showToast(`Импорт завершён: новых изделий ${total}, связей деления ${report.linked}`);
  },

  exportExcel() {
    const db = getDb();
    downloadWorkbook(db);
    useApp.getState().showToast("Экспорт в Excel готов");
  },

  data() {
    useApp.getState().openModal({ kind: "data" });
  },

  settings() {
    useApp.getState().openModal({ kind: "settings" });
  },

  info() {
    const st = useApp.getState();
    if (st.selectedItemId !== null) st.openModal({ kind: "itemInfo", props: { itemId: st.selectedItemId } });
  },

  async renameItem(itemId: number) {
    const db = getDb();
    const it = db.item(itemId);
    if (!it) return;
    const ok = await requestPassword(`Переименование изделия ${it.number}`);
    if (!ok) return;
    const name = window.prompt("Новый номер изделия", it.number);
    if (!name) return;
    try {
      db.renameItem(itemId, name);
      useApp.getState().refresh();
    } catch (e) {
      useApp.getState().showToast((e as Error).message);
    }
  },

  async renameBatch(batchId: number) {
    const db = getDb();
    const b = db.batch(batchId);
    if (!b) return;
    const ok = await requestPassword(`Переименование партии ${b.number}`);
    if (!ok) return;
    const name = window.prompt("Новый номер партии", b.number);
    if (!name) return;
    try {
      db.renameBatch(batchId, name);
      useApp.getState().refresh();
    } catch (e) {
      useApp.getState().showToast((e as Error).message);
    }
  },

  async setStatus(ids: number[], newStatus: string, when?: Date) {
    const db = getDb();
    const st = useApp.getState();
    const changed: number[] = [];
    for (const id of ids) {
      const ok = await changeStatus(db, id, newStatus, (reason) => requestPassword(reason), when);
      if (ok) changed.push(id);
    }
    if (changed.length) {
      st.refresh();
      st.showToast(`Статус «${newStatus}»: ${changed.length} шт.`);
    }
  },

  async startTpNow(batchId: number, itemId: number) {
    // «▶ В работу: начать ТП сейчас (вся партия)»
    const now = new Date();
    now.setSeconds(0, 0);
    now.setMinutes(now.getMinutes() - (now.getMinutes() % 5));
    await commands.startTpAt(batchId, itemId, now);
  },

  async startTpAt(batchId: number, itemId: number, when: Date) {
    const db = getDb();
    const st = useApp.getState();
    const batch = db.batch(batchId);
    if (!batch) return;
    const t = db.typeRow(batch.type_id);
    const planIds = db.itemsByBatch(batchId).filter((x) => x.status === PLAN).map((x) => x.id);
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
  },
};

/** Доступные переходы вперёд для пунктов меню. */
export function forwardStatuses(status: string): string[] {
  return forward(status);
}

export { editable };
