// Загрузка и сохранение базы в localStorage + начальные данные.

import { buildEmptyDatabase, Database, prepareSeed } from "./database";
import type { Tables } from "../core/types";

const STORAGE_KEY = "item_reg_db_v1";

let cachedSeed: Tables | null = null;

/** Стартовые данные: реальная база из оригинального приложения (231 изделие).
 *  Лежат в отдельном lazy-чанке и загружаются только при первом запуске. */
export async function seedTables(): Promise<Tables> {
  if (cachedSeed) return cachedSeed;
  const mod = (await import("../core/seed_raw.json")) as unknown as { default: unknown };
  cachedSeed = prepareSeed(mod.default as Tables);
  return cachedSeed;
}

export function loadFromStorage(): Database | null {
  try {
    const text = localStorage.getItem(STORAGE_KEY);
    if (!text) return null;
    const tables = JSON.parse(text) as Tables;
    if (!tables || !Array.isArray(tables.item)) return null;
    return new Database(tables);
  } catch {
    return null;
  }
}

export function saveToStorage(db: Database) {
  try {
    localStorage.setItem(STORAGE_KEY, db.snapshot());
  } catch (e) {
    console.error("Не удалось сохранить базу", e);
  }
}

/** Новая база: пустая или с реальными данными оригинала. */
export async function createDatabase(withSeed: boolean): Promise<Database> {
  if (withSeed) {
    const db = new Database(await seedTables());
    return db;
  }
  return buildEmptyDatabase();
}
