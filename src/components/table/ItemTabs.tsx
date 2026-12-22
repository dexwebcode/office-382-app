// Таблица выбранной партии: вкладки по этапам, редактируемые ячейки
// (порт item_table.ItemTabs).

import { Fragment, useMemo, useState } from "react";
import { requestPassword, useApp } from "../../state/store";
import { displayValues } from "../../core/appLogic";
import { CALC_LOCKED, DATE_TYPES, GROUPS, GROUP_TITLES, PLAN, WORK } from "../../core/consts";
import { changeStatus, choices, clean, editable, needsPassword, setCureEnd, setCureStart } from "../../core/lifecycle";
import { parseDt } from "../../core/datetime";
import { DateField } from "../common/Calendar";
import { itemMenuItems } from "../../state/menus";
import type { ItemRow, TypeFieldRow } from "../../core/types";

const ABBR: Array<[string, string]> = [
  ["Масса корпуса, оснастки, топлива", "М. корп.+осн.+топл."],
  ["Масса оснастки в сборе", "М. оснастки"],
  ["Масса корпуса", "М. корпуса"],
  ["Масса с топливом", "М. с топливом"],
  ["Масса топлива", "М. топлива"],
  ["Первичный % недовеса", "Перв. % недовеса"],
  ["% итогового недовеса", "% недовеса"],
  ["% от расчётного", "% от расч."],
  ["Начало отверждения", "Начало отв."],
  ["Конец отверждения", "Конец отв."],
  ["Отверждение, часов", "Отв., ч"],
  ["Расширенные комментарии", "Комментарии"],
  ["Дата заливки", "Заливка"],
  ["Дата отгрузки", "Отгрузка"],
  ["Дата испытания", "Испытание"],
  ["Дата сборки", "Сборка"],
  ["Ответственный", "Ответств."],
];

function wrapHead(text: string, limit = 14): string {
  if (text.length <= limit) return text;
  for (const [full, short] of ABBR) {
    if (text.startsWith(full)) return short + text.slice(full.length);
  }
  return text;
}

export function ItemTabs() {
  const db = useApp((s) => s.db)!;
  const version = useApp((s) => s.version);
  const currentTypeId = useApp((s) => s.currentTypeId);
  const selectedItemId = useApp((s) => s.selectedItemId);
  const selectItem = useApp((s) => s.selectItem);

  const [tab, setTab] = useState(GROUPS[0] as string);
  const [edit, setEdit] = useState<{ itemId: number; fieldId: number; index: number } | null>(null);

  const type = currentTypeId !== null ? db.typeRow(currentTypeId) : undefined;
  const fields = useMemo(() => (type ? db.fields(type.id) : []), [db, type, version]);

  const batchId = useMemo(() => {
    if (selectedItemId === null) return null;
    const it = db.item(selectedItemId);
    return it ? it.batch_id : null;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedItemId, db, version]);

  const items = useMemo(() => (batchId !== null ? db.itemsByBatch(batchId) : []), [db, batchId, version]);

  const tabFields = useMemo(
    () => fields.filter((f) => (f.grp || "сборка") === tab),
    [fields, tab],
  );

  const activeTab = GROUPS.includes(tab as (typeof GROUPS)[number]) ? tab : GROUPS[0];

  if (!type || batchId === null) {
    return (
      <div className="panel table-panel">
        <div className="table-title">Выберите изделие — здесь откроется таблица его партии</div>
      </div>
    );
  }

  const batch = db.batch(batchId);

  const applyValue = async (ids: number[], field: TypeFieldRow | null, col: number, value: string) => {
    if (field === null) {
      // смена статуса через жизненный цикл
      for (const id of ids) {
        await changeStatus(db, id, clean(value), (reason) => requestPassword(reason));
      }
      useApp.getState().refresh();
      return;
    }
    if (DATE_TYPES.includes(field.data_type) && value && parseDt(value) === null) {
      useApp.getState().showToast(`Дата не распознана: ${value}`);
      return;
    }
    const pw = (reason: string) => requestPassword(reason);
    for (const id of ids) {
      if ((field.name === "Начало отверждения" || field.name === "Конец отверждения") && value) {
        const when = parseDt(value);
        if (when) {
          if (field.name.startsWith("Начало")) await setCureStart(db, id, when, pw);
          else await setCureEnd(db, id, when, pw);
        }
      } else {
        db.setValue(id, field.name, value);
      }
    }
    useApp.getState().refresh();
  };

  const rowLocked = (it: ItemRow, f: TypeFieldRow): boolean => {
    if (CALC_LOCKED.has(f.name)) return true;
    if (!editable(it.status)) return true;
    if (it.status === WORK && (f.name === "Начало отверждения" || f.name === "Конец отверждения")) return true;
    return false;
  };

  const context = (e: React.MouseEvent, it: ItemRow) => {
    e.preventDefault();
    selectItem(it.id);
    useApp.getState().openMenu({ x: e.clientX, y: e.clientY, kind: "item", itemId: it.id, extra: itemMenuItems(it.id) });
  };

  const rowSel = (e: React.MouseEvent, it: ItemRow) => {
    if (e.shiftKey) {
      const cur = items;
      const a = cur.findIndex((x) => x.id === selectedItemId);
      const b = cur.findIndex((x) => x.id === it.id);
      if (a !== -1 && b !== -1) {
        const lo = Math.min(a, b);
        const hi = Math.max(a, b);
        useApp.getState().setMultiSel(cur.slice(lo, hi + 1).map((x) => x.id));
        selectItem(it.id);
        return;
      }
    }
    if (e.ctrlKey || e.metaKey) {
      const st = useApp.getState();
      const set = new Set(st.multiSel.length ? st.multiSel : [st.selectedItemId!].filter(Boolean));
      if (set.has(it.id)) set.delete(it.id);
      else set.add(it.id);
      st.setMultiSel([...set]);
      selectItem(it.id);
      return;
    }
    selectItem(it.id);
  };

  return (
    <div className="panel table-panel">
      <div className="table-tabs">
        {GROUPS.filter((g) => g !== "доп").map((g) => {
          const has = fields.some((f) => (f.grp || "сборка") === g);
          if (!has) return null;
          return (
            <button key={g} className={g === activeTab ? "active" : ""} onClick={() => setTab(g)}>
              {GROUP_TITLES[g]}
            </button>
          );
        })}
      </div>
      <div className="table-title">
        Партия {batch?.number} · {type.name} · {items.length} шт.
      </div>
      <div className="table-scroll">
        <table className="data">
          <thead>
            <tr>
              <th className="num" style={{ minWidth: 120 }}>№</th>
              <th style={{ minWidth: 130 }}>{activeTab === "применение" ? "Исход" : "Статус"}</th>
              {tabFields.map((f) => (
                <th key={f.id} title={f.name}>
                  {wrapHead(f.name)}
                  {f.unit ? `, ${f.unit}` : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((it) => {
              const row = displayValues(db, it, tabFields);
              const statusChoices = choices(db, it.status);
              const isSel = selectedItemId === it.id;
              return (
                <tr
                  key={it.id}
                  className={isSel ? "selected" : ""}
                  onClick={(e) => rowSel(e, it)}
                  onContextMenu={(e) => context(e, it)}
                >
                  <td className="num" style={{ position: "sticky", left: 0, background: db.statusColor(it.status) }}>
                    <div className="cell">
                      <b>{it.number}</b>
                      {!!it.in_work && <span style={{ marginLeft: 6 }} title="В работе">⚒</span>}
                    </div>
                  </td>
                  <td style={{ background: db.statusColor(it.status) }}>
                    <CellEditor
                      kind="select"
                      value={it.status}
                      options={statusChoices}
                      locked={false}
                      onSave={async (v) => {
                        await applyValue([it.id], null, 1, v);
                      }}
                    />
                  </td>
                  {tabFields.map((f, i) => (
                    <td key={f.id} className={rowLocked(it, f) ? "locked" : ""}>
                      <CellEditor
                        kind={cellKind(f)}
                        value={row[i]}
                        options={db.choices(f) ?? undefined}
                        locked={rowLocked(it, f)}
                        withTime={f.data_type === "дата-время"}
                        onSave={(v) => applyValue([it.id], f, i + 2, v)}
                        editing={edit?.itemId === it.id && edit?.index === i}
                        onEdit={() => setEdit({ itemId: it.id, fieldId: f.id, index: i })}
                        onDone={() => setEdit(null)}
                      />
                    </td>
                  ))}
                </tr>
              );
            })}
            {items.length === 0 && (
              <tr>
                <td colSpan={2 + tabFields.length} style={{ color: "#999", padding: 8 }}>
                  В партии нет изделий.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function cellKind(f: TypeFieldRow): "text" | "select" | "date" | "readonly" {
  if (CALC_LOCKED.has(f.name)) return "readonly";
  if (f.data_type === "дата" || f.data_type === "дата-время") return "date";
  if (f.data_type === "список" || f.data_type === "марка" || f.data_type === "ответственный" || f.data_type === "руководитель") return "select";
  return "text";
}

function CellEditor({
  kind,
  value,
  options,
  locked,
  withTime,
  onSave,
  editing,
  onEdit,
  onDone,
}: {
  kind: "text" | "select" | "date" | "readonly";
  value: string;
  options?: string[];
  locked: boolean;
  withTime?: boolean;
  onSave: (v: string) => void;
  editing?: boolean;
  onEdit?: () => void;
  onDone?: () => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);

  if (kind === "readonly" || locked) {
    return (
      <div className="cell" title={locked ? "Заблокировано (этап/расчёт)" : "Рассчитывается программой"}>
        {value}
      </div>
    );
  }

  if (kind === "select") {
    return (
      <select
        defaultValue={value}
        style={{ border: "none", background: "transparent" }}
        onChange={(e) => {
          onSave(e.target.value);
          e.target.blur();
        }}
      >
        {options?.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
        {!options?.includes(value) && value && <option value={value}>{value}</option>}
      </select>
    );
  }

  if (kind === "date") {
    return (
      <DateField
        value={value}
        withTime={withTime}
        onSave={(text) => {
          onSave(text);
        }}
      />
    );
  }

  if (editing) {
    return (
      <input
        autoFocus
        value={draft ?? value}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={() => {
          if (draft !== null && draft !== value) onSave(draft);
          setDraft(null);
          onDone?.();
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") (e.target as HTMLInputElement).blur();
          if (e.key === "Escape") {
            setDraft(null);
            onDone?.();
          }
        }}
      />
    );
  }

  return (
    <div className="cell" onClick={() => onEdit?.()}>
      {value || <span style={{ color: "#bbb" }}>—</span>}
    </div>
  );
}
