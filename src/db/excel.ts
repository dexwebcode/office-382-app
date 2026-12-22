// Импорт книги «Лаборатория учет» и экспорт обратно в Excel.
// Порт excel_io.py (используется SheetJS вместо openpyxl).

import * as XLSX from "xlsx";
import type { Database } from "./database";
import { CALC_FIELDS } from "../core/consts";
import { addHours, fmtDt, parseDt } from "../core/datetime";

const SKIP_HEADERS = new Set(["Дата последнего изменения"]);
const RENAME: Record<string, string> = { Отвественный: "Ответственный" };

// тема Office: 9 - зелёный, 4 - синий, 5 - оранжевый, 2 - светло-серый
const THEME_STATUS: Record<number, string> = {
  9: "Успешно отработал",
  4: "Идёт на Лунь",
  8: "Идёт на Лунь",
  5: "Тест",
  2: "Брак",
  6: "Брак",
};

const ITEM_RE = /^(.*?)(?:\.(\d+))?$/;
const CHILD_RE = /(ЛН)(\d{6,8})\.(\d{2})/g;

function statusFromCell(cell: XLSX.CellObject): string {
  const fill = cell.s as unknown as
    | { patternType?: string; fgColor?: { theme?: number; tint?: number; rgb?: string | number } }
    | undefined;
  if (!fill || fill.patternType !== "solid") return "В наличии";
  const color = fill.fgColor;
  if (color && typeof color.theme === "number") {
    if (color.theme === 0) return typeof color.tint === "number" && color.tint < -0.05 ? "Брак" : "В наличии";
    return THEME_STATUS[color.theme] ?? "В наличии";
  }
  const rgb = (color && color.rgb !== undefined && color.rgb !== null ? String(color.rgb) : "").toUpperCase().slice(-6);
  if (!rgb || rgb === "FFFFFF") return "В наличии";
  const r = parseInt(rgb.slice(0, 2), 16);
  const g = parseInt(rgb.slice(2, 4), 16);
  const b = parseInt(rgb.slice(4, 6), 16);
  if (Math.abs(r - g) < 12 && Math.abs(g - b) < 12) return "Брак";
  if (g > r && g > b) return "Успешно отработал";
  if (b > r) return "Идёт на Лунь";
  return "Тест";
}

function guessType(name: string, values: unknown[]): string {
  const vals = values.filter((v) => v !== null && v !== undefined && v !== "" && v !== "НД");
  if (!vals.length) {
    const low = name.toLowerCase();
    if (low.startsWith("начало") || low.startsWith("конец")) return "дата-время";
    if (low.startsWith("дата")) return "дата";
    if (["масса", "%", "час", "температур"].some((k) => low.includes(k))) return "число";
    return "текст";
  }
  const nDt = vals.filter((v) => v instanceof Date).length;
  const nNum = vals.filter((v) => typeof v === "number").length;
  if (nDt >= 0.6 * vals.length) {
    const withTime = vals.some((v) => v instanceof Date && (v.getHours() || v.getMinutes()));
    return withTime ? "дата-время" : "дата";
  }
  if (nNum >= 0.6 * vals.length) return "число";
  return "текст";
}

function cellText(value: unknown, dataType: string, mass = false): string {
  if (value === null || value === undefined) return "";
  if (value instanceof Date) {
    return fmtDt(value, dataType === "дата-время");
  }
  if (typeof value === "number") {
    if (value < 0 && mass) return "0";
    return String(Math.round(value * 1e6) / 1e6);
  }
  return String(value).trim();
}

export interface ImportReport {
  byType: Record<string, number>;
  linked: number;
}

export function importWorkbook(db: Database, arrayBuffer: ArrayBuffer, log: (s: string) => void): ImportReport {
  const wb = XLSX.read(arrayBuffer, { type: "array", cellStyles: true });
  const report: ImportReport = { byType: {}, linked: 0 };
  const notesForSplit: Array<[number, string]> = [];

  for (const sheetName of wb.SheetNames) {
    const ws = wb.Sheets[sheetName];
    if (!ws || !ws["!ref"]) continue;
    const m = /^\s*(.*?)\s*\((.+)\)/.exec(sheetName);
    const typeName = m ? m[1] : sheetName;
    const prefix = m ? m[2] : sheetName.slice(0, 3);
    const range = XLSX.utils.decode_range(ws["!ref"]);

    const header: Array<[number, string]> = [];
    for (let c = range.s.c; c <= range.e.c; c++) {
      const cell = ws[XLSX.utils.encode_cell({ r: range.s.r, c })];
      const name = cell && cell.v !== null && cell.v !== undefined ? String(cell.v).trim() : "";
      if (!name || SKIP_HEADERS.has(name)) break;
      header.push([c, RENAME[name] ?? name]);
    }
    if (!header.length) continue;

    const rows: XLSX.CellObject[][] = [];
    for (let r = range.s.r + 1; r <= range.e.r; r++) {
      const first = ws[XLSX.utils.encode_cell({ r, c: range.s.c })];
      if (first === undefined || first.v === null || first.v === undefined || !String(first.v).trim())
        continue;
      rows.push(
        Array.from({ length: range.e.c + 1 }, (_, c) => {
          const cell = ws[XLSX.utils.encode_cell({ r, c })];
          return cell ?? { t: "z", v: undefined };
        }),
      );
    }

    const fields = header.slice(1).map(([col, name]) => {
      const dtype = guessType(
        name,
        rows.map((row) => (col < row.length ? row[col].v : undefined)),
      );
      const calc = Object.entries(CALC_FIELDS).find(([, v]) => v === name)?.[0] ?? "";
      const onTile = name === "Масса топлива" || name === "Конец отверждения";
      return { name, data_type: dtype, calc, on_tile: onTile };
    });

    const existing = db.typeByName(typeName);
    const typeId = db.saveType(
      typeName,
      prefix,
      8,
      140,
      150,
      fields,
      existing ? existing.nominal_mass : null,
      existing ? existing.id : null,
      existing?.split_into ?? "",
      existing?.part_labels ?? "",
    );
    const tdef = db.typeRow(typeId)!;
    const dtypes = new Map(fields.map((f) => [f.name, f.data_type]));

    let nNew = 0;
    for (const row of rows) {
      const number = String(row[0].v ?? "").trim();
      if (!number || db.itemByNumber(number)) continue;
      const batchNo = ITEM_RE.exec(number)?.[1] ?? number;
      const values: Record<string, string> = {};
      for (const [col, name] of header.slice(1)) {
        values[name] = cellText(col < row.length ? row[col].v : undefined, dtypes.get(name) ?? "текст", name.toLowerCase().includes("масс"));
      }
      let batch = db.batchByNumber(batchNo);
      if (!batch) {
        const cure = parseDt(values["Начало отверждения"]);
        const pour = parseDt(values["Дата заливки"]);
        const tpStart = cure ? addHours(cure, -(tdef.tp_hours ?? 8)) : pour;
        const note = values["Примечание"] ?? "";
        const mr = /НЕВА-[\d.]+\d/.exec(note);
        const newId = db.insertBatch(typeId, batchNo, fmtDt(tpStart, true), mr ? mr[0] : "");
        batch = db.batch(newId);
      }
      const itemId = db.addItem(batch!.id, number, statusFromCell(row[0]), null, values, false);
      nNew += 1;
      if (values["Примечание"]?.includes("ЛН")) {
        notesForSplit.push([itemId, values["Примечание"]]);
      }
    }
    db.commit();
    report.byType[typeName] = nNew;
    log(`${sheetName}: ${fields.length} колонок, новых изделий ${nNew}`);
  }

  // связи деления из примечаний
  let linked = 0;
  for (const [parentId, note] of notesForSplit) {
    for (const mch of note.matchAll(CHILD_RE)) {
      let [, prefix, digits, idx] = mch as unknown as [unknown, string, string, string];
      if (digits.length === 6) digits = digits.slice(0, 4) + "20" + digits.slice(4);
      const child = db.itemByNumber(`${prefix}${digits}.${idx}`);
      if (child) {
        db.setParent(child.id, parentId);
        linked += 1;
      }
    }
  }
  db.commit();
  report.linked = linked;
  log(`Связей деления найдено: ${linked}`);
  return report;
}

export function exportWorkbook(db: Database): Uint8Array {
  const wb = XLSX.utils.book_new();
  for (const t of db.types()) {
    const fields = db.fields(t.id);
    const header = ["№", "Партия", "Статус", ...fields.map((f) => f.name), "Родитель"];
    const aoa: Array<Array<string | number>> = [header];
    const rows: XLSX.CellObject[][] = [header.map((h) => ({ t: "s", v: h }))];
    for (const it of db.items(t.id)) {
      const vals = db.values(it.id);
      const parent = it.parent_id ? db.item(it.parent_id) : undefined;
      const batch = db.batch(it.batch_id);
      aoa.push([
        it.number,
        batch?.number ?? "",
        it.status,
        ...fields.map((f) => vals[f.name] ?? ""),
        parent?.number ?? "",
      ]);
      const color = db.statusColor(it.status).replace("#", "").toUpperCase();
      rows.push(
        aoa[aoa.length - 1].map((v) => ({
          t: "s" as const,
          v: String(v),
          s: color !== "FFFFFF" ? { patternType: "solid", fgColor: { rgb: color } } : undefined,
        })),
      );
    }
    const ws = XLSX.utils.aoa_to_sheet(aoa);
    // переносим заливку поверх
    rows.forEach((rowCells, r) =>
      rowCells.forEach((cell, c) => {
        if (cell.s) ws[XLSX.utils.encode_cell({ r, c })].s = cell.s;
      }),
    );
    ws["!cols"] = header.map(() => ({ wch: 16 }));
    XLSX.utils.book_append_sheet(wb, ws, `${t.name} (${t.prefix})`.slice(0, 31));
  }
  return new Uint8Array(XLSX.write(wb, { type: "array", bookType: "xlsx" }));
}

export function downloadWorkbook(db: Database, filename = "Лаборатория_учёт.xlsx") {
  const data = exportWorkbook(db);
  const blob = new Blob([data], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
