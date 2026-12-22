// Тулбар (порт main.py _toolbar) и переключатель проектов.

import { useRef } from "react";
import { ALL, useApp } from "../services/state/store";
import { commands, selectedIds } from "../state/commands";

export function Toolbar() {
  const db = useApp((s) => s.db);
  const version = useApp((s) => s.version);
  const selectedItemId = useApp((s) => s.selectedItemId);
  const search = useApp((s) => s.search);
  const statusFilter = useApp((s) => s.statusFilter);
  const setSearch = useApp((s) => s.setSearch);
  const setStatusFilter = useApp((s) => s.setStatusFilter);
  const fileRef = useRef<HTMLInputElement>(null);
  void version;

  const canSplit =
    selectedItemId !== null &&
    db !== null &&
    (db.item(selectedItemId) ? db.splitTargets(db.item(selectedItemId)!.type_id).length > 0 : false);

  return (
    <div className="toolbar">
      <button className="btn" onClick={commands.newBatch} title="Новая партия (без пароля)">
        ＋ Партия
      </button>
      <button className="btn" onClick={commands.deleteSelected} disabled={!selectedIds().length}>
        ✕ Удалить 🔒
      </button>
      <button className="btn" onClick={commands.split} disabled={!canSplit}>
        ⑂ Разделить
      </button>
      <button className="btn" onClick={commands.toggleInWork} disabled={!selectedIds().length}>
        ⚒ В работе
      </button>
      <button className="btn" onClick={commands.fullTable}>
        ▦ Полная таблица 🔒
      </button>
      <button className="btn" onClick={commands.types}>
        Типы 🔒
      </button>
      <button className="btn" onClick={() => fileRef.current?.click()}>
        Импорт Excel
      </button>
      <input
        ref={fileRef}
        type="file"
        accept=".xlsx,.xls"
        style={{ display: "none" }}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) commands.importExcel(f);
          e.target.value = "";
        }}
      />
      <button className="btn" onClick={commands.exportExcel}>
        Экспорт Excel
      </button>
      <button className="btn" onClick={commands.data} title="База: резервные копии (замена синхронизации с Диском)">
        ⟳ База
      </button>
      <button className="btn" onClick={commands.settings}>
        ⚙ Настройки
      </button>
      <div className="spacer" />
      <input
        type="text"
        placeholder="Поиск по номеру"
        style={{ width: 160 }}
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      <select
        style={{ width: 160 }}
        value={statusFilter}
        onChange={(e) => setStatusFilter(e.target.value)}
      >
        {[ALL, ...(db?.statuses().map((s) => s.name) ?? [])].map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
      <button className="btn" onClick={commands.info} disabled={selectedItemId === null} title="Карточка выбранного изделия">
        ?
      </button>
    </div>
  );
}

export function ProjectSwitcher() {
  const db = useApp((s) => s.db);
  const currentTypeId = useApp((s) => s.currentTypeId);
  const setCurrentType = useApp((s) => s.setCurrentType);
  const version = useApp((s) => s.version);
  void version;

  const types = db?.types() ?? [];
  return (
    <div className="project-bar">
      <span className="label">Проект:</span>
      <div className="projects">
        {types.map((t) => (
          <button
            key={t.id}
            className={`project-btn${t.id === currentTypeId ? " active" : ""}`}
            onClick={() => setCurrentType(t.id)}
          >
            {t.name}
          </button>
        ))}
        {types.length === 0 && <span style={{ color: "#888" }}>Нет типов — создайте в «Типы 🔒»</span>}
      </div>
    </div>
  );
}
