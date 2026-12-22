// Диалог «Деление» (порт dialogs.SplitDialog).

import { useMemo, useState } from "react";
import { Modal } from "../common/Modal";
import { useApp } from "../../state/store";
import { fmtDt } from "../../core/datetime";
import type { ItemTypeRow } from "../../core/types";

export function SplitDialog() {
  const db = useApp((s) => s.db)!;
  const modal = useApp((s) => s.modal);
  const refresh = useApp((s) => s.refresh);
  const closeModal = useApp((s) => s.closeModal);
  const selectItem = useApp((s) => s.selectItem);
  const showToast = useApp((s) => s.showToast);

  const itemId = modal?.props?.itemId as number;
  const it = db.item(itemId);
  const [typeId, setTypeId] = useState<number | null>(null);
  const [count, setCount] = useState("2");
  const [date, setDate] = useState(fmtDt(new Date(), false));
  const [error, setError] = useState("");

  const options = useMemo(() => (it ? db.splitOptions(itemId) : []), [db, itemId, it]);
  const type: ItemTypeRow | undefined = options.find((o) => o.type.id === typeId)?.type;
  const parentBatch = it ? db.batch(it.batch_id) : undefined;

  const previewNumbers = useMemo(() => {
    if (!it || !type) return [];
    const labels = db.partLabels(type.id);
    if (type.id === it.type_id) {
      const initials = labels.map((l) => l[0].toUpperCase());
      const n = parseInt(count, 10) || 0;
      const suffixes =
        labels.length && n <= labels.length && new Set(initials.slice(0, n)).size === n
          ? initials.slice(0, n)
          : Array.from({ length: n }, (_, k) => String(k + 1));
      return suffixes.map((s) => `${it.number}.${s}`);
    }
    const n = parseInt(count, 10) || 0;
    const prefix = `${type.prefix}${String(parseInt(date.slice(0, 2), 10)).padStart(2, "0")}${String(parseInt(date.slice(3, 5), 10)).padStart(2, "0")}${date.slice(6)}`;
    return Array.from({ length: n }, (_, k) => `${prefix}.${String(k + 1).padStart(2, "0")}`);
  }, [it, type, count, date, db]);

  if (!it) return null;

  const childBatchNumber =
    type && type.id !== it.type_id
      ? `${type.prefix}${String(parseInt(date.slice(0, 2), 10)).padStart(2, "0")}${String(parseInt(date.slice(3, 5), 10)).padStart(2, "0")}${date.slice(6)}`
      : null;

  const doSplit = () => {
    if (!it || !type) return;
    const n = parseInt(count, 10);
    if (!n || n < 2 || n > 6) {
      setError("Количество частей — от 2 до 6");
      return;
    }
    if (!date) {
      setError("Нужна дата деления");
      return;
    }
    const ids = db.splitItem(it.id, type.id, childBatchNumber, n, ["Дата заливки", "Марка"], date);
    closeModal();
    refresh();
    selectItem(ids[0]);
    showToast(`Деление: ${n} шт. → ${type.name}`);
  };

  return (
    <Modal
      title={`Деление ${it.number}`}
      width={480}
      footer={
        <>
          <button className="btn" onClick={closeModal}>Отмена</button>
          <button className="btn primary" disabled={!type} onClick={doSplit}>Разделить</button>
        </>
      }
    >
      {options.length === 0 && <p>Это изделие нельзя делить (шаблон типа не задаёт деление).</p>}
      <div className="form-grid">
        <label>Делится на</label>
        <select value={typeId ?? ""} onChange={(e) => setTypeId(Number(e.target.value))}>
          <option value="" disabled>— выберите тип —</option>
          {options.map((o) => (
            <option key={o.type.id} value={o.type.id} disabled={!!o.reason}>
              {o.type.name}{o.reason ? ` — ${o.reason}` : ""}
            </option>
          ))}
        </select>

        <label>Количество частей</label>
        <input value={count} onChange={(e) => setCount(e.target.value)} style={{ width: 90 }} />

        <label>Дата деления</label>
        <input value={date} onChange={(e) => setDate(e.target.value)} style={{ width: 110 }} />

        {parentBatch && type && type.id !== it.type_id && (
          <>
            <label>Партия потомков</label>
            <span style={{ fontWeight: 700 }}>{childBatchNumber}</span>
          </>
        )}
      </div>
      {previewNumbers.length > 0 && (
        <div className="preview" style={{ marginTop: 10 }}>
          Номера частей: {previewNumbers.join(", ")}
        </div>
      )}
      {error && <div className="preview warn" style={{ marginTop: 8 }}>{error}</div>}
    </Modal>
  );
}
