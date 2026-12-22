// Смоук-тест на реальных данных оригинала (231 изделие из registry.sqlite).
import { describe, expect, it } from "vitest";
import { seedTables } from "./persistence";
import { Database } from "./database";
import { itemPlan, calcValues, displayValues, substatus } from "../core/appLogic";

describe("реальная база (seed)", () => {
  it("загружается с данными оригинала", async () => {
    const db = new Database(await seedTables());
    expect(db.types().map((t) => t.name)).toEqual(["Паркер", "Гаприя", "Подельник", "Лунь"]);
    // 113 партий и 231 изделие в оригинале, минус мягко удалённые (2 партии/2 изделия)
    expect(db.batches().length).toBeGreaterThanOrEqual(112);
    const all = db.items();
    expect(all.length).toBeGreaterThanOrEqual(229);
    expect(db.rows<{ id: number }>("item_value").length).toBeGreaterThanOrEqual(4271);
    expect(db.rows<{ id: number }>("audit_log").length).toBeGreaterThanOrEqual(579);
    // пароль по умолчанию из оригинала
    expect(await db.checkPasswordAsync("1234")).toBe(true);
  });

  it("расчёты по реальным изделиям не падают", async () => {
    const db = new Database(await seedTables());
    for (const t of db.types()) {
      const fields = db.fields(t.id);
      for (const it of db.items(t.id).slice(0, 40)) {
        const p = itemPlan(db, it);
        if (p && isNaN(p.cure_hours)) throw new Error(`bad plan for ${it.number}`);
        const c = calcValues(db, it);
        expect(typeof c).toBe("object");
        displayValues(db, it, fields);
        substatus(db, it, p);
      }
    }
  });

  it("партия Паркера содержит свои изделия, значения читаются", async () => {
    const db = new Database(await seedTables());
    const parker = db.typeByName("Паркер")!;
    const items = db.items(parker.id);
    expect(items.length).toBeGreaterThan(0);
    const vals = db.values(items[0].id);
    expect("Дата заливки" in vals).toBe(true);
    // деления из книги: у Подельника есть потомки-Луни
    const pod = db.typeByName("Подельник")!;
    const withKids = db.items(pod.id).filter((i) => db.children(i.id).length > 0);
    expect(withKids.length).toBeGreaterThan(0);
  });
});
