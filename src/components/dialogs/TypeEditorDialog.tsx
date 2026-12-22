// Редактор типа изделия: шаблон ТП и набор колонок (порт dialogs.TypeEditor).

import { useState } from "react";
import { Modal } from "../common/Modal";
import { useApp } from "../../state/store";
import { CALC_FIELDS, FIELD_TYPES, GROUP_TITLES } from "../../core/consts";
import { guessGroup } from "../../db/database";
import type { FieldSpec } from "../../core/types";

interface RowState extends FieldSpec {
  grp: string;
}

export function TypeEditorDialog() {
  const db = useApp((s) => s.db)!;
  const modal = useApp((s) => s.modal);
  const refresh = useApp((s) => s.refresh);
  const closeModal = useApp((s) => s.closeModal);
  const setCurrentType = useApp((s) => s.setCurrentType);
  const showToast = useApp((s) => s.showToast);

  const typeRow = (modal?.props?.typeRow as { id: number } | undefined)
    ? db.typeRow((modal!.props!.typeRow as { id: number }).id)
    : undefined;

  const [name, setName] = useState(typeRow?.name ?? "");
  const [prefix, setPrefix] = useState(typeRow?.prefix ?? "");
  const [tpHours, setTpHours] = useState(String(typeRow?.tp_hours ?? 8));
  const [cureMin, setCureMin] = useState(String(typeRow?.cure_min ?? 140));
  const [cureMax, setCureMax] = useState(String(typeRow?.cure_max ?? 150));
  const [nominalMass, setNominalMass] = useState(typeRow?.nominal_mass != null ? String(typeRow.nominal_mass) : "");
  const [splitChecks, setSplitChecks] = useState<Record<string, boolean>>(() => {
    const current = new Set((typeRow?.split_into ?? "").split(",").map((n) => n.trim()).filter(Boolean));
    const names = db.types().map((t) => t.name);
    if (!typeRow) names.push("(этот же тип)");
    return Object.fromEntries(names.map((n) => [n, current.has(n)]));
  });
  const [partLabels, setPartLabels] = useState(typeRow?.part_labels ?? "");
  const [error, setError] = useState("");

  const defaultFields: FieldSpec[] = [
    ["Дата заливки", "дата", "", "", 0],
    ["Начало отверждения", "дата-время", "", "cure_start", 0],
    ["Конец отверждения", "дата-время", "", "cure_end", 1],
    ["Отверждение, часов", "число", "ч", "cure_hours", 0],
    ["Температура", "число", "°C", "", 0],
    ["Масса топлива", "число", "г", "", 1],
    ["Дата сборки", "дата", "", "", 0],
    ["Дата отгрузки", "дата", "", "", 0],
    ["Дата испытания", "дата", "", "", 0],
    ["Ответственный", "ответственный", "", "", 0],
    ["Марка", "марка", "", "", 0],
    ["% от расчётного", "число", "%", "pct_nominal", 0],
    ["% итогового недовеса", "число", "%", "pct_short", 0],
    ["Примечание", "текст", "", "", 0],
  ].map(([fn, dt, unit, calc, onTile]) => ({
    name: fn as string,
    data_type: dt as string,
    unit: unit as string,
    calc: calc as string,
    on_tile: !!onTile,
  }));

  const [rows, setRows] = useState<RowState[]>(() => {
    if (typeRow) {
      return db.fields(typeRow.id).map((f) => ({
        name: f.name,
        data_type: f.data_type,
        unit: f.unit,
        choices: f.choices,
        calc: f.calc,
        on_tile: !!f.on_tile,
        grp: f.grp || guessGroup(f.name),
      }));
    }
    return defaultFields.map((f) => ({ ...f, choices: "", grp: guessGroup(f.name) }));
  });

  const setRow = (i: number, patch: Partial<RowState>) => {
    setRows((rs) => rs.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  };

  const save = () => {
    const n = name.trim();
    const p = prefix.trim();
    if (!n || !p) {
      setError("Нужны название и префикс");
      return;
    }
    const nums = [parseFloat(tpHours), parseFloat(cureMin), parseFloat(cureMax)];
    if (nums.some((x) => isNaN(x))) {
      setError("Часы — числа");
      return;
    }
    const mass = nominalMass.trim() ? parseFloat(nominalMass.replace(",", ".")) : null;
    if (nominalMass.trim() && mass === null) {
      setError("Часы и масса — числа");
      return;
    }
    const fields: FieldSpec[] = rows
      .filter((r) => r.name.trim())
      .map((r) => ({
        name: r.name.trim(),
        data_type: r.data_type,
        unit: r.unit,
        choices: r.choices,
        calc: r.calc,
        on_tile: !!r.on_tile,
        grp: r.grp,
      }));
    const splitInto = Object.entries(splitChecks)
      .filter(([, v]) => v)
      .map(([nm]) => (nm === "(этот же тип)" ? n : nm))
      .join(", ");
    const labels = partLabels
      .split(";")
      .map((x) => x.trim())
      .filter(Boolean)
      .join(";");
    const id = db.saveType(n, p, nums[0], nums[1], nums[2], fields, mass, typeRow?.id ?? null, splitInto, labels);
    closeModal();
    refresh();
    setCurrentType(id);
    showToast(`Тип «${n}» сохранён`);
  };

  const typeNames = db.types().map((t) => t.name);
  const splitNames = typeRow ? typeNames : [...typeNames, "(этот же тип)"];

  return (
    <Modal
      title="Тип изделия"
      width={1040}
      footer={
        <>
          <button className="btn" onClick={closeModal}>Отмена</button>
          <button className="btn primary" onClick={save}>Сохранить тип</button>
        </>
      }
    >
      <div className="form-grid" style={{ gridTemplateColumns: "repeat(6, auto) 1fr" }}>
        {[
          ["Название", name, setName],
          ["Префикс номера", prefix, setPrefix],
          ["ТП, ч", tpHours, setTpHours],
          ["Отверждение мин, ч", cureMin, setCureMin],
          ["Отверждение макс, ч", cureMax, setCureMax],
          ["Расчётная масса, г", nominalMass, setNominalMass],
        ].map(([label, value, setter]) => (
          <span key={label as string} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <label style={{ fontSize: 11 }}>{label as string}</label>
            <input value={value as string} onChange={(e) => (setter as (v: string) => void)(e.target.value)} style={{ width: 130 }} />
          </span>
        ))}
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 8, margin: "10px 0", flexWrap: "wrap" }}>
        <b style={{ fontSize: 12 }}>Делится на:</b>
        {splitNames.map((nm) => (
          <label key={nm} style={{ display: "inline-flex", gap: 4, alignItems: "center", fontSize: 12 }}>
            <input
              type="checkbox"
              checked={!!splitChecks[nm]}
              onChange={(e) => setSplitChecks((c) => ({ ...c, [nm]: e.target.checked }))}
            />
            {nm}
          </label>
        ))}
        <b style={{ fontSize: 12, marginLeft: 10 }}>Части при делении (через ;):</b>
        <input value={partLabels} onChange={(e) => setPartLabels(e.target.value)} placeholder="Верх;Низ" style={{ width: 130 }} />
      </div>

      <div className="field-row" style={{ fontWeight: 700, fontSize: 12 }}>
        <span>Колонка</span>
        <span>Тип данных</span>
        <span>Ед.</span>
        <span>Варианты (через ;)</span>
        <span>Вкладка</span>
        <span>Расчёт</span>
        <span>Плитка</span>
      </div>
      <div className="field-rows">
        {rows.map((r, i) => (
          <div key={i} className="field-row">
            <input value={r.name} onChange={(e) => setRow(i, { name: e.target.value })} />
            <select value={r.data_type} onChange={(e) => setRow(i, { data_type: e.target.value })}>
              {FIELD_TYPES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <input value={r.unit} onChange={(e) => setRow(i, { unit: e.target.value })} />
            <input value={r.choices} onChange={(e) => setRow(i, { choices: e.target.value })} />
            <select value={r.grp} onChange={(e) => setRow(i, { grp: e.target.value })}>
              {Object.entries(GROUP_TITLES).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <select value={r.calc} onChange={(e) => setRow(i, { calc: e.target.value })}>
              <option value="">—</option>
              {Object.entries(CALC_FIELDS).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <input type="checkbox" checked={!!r.on_tile} onChange={(e) => setRow(i, { on_tile: e.target.checked })} />
          </div>
        ))}
      </div>
      <button className="btn small" style={{ marginTop: 8 }} onClick={() => setRows((rs) => [...rs, { name: "", data_type: "текст", unit: "", choices: "", calc: "", on_tile: false, grp: "сборка" }])}>
        + Колонка
      </button>
      {error && <div className="preview warn" style={{ marginTop: 8 }}>{error}</div>}
    </Modal>
  );
}

/** Выбор типа для редактирования (порт кнопки «Типы 🔒»). */
export function TypeSelectDialog() {
  const db = useApp((s) => s.db)!;
  const openModal = useApp((s) => s.openModal);
  const closeModal = useApp((s) => s.closeModal);
  return (
    <Modal title="Типы изделий 🔒" width={420}>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        {db.types().map((t) => (
          <button key={t.id} className="btn" style={{ justifyContent: "space-between" }} onClick={() => openModal({ kind: "typeEditor", props: { typeRow: { id: t.id } } })}>
            <span>{t.name} <span style={{ color: "#888" }}>({t.prefix})</span></span>
            <span>✎</span>
          </button>
        ))}
        <button
          className="btn primary"
          onClick={() => {
            closeModal();
            openModal({ kind: "typeEditor" });
          }}
        >
          + Новый тип
        </button>
      </div>
    </Modal>
  );
}
