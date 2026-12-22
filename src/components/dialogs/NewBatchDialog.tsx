// Диалог «Новая партия» (порт dialogs.NewBatchDialog).

import { useMemo, useState } from "react";
import { Modal, ErrorText } from "../common/Modal";
import { useApp } from "../../state/store";
import { fmtDt, parseDt } from "../../core/datetime";
import { plan } from "../../core/tpCalc";
import { WORK_DAYS } from "../../core/tpCalc";
import { CalendarPopover } from "../common/Calendar";

const TIMES = Array.from({ length: 16 }, (_, h) => Array.from({ length: 2 }, (_, i) => `${String(h + 6).padStart(2, "0")}:${i === 0 ? "00" : "30"}`)).flat();

export function NewBatchDialog() {
  const db = useApp((s) => s.db)!;
  const currentTypeId = useApp((s) => s.currentTypeId);
  const refresh = useApp((s) => s.refresh);
  const selectItem = useApp((s) => s.selectItem);
  const closeModal = useApp((s) => s.closeModal);
  const showToast = useApp((s) => s.showToast);

  const types = db.types();
  const [typeId, setTypeId] = useState<number>(currentTypeId ?? types[0]?.id ?? 0);
  const [date, setDate] = useState(fmtDt(new Date(), false));
  const [time, setTime] = useState(db.getSetting("plan_time", "09:00") ?? "09:00");
  const [count, setCount] = useState("2");
  const [cure, setCure] = useState(db.getSetting("plan_cure", "150") ?? "150");
  const [recipe, setRecipe] = useState("");
  const [number, setNumber] = useState("");
  const [calOpen, setCalOpen] = useState(false);
  const [error, setError] = useState("");

  const t = types.find((x) => x.id === typeId);
  const recipes = db.refNames("марка");

  const start = useMemo(() => parseDt(`${date} ${time}`), [date, time]);
  const cureNum = parseFloat(cure.replace(",", ".")) || 150;

  const preview = useMemo(() => {
    if (!t || !start) return { text: "", warn: false };
    const p = plan(start, t.tp_hours ?? 8, t.cure_min ?? 140, t.cure_max ?? 150, cureNum);
    let text = `Окончание ТП / начало отверждения: ${fmtDt(p.cure_start, true)}\nСнятие с отверждения: ${fmtDt(p.cure_end, true)}  (${p.cure_hours} ч)`;
    let warn = false;
    if (p.extended) {
      text += `\n⚠ Снятие попадает на нерабочее время - отверждение удлинится до ${p.cure_hours} ч. Сдвиньте начало ТП, если нужно.`;
      warn = true;
    }
    if (!WORK_DAYS.has(start.getDay())) {
      text += "\n⚠ Начало ТП приходится на выходной.";
      warn = true;
    }
    return { text, warn };
  }, [t, start, cureNum]);

  const autoNumber = useMemo(() => {
    if (!t || !start) return "";
    return `${t.prefix}${String(start.getDate()).padStart(2, "0")}${String(start.getMonth() + 1).padStart(2, "0")}${start.getFullYear()}`;
  }, [t, start]);

  const create = () => {
    if (!db || !t || !start) {
      setError("Проверьте дату, время и число изделий");
      return;
    }
    const n = parseInt(count, 10);
    if (!n || n < 1) {
      setError("Проверьте дату, время и число изделий");
      return;
    }
    const num = (number || autoNumber).trim();
    if (db.batchByNumber(num)) {
      setError(`Партия ${num} уже есть`);
      return;
    }
    const values = { "Дата заливки": fmtDt(start, false) };
    const { ids } = db.createBatch(t.id, num, fmtDt(start, true), recipe.trim(), "", n, values, cureNum, "План");
    db.setSetting("plan_time", time);
    db.setSetting("plan_cure", `${cureNum}`);
    closeModal();
    refresh();
    selectItem(ids[0]);
    showToast(`Партия ${num} создана (${n} шт.)`);
  };

  if (!types.length) {
    return (
      <Modal title="Новая партия" width={420}>
        <p>Сначала создайте тип изделия («Типы 🔒»).</p>
      </Modal>
    );
  }

  return (
    <Modal
      title="Новая партия"
      width={560}
      footer={
        <>
          <button className="btn" onClick={closeModal}>Отмена</button>
          <button className="btn primary" onClick={create}>Создать</button>
        </>
      }
    >
      <div className="form-grid">
        <label>Тип изделия</label>
        <select value={typeId} onChange={(e) => setTypeId(Number(e.target.value))}>
          {types.map((x) => (
            <option key={x.id} value={x.id}>{x.name}</option>
          ))}
        </select>

        <label>Дата начала ТП</label>
        <span style={{ position: "relative", display: "inline-flex" }}>
          <input value={date} onChange={(e) => setDate(e.target.value)} style={{ width: 130 }} />
          <button type="button" className="btn small" style={{ border: "none", background: "none" }} onMouseDown={(e) => { e.preventDefault(); setCalOpen((o) => !o); }}>
            📅
          </button>
          {calOpen && (
            <CalendarPopover value={date} onPick={(text) => { setDate(text); }} onClose={() => setCalOpen(false)} />
          )}
        </span>

        <label>Время начала ТП</label>
        <select value={time} onChange={(e) => setTime(e.target.value)} style={{ width: 110 }}>
          {TIMES.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>

        <label>Изделий в партии</label>
        <input value={count} onChange={(e) => setCount(e.target.value)} style={{ width: 110 }} />

        <label>Отверждение, ч</label>
        <input value={cure} onChange={(e) => setCure(e.target.value)} style={{ width: 110 }} />

        <label>Марка</label>
        <select value={recipe} onChange={(e) => setRecipe(e.target.value)}>
          <option value="">—</option>
          {recipes.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>

        <label>Номер партии</label>
        <input value={number} placeholder={autoNumber} onChange={(e) => setNumber(e.target.value)} />
      </div>
      <div className={`preview${preview.warn ? " warn" : ""}`} style={{ marginTop: 10 }}>
        {preview.text}
      </div>
      <ErrorText text={error} />
    </Modal>
  );
}
