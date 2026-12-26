// Команды над изделиями и партиями: удаление, статус, переименование, деление и
// открытие диалогов. Общие помощники (база, выбранные id) — в ./shared, старт ТП
// — в ./tp, импорт/экспорт Excel — в ./excel.

import { useApp, requestPassword, requestConfirm } from "../store";
import { changeStatus } from "../../../core/lifecycle";
import { PLAN } from "../../../core/consts";
import { getDb, selectedIds } from "./shared";

export function newBatch() {
  useApp.getState().openModal({ kind: "newBatch" });
}

/** Удаление выбранных изделий. Пароль нужен, если хоть одно уже вышло из «Плана». */
export async function deleteSelected() {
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
}

export function split() {
  const st = useApp.getState();
  if (st.selectedItemId === null) return;
  st.openModal({ kind: "split", props: { itemId: st.selectedItemId } });
}

/** Переключает «в работе» у всех выбранных сразу — состоянием первого. */
export async function toggleInWork() {
  const db = getDb();
  const st = useApp.getState();
  const ids = selectedIds();
  if (!ids.length) return;
  const it = db.item(ids[0])!;
  const target = !it.in_work;
  for (const id of ids) db.setInWork(id, target);
  st.refresh();
  st.showToast(target ? "⚒ В работе" : "⚒ Снято с работы");
}

export function fullTable() {
  useApp.getState().openModal({ kind: "fullTable" });
}

export function info() {
  const st = useApp.getState();
  if (st.selectedItemId !== null) st.openModal({ kind: "itemInfo", props: { itemId: st.selectedItemId } });
}

export async function renameItem(itemId: number) {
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
}

export async function renameBatch(batchId: number) {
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
}

/** Смена статуса списком: отказ на одном (нет права/пароля) не останавливает остальные. */
export async function setStatus(ids: number[], newStatus: string, when?: Date) {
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
}
