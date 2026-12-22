// «Полная таблица» 🔒: все изделия типа, все графы включая скрытые.

import { useMemo, useState } from "react";
import { Modal } from "../common/Modal";
import { useApp } from "../../state/store";
import { displayValues } from "../../core/appLogic";
import { requestConfirm } from "../../state/store";

export function FullTableDialog() {
  const db = useApp((s) => s.db)!;
  const modal = useApp((s) => s.modal);
  const currentTypeId = useApp((s) => s.currentTypeId);
  const refresh = useApp((s) => s.refresh);
  const showToast = useApp((s) => s.showToast);

  const typeId = (modal?.props?.typeId as number) ?? currentTypeId;
  const t = typeId ? db.typeRow(typeId) : undefined;
  const fields = useMemo(() => (typeId ? db.fields(typeId) : []), [db, typeId]);
  const items = useMemo(() => (typeId ? db.items(typeId) : []), [db, typeId]);

  const del = async (itemId: number) => {
    const it = db.item(itemId);
    if (!it) return;
    const ok = await requestConfirm({
      title: "Удаление",
      message: `Удалить изделие ${it.number}?`,
      danger: true,
    });
    if (ok) {
      db.deleteItem(itemId);
      refresh();
      showToast(`Удалено: ${it.number}`);
    }
  };

  return (
    <Modal title={`Полная таблица — ${t?.name ?? ""} 🔒`} width={1100}>
      <div className="table-scroll" style={{ maxHeight: "70vh", margin: 0 }}>
        <table className="data">
          <thead>
            <tr>
              <th className="num">№</th>
              <th>Статус</th>
              {fields.map((f) => (
                <th key={f.id}>{f.name}{f.unit ? `, ${f.unit}` : ""}</th>
              ))}
              <th>Родитель</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {items.map((it) => {
              const parent = it.parent_id ? db.item(it.parent_id) : undefined;
              const row = displayValues(db, it, fields);
              return (
                <tr key={it.id}>
                  <td className="num" style={{ position: "sticky", left: 0, background: db.statusColor(it.status) }}>
                    <div className="cell">{it.number}</div>
                  </td>
                  <td>
                    <div className="cell" style={{ background: db.statusColor(it.status) }}>{it.status}</div>
                  </td>
                  {fields.map((f, i) => (
                    <td key={f.id}>
                      <div className="cell">{row[i]}</div>
                    </td>
                  ))}
                  <td>
                    <div className="cell">{parent?.number ?? ""}</div>
                  </td>
                  <td>
                    <div className="cell">
                      <button className="btn small danger" onClick={() => del(it.id)}>✕</button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Modal>
  );
}
