// Слой данных: «база» в памяти + сохранение в localStorage.
// Порт db.py: схема (таблицы как массивы строк), все запросы, пароль, журнал.

import {
  CALC_FIELDS,
  DEFAULT_RECIPES,
  DEFAULT_STATUSES,
  DEFAULT_TEMPERATURE,
  FIELD_TYPES,
  GROUPS,
  GROUP_TITLES,
  NOMINAL_MASS,
} from "../core/consts";
import { nowIso } from "../core/datetime";
import type {
  AnyRow,
  AuditLogRow,
  BatchRow,
  FieldSpec,
  ItemRow,
  ItemTypeRow,
  ItemValues,
  RefRow,
  SettingRow,
  StatusRow,
  Tables,
  TableName,
  TypeFieldRow,
} from "../core/types";

export { GROUPS, GROUP_TITLES, FIELD_TYPES, CALC_FIELDS };

let uidCounter = 0;
function newUid(): string {
  uidCounter += 1;
  return `${Date.now().toString(36)}${uidCounter.toString(36)}${Math.random()
    .toString(36)
    .slice(2, 10)}`;
}

/** sha256 hex строки (пароль хранится только хэшем, как в db.py). */
export async function sha256Hex(text: string): Promise<string> {
  const data = new TextEncoder().encode(text);
  const buf = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(buf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export function emptyTables(): Tables {
  return {
    item_type: [],
    type_field: [],
    ref: [],
    batch: [],
    item: [],
    item_value: [],
    status: [],
    settings: [],
    audit_log: [],
  };
}

const SYNC_TABLES: TableName[] = [
  "status",
  "ref",
  "item_type",
  "type_field",
  "batch",
  "item",
  "item_value",
  "audit_log",
];

export interface SplitOption {
  type: ItemTypeRow;
  reason: string;
}

/** Дерево потомков: [изделие, его потомки]. */
export type ItemTree = Array<[ItemRow, ItemTree]>;

export type ChangeListener = () => void;

export class Database {
  tables: Tables;
  private listeners = new Set<ChangeListener>();
  private lastId: Record<TableName, number> = {
    item_type: 0,
    type_field: 0,
    ref: 0,
    batch: 0,
    item: 0,
    item_value: 0,
    status: 0,
    settings: 0,
    audit_log: 0,
  };
  me = "web";

  constructor(tables: Tables) {
    this.tables = tables;
    for (const t of Object.keys(tables) as TableName[]) {
      for (const row of tables[t] as Array<{ id?: number }>) {
        this.lastId[t] = Math.max(this.lastId[t], row.id ?? 0);
      }
    }
  }

  subscribe(fn: ChangeListener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  /** Все изменения проходят через commit — вызывает подписчиков (перерисовка UI). */
  commit(): void {
    for (const fn of this.listeners) fn();
  }

  // ------------------------------------------------------------ служебное
  rows<T>(table: TableName): T[] {
    return this.tables[table] as unknown as T[];
  }

  insert(table: TableName, cols: Record<string, unknown>): number {
    this.lastId[table] += 1;
    const id = this.lastId[table];
    const row: AnyRow = {
      id,
      uid: newUid(),
      updated_at: nowIso(true),
      updated_by: this.me,
      deleted: 0,
      ...cols,
    } as AnyRow;
    this.tables[table].push(row);
    return id;
  }

  private update(table: TableName, where: (r: AnyRow) => boolean, cols: Record<string, unknown>) {
    for (const r of this.tables[table]) {
      if (where(r)) {
        Object.assign(r, { updated_at: nowIso(true), updated_by: this.me, ...cols });
      }
    }
  }

  private updateById(table: TableName, id: number, cols: Record<string, unknown>) {
    this.update(table, (r) => (r as { id?: number }).id === id, cols);
  }

  log(action: string, target: string, field = "", old = "", newValue = "") {
    this.insert("audit_log", {
      ts: nowIso(),
      action,
      target,
      field,
      old: String(old),
      new: String(newValue),
    });
  }

  getSetting(key: string, def: string | null = null): string | null {
    const r = this.rows<SettingRow>("settings").find((s) => s.key === key);
    return r ? r.value : def;
  }

  setSetting(key: string, value: string, commit = true) {
    const r = this.rows<SettingRow>("settings").find((s) => s.key === key);
    if (r) r.value = value;
    else this.insert("settings", { key, value });
    if (commit) this.commit();
  }

  checkPassword(password: string, hash: string): boolean {
    // hash передаётся из хранилища, чтобы не ждать async внутри логики
    return password === hash; // сравнивается с результатом sha256Hex("registry:"+password)
  }

  async passwordHash(password: string): Promise<string> {
    return sha256Hex("registry:" + password);
  }

  async checkPasswordAsync(password: string): Promise<boolean> {
    const hash = await sha256Hex("registry:" + password);
    return hash === (this.getSetting("password") ?? "");
  }

  async changePassword(newPassword: string) {
    this.setSetting("password", await sha256Hex("registry:" + newPassword), false);
    this.log("смена пароля", "");
    this.commit();
  }

  // --------------------------------------------------------------- статусы
  statuses(): StatusRow[] {
    return this.rows<StatusRow>("status")
      .filter((s) => !s.deleted)
      .sort((a, b) => a.ord - b.ord);
  }

  statusColor(name: string): string {
    const r = this.rows<StatusRow>("status").find((s) => s.name === name && !s.deleted);
    return r ? r.color : "#FFFFFF";
  }

  // -------------------------------------------------------------- справочники
  refs(kind: string): RefRow[] {
    return this.rows<RefRow>("ref")
      .filter((r) => r.kind === kind && !r.deleted)
      .sort((a, b) => a.ord - b.ord || a.name.localeCompare(b.name));
  }

  refNames(kind: string): string[] {
    return this.refs(kind).map((r) => r.name);
  }

  saveRefs(kind: string, names: string[], nums: Record<string, number> = {}) {
    const current = new Map(this.refs(kind).map((r) => [r.name, r]));
    names.forEach((raw, i) => {
      const name = raw.trim();
      if (!name) return;
      const num = nums[name];
      const row = current.get(name);
      if (row) {
        if (row.ord !== i || (num !== undefined && row.num !== num)) {
          this.updateById("ref", row.id, num === undefined ? { ord: i } : { ord: i, num });
        }
      } else {
        const old = this.rows<RefRow>("ref").find((r) => r.kind === kind && r.name === name);
        if (old) this.updateById("ref", old.id, { deleted: 0, ord: i, num });
        else this.insert("ref", { kind, name, ord: i, num: num ?? null });
      }
    });
    const keep = new Set(names.map((n) => n.trim()).filter(Boolean));
    for (const [name, r] of current) {
      if (!keep.has(name)) this.updateById("ref", r.id, { deleted: 1 });
    }
    this.log("справочник", kind, "", "", keep.size ? Array.from(keep).join(", ") : "");
    this.commit();
  }

  // ------------------------------------------------------------------ типы
  types(): ItemTypeRow[] {
    return this.rows<ItemTypeRow>("item_type")
      .filter((t) => !t.deleted)
      .sort((a, b) => a.id - b.id);
  }

  typeRow(typeId: number): ItemTypeRow | undefined {
    return this.rows<ItemTypeRow>("item_type").find((t) => t.id === typeId && !t.deleted);
  }

  typeByName(name: string): ItemTypeRow | undefined {
    return this.rows<ItemTypeRow>("item_type").find((t) => t.name === name && !t.deleted);
  }

  fields(typeId: number): TypeFieldRow[] {
    return this.rows<TypeFieldRow>("type_field")
      .filter((f) => f.type_id === typeId && !f.deleted)
      .sort((a, b) => a.ord - b.ord);
  }

  field(typeId: number, name: string): TypeFieldRow | undefined {
    return this.rows<TypeFieldRow>("type_field").find(
      (f) => f.type_id === typeId && f.name === name && !f.deleted,
    );
  }

  /** Варианты выпадающего списка графы (null — графа не списочная). */
  choices(fieldRow: TypeFieldRow): string[] | null {
    const dt = fieldRow.data_type;
    if (dt === "марка") return this.refNames("марка");
    if (dt === "ответственный") return this.refNames("ответственный");
    if (dt === "руководитель")
      return this.refNames("руководитель").length
        ? this.refNames("руководитель")
        : this.refNames("ответственный");
    if (dt === "список" && fieldRow.choices) {
      return fieldRow.choices
        .split(";")
        .map((c) => c.trim())
        .filter(Boolean);
    }
    return null;
  }

  saveType(
    name: string,
    prefix: string,
    tpHours: number,
    cureMin: number,
    cureMax: number,
    fields: FieldSpec[],
    nominalMass: number | null = null,
    typeId: number | null = null,
    splitInto = "",
    partLabels = "",
  ): number {
    let spec = fields;
    if (partLabels && !spec.some((f) => f.name === "Позиция")) {
      spec = [
        { name: "Позиция", data_type: "список", choices: partLabels, grp: "до" },
        ...spec,
      ];
    }
    if (typeId === null) {
      typeId = this.insert("item_type", {
        name,
        prefix,
        tp_hours: tpHours,
        cure_min: cureMin,
        cure_max: cureMax,
        nominal_mass: nominalMass,
        split_into: splitInto,
        part_labels: partLabels,
      });
      this.log("новый тип", name);
    } else {
      this.updateById("item_type", typeId, {
        name,
        prefix,
        tp_hours: tpHours,
        cure_min: cureMin,
        cure_max: cureMax,
        nominal_mass: nominalMass,
        split_into: splitInto,
        part_labels: partLabels,
      });
      this.log("правка типа", name);
    }
    const existing = new Map(
      this.rows<TypeFieldRow>("type_field")
        .filter((f) => f.type_id === typeId)
        .map((f) => [f.name, f]),
    );
    const keep = new Set<number>();
    spec.forEach((f, order) => {
      const cols = {
        grp: f.grp || guessGroup(f.name),
        data_type: f.data_type || "текст",
        unit: f.unit || "",
        choices: f.choices || "",
        calc: f.calc || "",
        on_tile: f.on_tile ? 1 : 0,
        ord: order,
      };
      const found = existing.get(f.name);
      if (found) {
        this.updateById("type_field", found.id, { ...cols, deleted: 0 });
        keep.add(found.id);
      } else {
        keep.add(this.insert("type_field", { type_id: typeId, name: f.name, ...cols }));
      }
    });
    for (const [fname, f] of existing) {
      if (!keep.has(f.id)) this.updateById("type_field", f.id, { deleted: 1 });
      void fname;
    }
    this.commit();
    return typeId;
  }

  splitTargets(typeId: number): ItemTypeRow[] {
    const t = this.typeRow(typeId);
    if (!t) return [];
    const names = (t.split_into || "")
      .split(",")
      .map((n) => n.trim())
      .filter(Boolean);
    return names.map((n) => this.typeByName(n)).filter((r): r is ItemTypeRow => !!r);
  }

  partLabels(typeId: number): string[] {
    const t = this.typeRow(typeId);
    return (t?.part_labels || "")
      .split(";")
      .map((x) => x.trim())
      .filter(Boolean);
  }

  /** Куда можно разделить изделие: [{тип, причина запрета или ''}]. */
  splitOptions(itemId: number): SplitOption[] {
    const it = this.item(itemId);
    if (!it) return [];
    const kids = this.children(itemId);
    let common = "";
    if (it.status === "Разделено" || kids.length) {
      common = "уже разделено" + (kids.length ? ` на ${kids.length} шт.` : "");
    } else if (["План", "В работе", "Отверждение"].includes(it.status)) {
      common = "ещё не отверждено";
    } else if (
      ["Брак", "Авария", "Утилизирован", "Отгружено", "ЛИ — успешно", "Стенд — успешно"].includes(
        it.status,
      )
    ) {
      common = `изделие выбыло (${it.status})`;
    }
    return this.splitTargets(it.type_id).map((t) => {
      let why = common;
      if (!why && t.id === it.type_id && it.parent_id) {
        why = "уже часть деления - на тот же тип не делится";
      }
      return { type: t, reason: why };
    });
  }

  // --------------------------------------------------------------- партии
  batches(typeId?: number): BatchRow[] {
    return this.rows<BatchRow>("batch")
      .filter((b) => !b.deleted && (typeId === undefined || b.type_id === typeId))
      .sort((a, b) => a.id - b.id);
  }

  batch(batchId: number): BatchRow | undefined {
    return this.rows<BatchRow>("batch").find((b) => b.id === batchId && !b.deleted);
  }

  batchByNumber(number: string): BatchRow | undefined {
    return this.rows<BatchRow>("batch").find((b) => b.number === number && !b.deleted);
  }

  insertBatch(
    typeId: number,
    number: string,
    tpStart: string,
    recipe = "",
    notes = "",
    cureHours: number | null = null,
  ): number {
    const id = this.insert("batch", {
      type_id: typeId,
      number,
      tp_start: tpStart,
      recipe,
      notes,
      cure_hours: cureHours,
    });
    this.log("новая партия", number);
    return id;
  }

  createBatch(
    typeId: number,
    number: string,
    tpStart: string,
    recipe = "",
    notes = "",
    nItems = 1,
    values: ItemValues = {},
    cureHours: number | null = null,
    status = "План",
  ): { batchId: number; ids: number[] } {
    const batchId = this.insertBatch(typeId, number, tpStart, recipe, notes, cureHours);
    const ids = Array.from({ length: nItems }, () =>
      this.addItem(batchId, null, status, null, values, false),
    );
    this.commit();
    return { batchId, ids };
  }

  updateBatch(batchId: number, kw: Partial<BatchRow>) {
    const old = this.batch(batchId);
    this.updateById("batch", batchId, kw);
    if (old) {
      for (const [key, value] of Object.entries(kw)) {
        if (key !== "id") this.log("правка партии", old.number, key, String(old[key as keyof BatchRow] ?? ""), String(value ?? ""));
      }
    }
    this.commit();
  }

  /** Перенос (запланированной) партии на другую дату. */
  moveBatch(batchId: number, newNumber: string, newTpStart: string, newPourDate = ""): number {
    const src = this.batch(batchId);
    if (!src) return batchId;
    const target = this.batchByNumber(newNumber);
    const items = this.itemsByBatch(batchId);
    let destId = batchId;
    if (target && target.id !== batchId) {
      const taken = new Set(
        this.rows<ItemRow>("item")
          .filter((i) => i.batch_id === target.id)
          .map((i) => i.number),
      );
      for (const it of items) {
        let n = 1;
        while (taken.has(`${newNumber}.${String(n).padStart(2, "0")}`)) n += 1;
        const num = `${newNumber}.${String(n).padStart(2, "0")}`;
        taken.add(num);
        this.updateById("item", it.id, { batch_id: target.id, number: num });
      }
      this.updateById("batch", batchId, { deleted: 1 });
      destId = target.id;
    } else {
      this.updateById("batch", batchId, { number: newNumber, tp_start: newTpStart });
      for (const it of items) {
        const suffix = it.number.includes(".") ? it.number.split(".").pop()! : "01";
        this.updateById("item", it.id, { number: `${newNumber}.${suffix}` });
      }
      destId = batchId;
    }
    if (newPourDate) {
      for (const it of this.itemsByBatch(destId)) {
        this.setValue(it.id, "Дата заливки", newPourDate, false, false);
      }
    }
    this.log("перенос партии", src.number, "tp_start", src.tp_start, newTpStart);
    this.commit();
    return destId;
  }

  renameBatch(batchId: number, newNumberRaw: string): boolean {
    const newNumber = newNumberRaw.trim();
    const src = this.batch(batchId);
    if (!src) return false;
    if (!newNumber || newNumber === src.number) return false;
    if (this.batchByNumber(newNumber)) throw new Error(`Партия ${newNumber} уже есть`);
    const old = src.number;
    const items = this.itemsByBatch(batchId);
    for (const it of items) {
      const tail = it.number.startsWith(old) ? it.number.slice(old.length) : "." + it.number;
      if (this.itemByNumber(newNumber + tail)) {
        throw new Error(`Изделие ${newNumber + tail} уже есть`);
      }
    }
    this.updateById("batch", batchId, { number: newNumber });
    for (const it of items) {
      const tail = it.number.startsWith(old) ? it.number.slice(old.length) : "." + it.number;
      this.updateById("item", it.id, { number: newNumber + tail });
    }
    this.log("переименование партии", old, "number", old, newNumber);
    this.commit();
    return true;
  }

  renameItem(itemId: number, newNumberRaw: string): boolean {
    const newNumber = newNumberRaw.trim();
    const it = this.item(itemId);
    if (!it) return false;
    if (!newNumber || newNumber === it.number) return false;
    if (this.itemByNumber(newNumber)) throw new Error(`Изделие ${newNumber} уже есть`);
    this.updateById("item", itemId, { number: newNumber });
    this.log("переименование изделия", it.number, "number", it.number, newNumber);
    this.commit();
    return true;
  }

  // -------------------------------------------------------------- изделия
  items(typeId?: number, batchId?: number): ItemRow[] {
    return this.rows<ItemRow>("item")
      .filter(
        (i) =>
          !i.deleted &&
          (typeId === undefined || i.type_id === typeId) &&
          (batchId === undefined || i.batch_id === batchId),
      )
      .sort((a, b) => a.number.localeCompare(b.number));
  }

  itemsByBatch(batchId: number): ItemRow[] {
    return this.items(undefined, batchId);
  }

  item(itemId: number): ItemRow | undefined {
    return this.rows<ItemRow>("item").find((i) => i.id === itemId && !i.deleted);
  }

  itemByNumber(number: string): ItemRow | undefined {
    return this.rows<ItemRow>("item").find((i) => i.number === number && !i.deleted);
  }

  children(itemId: number): ItemRow[] {
    return this.rows<ItemRow>("item")
      .filter((i) => i.parent_id === itemId && !i.deleted)
      .sort((a, b) => a.number.localeCompare(b.number));
  }

  addItem(
    batchId: number,
    number: string | null = null,
    status = "В наличии",
    parentId: number | null = null,
    values: ItemValues = {},
    commit = true,
  ): number {
    const batch = this.batch(batchId);
    if (!batch) throw new Error("Партия не найдена");
    if (number === null) {
      const taken = new Set(
        this.rows<ItemRow>("item")
          .filter((i) => i.batch_id === batchId)
          .map((i) => i.number),
      );
      let n = 1;
      while (taken.has(`${batch.number}.${String(n).padStart(2, "0")}`)) n += 1;
      number = `${batch.number}.${String(n).padStart(2, "0")}`;
    }
    const id = this.insert("item", {
      batch_id: batchId,
      type_id: batch.type_id,
      number,
      status,
      in_work: 0,
      parent_id: parentId,
      created: nowIso(),
      tp_start: "",
      cure_start: "",
      cure_end: "",
    });
    const vals: ItemValues = { ...values };
    if (!vals["Температура"]) vals["Температура"] = DEFAULT_TEMPERATURE;
    if (batch.recipe && !vals["Марка"]) vals["Марка"] = batch.recipe;
    for (const [name, value] of Object.entries(vals)) {
      this.setValue(id, name, value, false, false);
    }
    this.log("новое изделие", number);
    if (commit) this.commit();
    return id;
  }

  deleteItem(itemId: number) {
    const it = this.item(itemId);
    if (!it) return;
    for (const child of this.children(itemId)) {
      this.updateById("item", child.id, { parent_id: null });
    }
    this.updateById("item", itemId, { deleted: 1 });
    this.log("удаление изделия", it.number);
    if (!this.itemsByBatch(it.batch_id).length) {
      this.updateById("batch", it.batch_id, { deleted: 1 });
    }
    this.commit();
  }

  setStatus(itemId: number, status: string) {
    const it = this.item(itemId);
    if (!it) return;
    this.updateById("item", itemId, { status });
    this.log("статус", it.number, "status", it.status, status);
    this.commit();
  }

  setStageTimes(itemId: number, times: Partial<Pick<ItemRow, "tp_start" | "cure_start" | "cure_end">>) {
    this.updateById("item", itemId, times);
    this.commit();
  }

  setInWork(itemId: number, flag: boolean) {
    this.updateById("item", itemId, { in_work: flag ? 1 : 0 });
    this.commit();
  }

  setParent(itemId: number, parentId: number | null) {
    this.updateById("item", itemId, { parent_id: parentId });
  }

  /** {имя колонки: значение} для изделия. */
  values(itemId: number): ItemValues {
    const it = this.item(itemId);
    const out: ItemValues = {};
    if (!it) return out;
    const fieldNames = new Map(
      this.rows<TypeFieldRow>("type_field")
        .filter((f) => f.type_id === it.type_id && !f.deleted)
        .map((f) => [f.id, f.name]),
    );
    for (const v of this.rows<{ id: number; item_id: number; field_id: number; value: string; deleted: number }>("item_value")) {
      if (v.item_id === itemId && !v.deleted && fieldNames.has(v.field_id)) {
        out[fieldNames.get(v.field_id)!] = v.value;
      }
    }
    return out;
  }

  setValue(itemId: number, fieldName: string, value: string | null, commit = true, doLog = true) {
    const it = this.item(itemId);
    if (!it) return;
    const field = this.field(it.type_id, fieldName);
    if (!field) return;
    const old = this.rows<{ id: number; item_id: number; field_id: number; value: string; deleted: number }>("item_value").find(
      (v) => v.item_id === itemId && v.field_id === field.id && !v.deleted,
    );
    const str = value === null || value === undefined ? "" : String(value);
    if (!old) {
      this.insert("item_value", { item_id: itemId, field_id: field.id, value: str });
    } else if (old.value !== str) {
      this.updateById("item_value", old.id, { value: str });
    } else {
      return;
    }
    if (doLog) this.log("значение", it.number, fieldName, old ? old.value : "", str);
    if (commit) this.commit();
  }

  // ---------------------------------------------------------------- деление
  splitItem(
    itemId: number,
    childTypeId: number,
    childBatchNumber: string | null = null,
    nChildren = 2,
    inherit = ["Дата заливки", "Марка"],
    splitDate: string | null = null,
  ): number[] {
    const parent = this.item(itemId);
    if (!parent) return [];
    const parentBatch = this.batch(parent.batch_id)!;
    const values: ItemValues = {};
    for (const [k, v] of Object.entries(this.values(itemId))) {
      if (inherit.includes(k) && v) values[k] = v;
    }
    if (!values["Дата заливки"] && parent.parent_id) {
      const pv = this.values(parent.parent_id)["Дата заливки"];
      if (pv) values["Дата заливки"] = pv;
    }
    const sameType = childTypeId === parent.type_id;
    const labels = this.partLabels(childTypeId);
    const hasPos = labels.length > 0 && !!this.field(childTypeId, "Позиция");
    let childBatchId: number;
    let numbers: Array<string | null>;
    let target: string;
    if (sameType) {
      childBatchId = parent.batch_id;
      const initials = labels.map((lb) => lb[0].toUpperCase());
      const suffixes =
        labels.length && nChildren <= labels.length && new Set(initials.slice(0, nChildren)).size === nChildren
          ? initials.slice(0, nChildren)
          : Array.from({ length: nChildren }, (_, k) => String(k + 1));
      numbers = suffixes.map((s) => `${parent.number}.${s}`);
      target = parentBatch.number;
    } else {
      const existing = childBatchNumber ? this.batchByNumber(childBatchNumber) : undefined;
      if (existing) {
        childBatchId = existing.id;
      } else {
        childBatchId = this.insertBatch(
          childTypeId,
          childBatchNumber!,
          parentBatch.tp_start,
          parentBatch.recipe,
          `Из ${parent.number}`,
        );
      }
      numbers = Array(nChildren).fill(null);
      target = childBatchNumber!;
    }
    const ids = numbers.map((num) =>
      this.addItem(childBatchId, num, "В наличии", itemId, values, false),
    );
    if (hasPos) {
      ids.forEach((cid, k) => this.setValue(cid, "Позиция", labels[k % labels.length], false, false));
    }
    this.updateById("item", itemId, { status: "Разделено" });
    this.log("деление", parent.number, "", "", `${nChildren} шт. -> ${target} (${splitDate || ""})`);
    this.commit();
    return ids;
  }

  /** Цепочка предков (от корня) и дерево потомков. */
  lineage(itemId: number): { chain: ItemRow[]; tree: ItemTree } {
    const chain: ItemRow[] = [];
    let cur = this.item(itemId);
    while (cur && cur.parent_id) {
      cur = this.item(cur.parent_id);
      if (cur) chain.unshift(cur);
    }
    const tree = (iid: number): ItemTree => {
      return this.children(iid).map((c) => [c, tree(c.id)]);
    };
    return { chain, tree: tree(itemId) };
  }

  history(number: string): AuditLogRow[] {
    return this.rows<AuditLogRow>("audit_log")
      .filter((r) => r.target === number)
      .sort((a, b) => (a.ts === b.ts ? b.id - a.id : b.ts < a.ts ? 1 : -1));
  }

  // ------------------------------------------------------------ экспорт/импорт
  toJSON(): Tables {
    return JSON.parse(JSON.stringify(this.tables)) as Tables;
  }

  /** Снапшот для резервной копии — целиком. */
  snapshot(): string {
    return JSON.stringify(this.toJSON());
  }
}

/** Вкладка графы по названию (порт db.guess_group). */
export function guessGroup(name: string): string {
  const n = name.toLowerCase();
  if (n.startsWith("температур")) return "доп";
  if (
    ["ответствен", "марка", "дата заливки", "начало отвержд", "позиция", "масса корпуса", "масса оснастки", "первичный"].some(
      (k) => n.startsWith(k),
    )
  )
    return "до";
  if (["конец отвержд", "отверждение", "масса", "%"].some((k) => n.startsWith(k))) return "после";
  if (["дата отгруз", "дата испыт", "примечан", "расширен"].some((k) => n.startsWith(k)))
    return "применение";
  return "сборка";
}

/** Пустая база со справочниками по умолчанию и паролем 1234. */
export async function buildEmptyDatabase(): Promise<Database> {
  const tables = emptyTables();
  const db = new Database(tables);
  DEFAULT_STATUSES.forEach(([name, color, final], i) => {
    db["insert"]("status", { name, color, final, ord: i });
  });
  DEFAULT_RECIPES.forEach((name, i) => db["insert"]("ref", { kind: "марка", name, ord: i, num: 140 }));
  db.insert("settings", { key: "password", value: await sha256Hex("registry:1234") });
  db.insert("settings", { key: "fix_negative_mass", value: "1" });
  return db;
}

export function prepareSeed(raw: Tables, seedByDefault = false): Tables {
  // Из дампа реальной базы: убрать удалённые записи; служебные поля uid/updated_at
  // оставляем как есть (они не мешают работе и сохраняют совместимость с оригиналом).
  const out = emptyTables();
  for (const table of SYNC_TABLES) {
    for (const row of raw[table] as Array<AnyRow & { deleted?: number }>) {
      if (row.deleted) continue;
      out[table].push({ ...row } as AnyRow);
    }
  }
  for (const row of raw["settings"] as Array<SettingRow & { key: string }>) {
    out.settings.push({ ...row });
  }
  if (seedByDefault && !(out.settings as SettingRow[]).some((s) => s.key === "password")) {
    out.settings.push({ key: "password", value: "seed" });
  }
  return out;
}
