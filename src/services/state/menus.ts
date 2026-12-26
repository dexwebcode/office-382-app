// Построители контекстных меню (порт item_table.item_menu / plan_bar.plan_menu / _area_menu).

import type { MenuItem } from "../state/store";
import { useApp, requestPassword } from "../state/store";
import { choices, clean, forward } from "../../core/lifecycle";
import { PLAN } from "../../core/consts";
import { addDays, dayLabel, fmtDt } from "../../core/datetime";
import { commands } from "./commands/commands";

function db() {
  return useApp.getState().db!;
}

/** Меню изделия (ПКМ по плитке/строке). */
export function itemMenuItems(itemId: number, extra: MenuItem[] = []): MenuItem[] {
  const d = db();
  const it = d.item(itemId);
  if (!it) return [];
  const st = useApp.getState();
  const fwd = forward(it.status);
  const items: MenuItem[] = [];

  for (const s of fwd.slice(0, 3)) {
    items.push({ label: `→ ${s}`, onClick: () => commands.setStatus([itemId], s) });
  }
  if (fwd.length > 3) {
    items.push({
      label: `→ ещё…`,
      submenu: fwd.slice(3).map((s) => ({ label: s, onClick: () => commands.setStatus([itemId], s) })),
    });
  }
  const allStatuses = choices(d, it.status);
  items.push({
    label: "Статус",
    submenu: allStatuses.map((s) => {
      const locked = s.includes(" 🔒");
      return {
        label: s,
        onClick: () => commands.setStatus([itemId], clean(s)),
      };
    }),
  });

  const splitOpts = d.splitOptions(itemId);
  if (d.splitTargets(it.type_id).length) {
    items.push({
      label: "⑂ Разделить…",
      disabled: splitOpts.every((o) => o.reason),
      onClick: () => st.openModal({ kind: "split", props: { itemId } }),
    });
  }
  items.push({ separator: true });
  items.push({
    label: "Расширенные параметры…",
    onClick: () => st.openModal({ kind: "extraParams", props: { itemId } }),
  });
  items.push({
    label: "Карточка изделия (?)",
    onClick: () => st.openModal({ kind: "itemInfo", props: { itemId } }),
  });
  items.push({ separator: true });
  items.push({ label: "Переименовать изделие … 🔒", onClick: () => commands.renameItem(itemId) });
  items.push({ label: "Переименовать партию … 🔒", onClick: () => commands.renameBatch(it.batch_id) });
  if (extra.length) {
    items.push({ separator: true });
    items.push(...extra);
  }
  return items;
}

/** Меню запланированной партии (ПКМ по плитке плана). */
export function planMenuItems(batchId: number, itemId: number): MenuItem[] {
  const d = db();
  const batch = d.batch(batchId);
  const it = d.item(itemId);
  if (!batch || !it) return [];
  const t = d.typeRow(batch.type_id);
  const st = useApp.getState();
  const items: MenuItem[] = [
    { label: "▶ В работу: начать ТП сейчас (вся партия)", onClick: () => commands.startTpNow(batchId, itemId) },
    {
      label: "▶ В работу: начать ТП… (дата и время)",
      onClick: () =>
        st.openModal({
          kind: "startTpPick",
          props: { batchId, itemId },
        }),
    },
    { separator: true },
  ];
  const start = batch.tp_start ? new Date(batch.tp_start) : null;
  const today = new Date();
  items.push({
    label: `Перенести партию ${batch.number} на`,
    submenu: Array.from({ length: 15 }, (_, i) => {
      const d0 = addDays(today, i);
      const ns = start ? new Date(d0.getFullYear(), d0.getMonth(), d0.getDate(), start.getHours(), start.getMinutes()) : new Date(d0.getFullYear(), d0.getMonth(), d0.getDate(), 9, 0);
      const weekend = ns.getDay() === 0 || ns.getDay() === 6;
      return {
        label: dayLabel(d0) + (weekend ? "  (выходной)" : ""),
        onClick: () => {
          const newNumber = `${t?.prefix ?? ""}${String(ns.getDate()).padStart(2, "0")}${String(ns.getMonth() + 1).padStart(2, "0")}${ns.getFullYear()}`;
          d.moveBatch(batchId, newNumber, fmtDt(ns, true), fmtDt(ns, false));
          st.refresh();
          st.selectItem(itemId);
        },
      };
    }),
  });
  items.push({
    label: `Убрать ${it.number} из плана`,
    onClick: async () => {
      const ok = await window.confirm(`Убрать ${it.number} из плана?`);
      if (ok) {
        d.deleteItem(itemId);
        st.selectItem(null);
        st.refresh();
      }
    },
  });
  items.push({ separator: true });
  items.push({
    label: "Расширенные параметры…",
    onClick: () => st.openModal({ kind: "extraParams", props: { itemId } }),
  });
  return items;
}

/** Меню пустой области / заголовка партии. */
export function areaMenuItems(batchId: number | null): MenuItem[] {
  const st = useApp.getState();
  const items: MenuItem[] = [
    { label: "＋ Новая партия…", onClick: () => st.openModal({ kind: "newBatch" }) },
  ];
  if (batchId !== null) {
    const d = db();
    const b = d.batch(batchId);
    items.push({ separator: true });
    items.push({
      label: `＋ Изделие в партию ${b?.number ?? ""}`,
      onClick: () => {
        if (!b) return;
        d.addItem(batchId);
        st.refresh();
      },
    });
  }
  const ids = st.multiSel.length ? st.multiSel : st.selectedItemId !== null ? [st.selectedItemId] : [];
  if (ids.length) {
    items.push({ separator: true });
    items.push({ label: `✕ Удалить выделенные (${ids.length}) 🔒`, danger: true, onClick: () => commands.deleteSelected() });
    items.push({ label: "Снять выделение", onClick: () => st.setMultiSel([]) });
  }
  return items;
}

/** Меню мультивыделения. */
export function multiMenuItems(ids: number[], status: string): MenuItem[] {
  const st = useApp.getState();
  const d = db();
  const items: MenuItem[] = [
    {
      label: `Статус для ${ids.length} шт.`,
      submenu: d.statuses().map((s) => ({
        label: s.name + (forward(status).includes(s.name) ? "" : " 🔒"),
        onClick: () => commands.setStatus(ids, s.name),
      })),
    },
    { separator: true },
    { label: `✕ Удалить выделенные (${ids.length}) 🔒`, danger: true, onClick: () => commands.deleteSelected() },
    { label: "Снять выделение", onClick: () => st.setMultiSel([]) },
  ];
  return items;
}

export { requestPassword };
