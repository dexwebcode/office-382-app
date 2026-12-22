// Настройки (порт dialogs.SettingsDialog): праздники, пароль, справочники, база.

import { Fragment, useState } from "react";
import { Modal } from "../common/Modal";
import { requestConfirm, useApp } from "../../state/store";
import { setHolidays } from "../../core/tpCalc";
import { Database } from "../../db/database";
import { createDatabase } from "../../db/persistence";

export function SettingsDialog() {
  const db = useApp((s) => s.db)!;
  const openModal = useApp((s) => s.openModal);
  const closeModal = useApp((s) => s.closeModal);
  const showToast = useApp((s) => s.showToast);
  const version = useApp((s) => s.version);

  const [holidays, setHolidaysText] = useState(db.getSetting("holidays", "") ?? "");
  const [pwOld, setPwOld] = useState("");
  const [pwNew, setPwNew] = useState("");
  const [pwError, setPwError] = useState("");
  void version;

  const saveHolidays = () => {
    const text = holidays.trim();
    if (text !== (db.getSetting("holidays", "") ?? "").trim()) {
      db.log("праздники", "настройки", "holidays", db.getSetting("holidays", "") ?? "", text);
    }
    db.setSetting("holidays", text);
    const days = new Set<string>();
    for (const part of text.replace(/;/g, ",").split(",")) {
      const m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(part.trim());
      if (m) days.add(part.trim());
    }
    setHolidays(days);
    showToast("Праздники сохранены");
  };

  const changePassword = async () => {
    setPwError("");
    if (pwNew.length < 4) {
      setPwError("Новый пароль — не короче 4 символов");
      return;
    }
    const okOld = await db.checkPasswordAsync(pwOld);
    if (!okOld) {
      setPwError("Текущий пароль неверен");
      return;
    }
    await db.changePassword(pwNew);
    setPwOld("");
    setPwNew("");
    showToast("Пароль изменён");
  };

  return (
    <Modal title="Настройки" width={640}>
      <div className="form-grid">
        <label>Праздники 🔒</label>
        <input value={holidays} onChange={(e) => setHolidaysText(e.target.value)} placeholder="01.01.2027, 23.02.2027" />
        <span></span>
        <span style={{ fontSize: 11, color: "#888" }}>Даты через запятую (дд.мм.гггг) — снятие не попадает на эти дни.</span>
        <span></span>
        <span>
          <button className="btn small" onClick={saveHolidays}>Сохранить праздники</button>
        </span>
      </div>

      <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "12px 0" }} />

      <div className="form-grid">
        <label>Текущий пароль</label>
        <input type="password" value={pwOld} onChange={(e) => setPwOld(e.target.value)} style={{ width: 180 }} />
        <label>Новый пароль</label>
        <input type="password" value={pwNew} onChange={(e) => setPwNew(e.target.value)} style={{ width: 180 }} />
        <span></span>
        <span>
          <button className="btn small" onClick={changePassword}>Сменить пароль</button>
          {pwError && <span className="preview warn" style={{ marginLeft: 8 }}>{pwError}</span>}
        </span>
      </div>

      <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "12px 0" }} />

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button className="btn" onClick={() => openModal({ kind: "refsEditor", props: { refKind: "марка" } })}>
          Справочник марок 🔒
        </button>
        <button className="btn" onClick={() => openModal({ kind: "refsEditor", props: { refKind: "ответственный" } })}>
          Ответственные 🔒
        </button>
        <button className="btn" onClick={() => openModal({ kind: "refsEditor", props: { refKind: "руководитель" } })}>
          Руководители смен 🔒
        </button>
        <button className="btn" onClick={() => openModal({ kind: "data" })}>
          База данных…
        </button>
        <button className="btn" onClick={closeModal} style={{ marginLeft: "auto" }}>
          Закрыть
        </button>
      </div>
    </Modal>
  );
}

/** Редактор справочника (марки с минимумом отверждения, люди). */
export function RefsEditorDialog() {
  const db = useApp((s) => s.db)!;
  const modal = useApp((s) => s.modal);
  const closeModal = useApp((s) => s.closeModal);
  const showToast = useApp((s) => s.showToast);

  const kind = modal?.props?.refKind as string;
  const [lines, setLines] = useState(() =>
    db
      .refs(kind)
      .map((r) => `${r.name}${r.num != null ? ` | ${r.num}` : ""}`)
      .join("\n"),
  );

  const title =
    kind === "марка" ? "Справочник марок" : kind === "ответственный" ? "Ответственные" : "Руководители смен";

  const save = () => {
    const names: string[] = [];
    const nums: Record<string, number> = {};
    for (const raw of lines.split("\n")) {
      const [namePart, numPart] = raw.split("|").map((x) => x.trim());
      if (!namePart) continue;
      names.push(namePart);
      if (numPart !== undefined && numPart !== "") {
        const n = parseFloat(numPart.replace(",", "."));
        if (!isNaN(n)) nums[namePart] = n;
      }
    }
    db.saveRefs(kind, names, kind === "марка" ? nums : {});
    closeModal();
    showToast(`${title} сохранены`);
  };

  return (
    <Modal
      title={`${title} 🔒`}
      width={420}
      footer={
        <>
          <button className="btn" onClick={closeModal}>Отмена</button>
          <button className="btn primary" onClick={save}>Сохранить</button>
        </>
      }
    >
      {kind === "марка" && (
        <div style={{ fontSize: 11, color: "#888", marginBottom: 6 }}>
          Каждая строка: «название | минимум отверждения, ч». Одна строка — одна марка.
        </div>
      )}
      <textarea value={lines} onChange={(e) => setLines(e.target.value)} rows={12} style={{ width: "100%", resize: "vertical" }} />
    </Modal>
  );
}

/** Скрытые графы («Расширенные параметры»). */
export function ExtraParamsDialog() {
  const db = useApp((s) => s.db)!;
  const modal = useApp((s) => s.modal);
  const refresh = useApp((s) => s.refresh);
  const closeModal = useApp((s) => s.closeModal);
  const showToast = useApp((s) => s.showToast);

  const itemId = modal?.props?.itemId as number;
  const it = db.item(itemId);
  const [toAll, setToAll] = useState(false);
  const [values, setValues] = useState<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    if (!it) return out;
    for (const f of db.fields(it.type_id)) {
      if ((f.grp || "сборка") === "доп") out[f.name] = db.values(itemId)[f.name] ?? "";
    }
    return out;
  });

  if (!it) return null;
  const fields = db.fields(it.type_id).filter((f) => (f.grp || "сборка") === "доп");

  const save = () => {
    const ids = toAll ? db.itemsByBatch(it.batch_id).map((x) => x.id) : [itemId];
    for (const id of ids) {
      for (const [name, value] of Object.entries(values)) {
        db.setValue(id, name, value, false);
      }
    }
    db.commit();
    closeModal();
    refresh();
    showToast(`Расширенные параметры: ${ids.length} шт.`);
  };

  return (
    <Modal
      title={`Расширенные параметры — ${it.number}`}
      width={420}
      footer={
        <>
          <button className="btn" onClick={closeModal}>Отмена</button>
          <button className="btn primary" onClick={save}>Сохранить</button>
        </>
      }
    >
      <div className="form-grid">
        {fields.map((f) => (
          <Fragment key={f.id}>
            <label>{f.name}{f.unit ? `, ${f.unit}` : ""}</label>
            <input
              value={values[f.name] ?? ""}
              onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))}
            />
          </Fragment>
        ))}
      </div>
      <label style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 10 }}>
        <input type="checkbox" checked={toAll} onChange={(e) => setToAll(e.target.checked)} />
        применить ко всей партии
      </label>
    </Modal>
  );
}

/** База данных: скачать / загрузить / начать заново. */
export function DataDialog() {
  const db = useApp((s) => s.db)!;
  const setDb = useApp((s) => s.setDb);
  const closeModal = useApp((s) => s.closeModal);
  const showToast = useApp((s) => s.showToast);

  const download = () => {
    const blob = new Blob([db.snapshot()], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const stamp = new Date();
    const name = `item_reg_${stamp.getFullYear()}-${String(stamp.getMonth() + 1).padStart(2, "0")}-${String(stamp.getDate()).padStart(2, "0")}.json`;
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    showToast("Резервная копия скачана");
  };

  const upload = (file: File) => {
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const tables = JSON.parse(String(reader.result));
        if (!tables || !Array.isArray(tables.item)) throw new Error("bad");
        setDb(new Database(tables));
        closeModal();
        showToast("База загружена из файла");
      } catch {
        showToast("Файл не распознан");
      }
    };
    reader.readAsText(file);
  };

  const reset = async (withSeed: boolean) => {
    const fresh = await createDatabase(withSeed);
    setDb(fresh);
    closeModal();
    showToast(withSeed ? "База пересоздана с демо-данными" : "База очищена");
  };

  return (
    <Modal title="База данных" width={460}>
      <p style={{ marginTop: 0 }}>
        В веб-версии база хранится в браузере (localStorage) и сохраняется автоматически.
        Синхронизацию с Google Диском заменяют резервные копии:
      </p>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button className="btn primary" onClick={download}>⬇ Скачать копию (.json)</button>
        <label className="btn" style={{ cursor: "pointer" }}>
          ⬆ Загрузить копию
          <input
            type="file"
            accept=".json"
            style={{ display: "none" }}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) upload(f);
            }}
          />
        </label>
      </div>
      <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "12px 0" }} />
      <div style={{ display: "flex", gap: 8 }}>
        <button
          className="btn"
          onClick={async () => {
            if (await requestConfirm({ title: "Новая база", message: "Заменить базу демо-данными из оригинала (231 изделие)?", danger: true })) {
              reset(true);
            }
          }}
        >
          Начать с демо-данными
        </button>
        <button
          className="btn danger"
          onClick={async () => {
            if (await requestConfirm({ title: "Очистка", message: "Полностью очистить базу? Это действие необратимо.", danger: true })) {
              reset(false);
            }
          }}
        >
          Очистить базу
        </button>
      </div>
    </Modal>
  );
}
