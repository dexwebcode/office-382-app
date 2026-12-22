// Автотесты жизненного цикла, календаря и БД (порт tests/test_lifecycle.py).
import { describe, expect, it, beforeEach } from "vitest";
import { buildEmptyDatabase, Database } from "./database";
import { plan, nextWorkMoment, setHolidays } from "../core/tpCalc";
import * as lc from "../core/lifecycle";
import { parseDt } from "../core/datetime";

const ALLOW = async (_reason: string) => true;
const DENY = async (_reason: string) => false;

async function makeDb(): Promise<Database> {
  const db = await buildEmptyDatabase();
  const fields = [
    ["Марка", "марка", ""],
    ["Дата заливки", "дата", ""],
    ["Начало отверждения", "дата-время", "cure_start"],
    ["Конец отверждения", "дата-время", "cure_end"],
    ["Отверждение, часов", "число", "cure_hours"],
    ["Температура", "число", ""],
    ["Масса топлива", "число", ""],
    ["% от расчётного", "число", "pct_nominal"],
    ["Дата сборки", "дата", ""],
    ["Дата отгрузки", "дата", ""],
    ["Дата испытания", "дата", ""],
    ["Ответственный", "ответственный", ""],
  ].map(([name, dt, calc]) => ({ name: name as string, data_type: dt as string, calc: calc as string }));
  db.saveType("Подельник", "ПДЛНК", 8, 140, 150, fields, 2066);
  db.saveType("Лунь", "ЛН", 8, 140, 150, fields.slice(0, 4), null, null, "", "Верх;Низ");
  setHolidays(new Set());
  return db;
}

function makePlan(db: Database, start = "02.11.2026 09:00", n = 2, recipe = "НЕВА-3.4", cure: number | null = null): number[] {
  const t = db.typeByName("Подельник")!;
  const s = parseDt(start)!;
  const { ids } = db.createBatch(
    t.id,
    `ПДЛНК${String(s.getDate()).padStart(2, "0")}${String(s.getMonth() + 1).padStart(2, "0")}${s.getFullYear()}`,
    start,
    recipe,
    "",
    n,
    { "Дата заливки": `${String(s.getDate()).padStart(2, "0")}.${String(s.getMonth() + 1).padStart(2, "0")}.${s.getFullYear()}` },
    cure,
    "План",
  );
  return ids;
}

beforeEach(() => setHolidays(new Set()));

// ------------------------------------------------------------------- пароль
describe("пароль", () => {
  it("хэш 1234 совпадает с оригиналом (sha256('registry:1234'))", async () => {
    const db = await buildEmptyDatabase();
    const hash = db.getSetting("password");
    expect(hash).toBe("d4b0d329412339ce63d917ba0826e6e9b461a786827a2c3dfab6e30453d28a5e");
    expect(await db.checkPasswordAsync("1234")).toBe(true);
    expect(await db.checkPasswordAsync("4321")).toBe(false);
  });
});

// --------------------------------------------------------------- календарь
describe("tp_calc", () => {
  it("план: конец отверждения переносится на рабочее время", () => {
    const p = plan(parseDt("30.10.2026 09:00")!, 8, 140, 150, 150);
    // 30.10 пт 09:00 + 8 ч = 17:00; +150 ч = чт 05.11 23:00 -> пт 06.11 08:00
    expect(p.cure_start.getTime()).toBe(parseDt("30.10.2026 17:00")!.getTime());
    expect(p.cure_end.getTime()).toBe(parseDt("06.11.2026 08:00")!.getTime());
    expect(p.cure_hours).toBe(159);
    expect(p.extended).toBe(true);
  });

  it("праздник сдвигает снятие", () => {
    setHolidays(new Set(["04.11.2026"]));
    const p = plan(parseDt("29.10.2026 09:00")!, 8, 140, 150, 140);
    // чт 29.10 17:00 + 140 ч = ср 04.11 13:00 — праздник -> чт 05.11 08:00
    expect(p.cure_end.getTime()).toBe(parseDt("05.11.2026 08:00")!.getTime());
  });

  it("nextWorkMoment: ночь -> начало ближайшей смены", () => {
    expect(nextWorkMoment(parseDt("06.11.2026 23:00")!).getTime()).toBe(parseDt("09.11.2026 08:00")!.getTime());
  });

  it("выходные не считаются рабочими", () => {
    expect(nextWorkMoment(parseDt("07.11.2026 12:00")!).getTime()).toBe(parseDt("09.11.2026 08:00")!.getTime());
  });
});

// -------------------------------------------------------------- жизненный цикл
describe("жизненный цикл", () => {
  it("новая партия — в «Плане», данные недоступны", async () => {
    const db = await makeDb();
    const ids = makePlan(db);
    expect(ids.every((i) => db.item(i)!.status === lc.PLAN)).toBe(true);
    expect(lc.editable(lc.PLAN)).toBe(false);
    expect(lc.editable(lc.WORK)).toBe(true);
  });

  it("перенос запланированной партии меняет номера", async () => {
    const db = await makeDb();
    const ids = makePlan(db, "02.11.2026 09:00");
    const b = db.item(ids[0])!.batch_id;
    const dest = db.moveBatch(b, "ПДЛНК03112026", "03.11.2026 10:00", "03.11.2026");
    expect(db.batch(dest)!.tp_start).toBe("03.11.2026 10:00");
    expect(db.item(ids[0])!.number).toBe("ПДЛНК03112026.01");
    expect(db.item(ids[0])!.status).toBe(lc.PLAN);
  });

  it("из плана — только «В работе»; перескок этапа — по паролю", async () => {
    const db = await makeDb();
    expect(lc.forward(lc.PLAN)).toEqual([lc.WORK]);
    expect(lc.needsPassword(lc.PLAN, lc.CURE)).toBe(true);
    const i = makePlan(db)[0];
    expect(await lc.changeStatus(db, i, lc.CURE, DENY)).toBe(false);
    expect(db.item(i)!.status).toBe(lc.PLAN);
  });

  it("перевод в «В работе» фиксирует начало ТП и дату заливки", async () => {
    const db = await makeDb();
    const i = makePlan(db)[0];
    const t0 = parseDt("29.10.2026 09:30")!;
    expect(await lc.changeStatus(db, i, lc.WORK, ALLOW, t0)).toBe(true);
    const it = db.item(i)!;
    expect(it.status).toBe(lc.WORK);
    expect(it.tp_start).toBe("29.10.2026 09:30");
    expect(db.values(i)["Дата заливки"]).toBe("29.10.2026");
  });

  it("отверждение: конец считается сам с переносом на выходные", async () => {
    const db = await makeDb();
    const i = makePlan(db, "30.10.2026 09:00", 1, "НЕВА-3.4", 150)[0];
    await lc.changeStatus(db, i, lc.WORK, ALLOW, parseDt("30.10.2026 09:00")!);
    await lc.changeStatus(db, i, lc.CURE, ALLOW, parseDt("30.10.2026 17:00")!);
    const it = db.item(i)!;
    expect(it.cure_start).toBe("30.10.2026 17:00");
    expect(it.cure_end).toBe("06.11.2026 08:00");
    const v = db.values(i);
    expect(v["Начало отверждения"]).toBe("30.10.2026 17:00");
    expect(v["Конец отверждения"]).toBe("06.11.2026 08:00");
    expect(v["Отверждение, часов"]).toBe("159");
  });

  it("праздник учитывается при расчёте конца отверждения", async () => {
    const db = await makeDb();
    setHolidays(new Set(["04.11.2026"]));
    const i = makePlan(db, "29.10.2026 09:00", 1, "НЕВА-3.4", 140)[0];
    await lc.changeStatus(db, i, lc.WORK, ALLOW, parseDt("29.10.2026 09:00")!);
    await lc.changeStatus(db, i, lc.CURE, ALLOW, parseDt("29.10.2026 17:00")!);
    expect(db.item(i)!.cure_end).toBe("05.11.2026 08:00");
  });

  it("минимум марки из справочника", async () => {
    const db = await makeDb();
    db.saveRefs("марка", db.refNames("марка"), { "НЕВА-3.5": 160 });
    const i = makePlan(db, "02.11.2026 09:00", 1, "НЕВА-3.5", 150)[0];
    expect(lc.minCure(db, i)).toBe(160);
  });

  it("ручной конец отверждения короче минимума — только с паролем", async () => {
    const db = await makeDb();
    const i = makePlan(db, "02.11.2026 09:00", 1, "НЕВА-3.4", 150)[0];
    await lc.changeStatus(db, i, lc.WORK, ALLOW, parseDt("02.11.2026 09:00")!);
    await lc.changeStatus(db, i, lc.CURE, ALLOW, parseDt("02.11.2026 17:00")!);
    const shortEnd = parseDt("04.11.2026 08:00")!;
    expect(await lc.setCureEnd(db, i, shortEnd, DENY)).toBe(false);
    expect(await lc.setCureEnd(db, i, shortEnd, ALLOW)).toBe(true);
    expect(db.item(i)!.cure_end).toBe("04.11.2026 08:00");
  });

  it("назад в план очищает моменты", async () => {
    const db = await makeDb();
    const i = makePlan(db)[0];
    await lc.changeStatus(db, i, lc.WORK, ALLOW, parseDt("29.10.2026 09:00")!);
    expect(await lc.changeStatus(db, i, lc.PLAN, ALLOW)).toBe(true);
    const it = db.item(i)!;
    expect(it.tp_start).toBe("");
    expect(it.cure_start).toBe("");
  });

  it("список статусов: сначала допустимые, остальные с замком", async () => {
    const db = await makeDb();
    const ch = lc.choices(db, lc.PLAN);
    expect(ch[0]).toBe(lc.PLAN);
    expect(ch[1]).toBe(lc.WORK);
    expect(ch.slice(2).every((s) => s.endsWith(" 🔒"))).toBe(true);
  });

  it("длительности по зафиксированным моментам", async () => {
    const db = await makeDb();
    const i = makePlan(db, "30.10.2026 09:00", 1, "НЕВА-3.4", 150)[0];
    await lc.changeStatus(db, i, lc.WORK, ALLOW, parseDt("30.10.2026 09:00")!);
    await lc.changeStatus(db, i, lc.CURE, ALLOW, parseDt("30.10.2026 17:00")!);
    const [tp, cure] = lc.durations(db, i);
    expect(tp).toBe(8);
    expect(cure).toBe(159);
  });
});

// --------------------------------------------------------------------- БД
describe("база", () => {
  it("нумерация изделий: .01, .02 … свободные номера", async () => {
    const db = await makeDb();
    const t = db.typeByName("Подельник")!;
    const { batchId, ids } = db.createBatch(t.id, "ПДЛНК02112026", "02.11.2026 09:00", "", "", 3);
    expect(ids.map((i) => db.item(i)!.number)).toEqual([
      "ПДЛНК02112026.01",
      "ПДЛНК02112026.02",
      "ПДЛНК02112026.03",
    ]);
    db.deleteItem(ids[1]);
    const id4 = db.addItem(batchId);
    expect(db.item(id4)!.number).toBe("ПДЛНК02112026.04");
  });

  it("деление на другой тип: новая партия, наследование даты заливки и марки", async () => {
    const db = await makeDb();
    const t = db.typeByName("Подельник")!;
    const luneType = db.typeByName("Лунь")!;
    // настроим деление Подельник -> Лунь (поля типа сохраняем)
    db.saveType(
      t.name,
      t.prefix,
      t.tp_hours ?? 8,
      t.cure_min ?? 140,
      t.cure_max ?? 150,
      db.fields(t.id).map((f) => ({ name: f.name, data_type: f.data_type, unit: f.unit, choices: f.choices, calc: f.calc, on_tile: !!f.on_tile, grp: f.grp })),
      t.nominal_mass,
      t.id,
      "Лунь",
      "",
    );
    const { batchId } = db.createBatch(t.id, "ПДЛНК28102026", "28.10.2026 09:00", "НЕВА-3.4", "", 1, { "Дата заливки": "28.10.2026" }, 150, "В наличии");
    const parent = db.itemsByBatch(batchId)[0];
    db.setValue(parent.id, "Марка", "НЕВА-3.4");
    const ids = db.splitItem(parent.id, luneType.id, "ЛН28102026", 2);
    expect(ids).toHaveLength(2);
    const child = db.item(ids[0])!;
    expect(child.number).toBe("ЛН28102026.01");
    expect(child.parent_id).toBe(parent.id);
    expect(db.values(child.id)["Дата заливки"]).toBe("28.10.2026");
    expect(db.values(child.id)["Марка"]).toBe("НЕВА-3.4");
    expect(db.item(parent.id)!.status).toBe("Разделено");
  });

  it("распил заготовки (тот же тип): части остаются в партии, позиция проставляется", async () => {
    const db = await makeDb();
    const luneType = db.typeByName("Лунь")!;
    db.saveType(
      luneType.name,
      luneType.prefix,
      8,
      140,
      150,
      db.fields(luneType.id).map((f) => ({ name: f.name, data_type: f.data_type, unit: f.unit, choices: f.choices, calc: f.calc, on_tile: !!f.on_tile, grp: f.grp })),
      null,
      luneType.id,
      "Лунь",
      "Верх;Низ",
    );
    const { batchId } = db.createBatch(luneType.id, "ЛН28102026", "28.10.2026 09:00", "", "", 1, {}, 150, "В наличии");
    const parent = db.itemsByBatch(batchId)[0];
    const ids = db.splitItem(parent.id, luneType.id, null, 2);
    expect(ids).toHaveLength(2);
    const kids = ids.map((i) => db.item(i)!);
    expect(kids.map((k) => k.number)).toEqual(["ЛН28102026.01.В", "ЛН28102026.01.Н"]);
    expect(kids.every((k) => k.batch_id === batchId)).toBe(true);
    expect(db.values(ids[0])["Позиция"]).toBe("Верх");
    expect(db.values(ids[1])["Позиция"]).toBe("Низ");
  });

  it("журнал пишется при изменениях", async () => {
    const db = await makeDb();
    const i = makePlan(db)[0];
    db.setValue(i, "Масса топлива", "2000");
    const hist = db.history(db.item(i)!.number);
    expect(hist.some((h) => h.action === "значение" && h.field === "Масса топлива")).toBe(true);
  });

  it("отрицательная масса = нет данных -> 0 (проценты не считаются)", async () => {
    const db = await makeDb();
    const t = db.typeByName("Подельник")!;
    const { ids } = db.createBatch(t.id, "ПДЛНК02112026", "02.11.2026 09:00", "", "", 1, { "Масса топлива": "0" }, 150, "В наличии");
    const { calcValues } = await import("../core/appLogic");
    const out = calcValues(db, db.item(ids[0])!);
    expect(out.pct_nominal).toBe("");
  });

  it("проценты от номинала считаются по массе", async () => {
    const db = await makeDb();
    const t = db.typeByName("Подельник")!;
    const { ids } = db.createBatch(t.id, "ПДЛНК02112026", "02.11.2026 09:00", "", "", 1, { "Масса топлива": "1033" }, 150, "В наличии");
    const { calcValues } = await import("../core/appLogic");
    const out = calcValues(db, db.item(ids[0])!);
    expect(out.pct_nominal).toBe("50.00");
    expect(out.pct_short).toBe("50.00");
  });
});
