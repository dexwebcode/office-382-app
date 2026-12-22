// Общие типы предметной области «Учёт изделий».
// Порт модели данных Python-приложения Item_reg (db.py).

export interface SyncRow {
  id: number;
  uid: string;
  updated_at: string;
  updated_by: string;
  deleted: number;
}

export interface ItemTypeRow extends SyncRow {
  name: string;
  prefix: string;
  tp_hours: number | null;
  cure_min: number | null;
  cure_max: number | null;
  nominal_mass: number | null;
  split_into: string;
  part_labels: string;
}

export interface TypeFieldRow extends SyncRow {
  type_id: number;
  name: string;
  data_type: string;
  unit: string;
  choices: string;
  calc: string;
  on_tile: number;
  ord: number;
  grp: string;
}

export interface RefRow extends SyncRow {
  kind: string;
  name: string;
  ord: number;
  num: number | null;
}

export interface BatchRow extends SyncRow {
  type_id: number;
  number: string;
  tp_start: string;
  recipe: string;
  notes: string;
  cure_hours: number | null;
}

export interface ItemRow extends SyncRow {
  batch_id: number;
  type_id: number;
  number: string;
  status: string;
  in_work: number;
  parent_id: number | null;
  created: string;
  tp_start: string;
  cure_start: string;
  cure_end: string;
}

export interface ItemValueRow extends SyncRow {
  item_id: number;
  field_id: number;
  value: string;
}

export interface StatusRow extends SyncRow {
  name: string;
  color: string;
  final: number;
  ord: number;
}

export interface SettingRow {
  key: string;
  value: string;
}

export interface AuditLogRow extends SyncRow {
  ts: string;
  action: string;
  target: string;
  field: string;
  old: string;
  new: string;
}

export type TableName =
  | "item_type"
  | "type_field"
  | "ref"
  | "batch"
  | "item"
  | "item_value"
  | "status"
  | "settings"
  | "audit_log";

export type AnyRow =
  | ItemTypeRow
  | TypeFieldRow
  | RefRow
  | BatchRow
  | ItemRow
  | ItemValueRow
  | StatusRow
  | SettingRow
  | AuditLogRow;

export type Tables = Record<TableName, AnyRow[]>;

/** Значения граф изделия: {имя графы: значение}. */
export type ItemValues = Record<string, string>;

/** План ТП партии/изделия (порт tp_calc.TpPlan). */
export interface TpPlan {
  tp_start: Date;
  cure_start: Date;
  cure_end: Date;
  cure_hours: number;
  extended: boolean;
}

/** Поля диалога «Новый тип» / редактора колонок. */
export interface FieldSpec {
  name: string;
  data_type: string;
  unit?: string;
  choices?: string;
  calc?: string;
  on_tile?: boolean;
  grp?: string;
}
