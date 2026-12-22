// Панель статистики: разброс точек, гистограмма с нормальным распределением,
// Гантт этапов (порт stats_panel.py, графики — SVG без библиотек).

import { useEffect, useMemo, useRef, useState } from "react";
import { ALL, useApp } from "../../state/store";
import { itemDate, itemPlan } from "../../core/appLogic";
import { POINT_COLORS } from "../../core/consts";
import { fmtDt, hoursBetween, parseDt, parseNum } from "../../core/datetime";
import type { ItemRow, ItemValues, TpPlan, TypeFieldRow } from "../../core/types";
import type { Database } from "../../db/database";

const MODES = ["Разброс", "Гистограмма", "Этапы (Гантт)"];
const PERIODS: Record<string, { kind: "n" | "d"; n: number } | null> = {
  Все: null,
  "Последние 600": { kind: "n", n: 600 },
  "Последние 200": { kind: "n", n: 200 },
  "Последние 50": { kind: "n", n: 50 },
  Год: { kind: "d", n: 365 },
  "90 дней": { kind: "d", n: 90 },
  "30 дней": { kind: "d", n: 30 },
};
const GANTT_MAX = 60;

interface ItemData {
  it: ItemRow;
  vals: ItemValues;
  plan: TpPlan | null;
  date: Date | null;
}

export function StatsPanel() {
  const db = useApp((s) => s.db)!;
  const version = useApp((s) => s.version);
  const currentTypeId = useApp((s) => s.currentTypeId);
  const selectedItemId = useApp((s) => s.selectedItemId);
  const selectItem = useApp((s) => s.selectItem);
  const [mode, setMode] = useState(MODES[0]);
  const [xField, setXField] = useState("Дата заливки");
  const [yField, setYField] = useState("Масса топлива");
  const [period, setPeriod] = useState("Все");
  const [hover, setHover] = useState("");

  const type = currentTypeId !== null ? db.typeRow(currentTypeId) : undefined;
  const fields = type ? db.fields(type.id) : [];
  const dateFields = fields.filter((f) => f.data_type === "дата" || f.data_type === "дата-время");
  const numFields = fields.filter((f) => f.data_type === "число");

  const items = useMemo<ItemData[]>(() => {
    if (!type) return [];
    const out: ItemData[] = [];
    for (const it of db.items(type.id)) {
      const vals = db.values(it.id);
      const plan = itemPlan(db, it);
      out.push({ it, vals, plan, date: itemDate(db, it, vals, plan) });
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [db, type, version]);

  const filled = useMemo(() => {
    const m: Record<string, number> = {};
    for (const n of numFields) {
      m[n.name] = items.filter((x) => {
        const y = validY(n.name, parseNum(x.vals[n.name], NaN));
        return y !== null;
      }).length;
    }
    return m;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, numFields]);

  const shown = useMemo(() => {
    const rule = PERIODS[period];
    if (!rule) return items;
    const rows = [...items].sort((a, b) => (a.date?.getTime() ?? 0) - (b.date?.getTime() ?? 0));
    if (rule.kind === "n") return rows.slice(-rule.n);
    const border = new Date(Date.now() - rule.n * 86400000);
    return rows.filter((r) => r.date !== null && r.date >= border);
  }, [items, period]);

  const effectiveX = dateFields.some((f) => f.name === xField) ? xField : dateFields[0]?.name ?? "";
  const sortedNum = [...numFields].sort((a, b) => (filled[a.name] === 0 ? 1 : 0) - (filled[b.name] === 0 ? 1 : 0));
  const effectiveY = numFields.some((f) => f.name === yField)
    ? filled[yField] > 0
      ? yField
      : (sortedNum[0]?.name ?? "")
    : (sortedNum.find((f) => f.name === "Масса топлива")?.name ?? sortedNum[0]?.name ?? "");

  const effectiveYField = numFields.find((f) => f.name === effectiveY);

  const legendStatuses = useMemo(() => {
    const present = new Set<string>();
    for (const x of shown) {
      if (x.vals[effectiveX] !== undefined || effectiveX === "Дата заливки") present.add(x.it.status);
    }
    return db.statuses().filter((s) => present.has(s.name));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown, effectiveX, db]);

  const info = hover || `Изделий: ${shown.length}${period !== "Все" ? ` (показ: ${period})` : ""}`;

  return (
    <div className="panel stats-panel">
      <div className="stats-bar">
        <div className="mode">
          {MODES.map((m) => (
            <button key={m} className={m === mode ? "active" : ""} onClick={() => setMode(m)}>
              {m}
            </button>
          ))}
        </div>
        {mode !== "Этапы (Гантт)" && (
          <>
            <label>Ось X</label>
            <select value={effectiveX} onChange={(e) => setXField(e.target.value)} style={{ width: 160 }}>
              {dateFields.map((f) => (
                <option key={f.id}>{f.name}</option>
              ))}
              {dateFields.length === 0 && <option>—</option>}
            </select>
            <label>{mode === "Разброс" ? "Ось Y" : "Параметр"}</label>
            <select value={effectiveY} onChange={(e) => setYField(e.target.value)} style={{ width: 170 }}>
              {sortedNum.map((f) => (
                <option key={f.id} value={f.name}>
                  {f.name} ({filled[f.name] ?? 0})
                </option>
              ))}
              {sortedNum.length === 0 && <option>—</option>}
            </select>
          </>
        )}
        <span style={{ flex: 1 }} />
        <label>Показ</label>
        <select value={period} onChange={(e) => setPeriod(e.target.value)} style={{ width: 130 }}>
          {Object.keys(PERIODS).map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
      </div>
      <div className="stats-info">{info}</div>
      <div className="chart-wrap">
        {mode === "Разброс" && (
          <ScatterChart
            rows={shown}
            xField={effectiveX}
            yField={effectiveY}
            selected={selectedItemId}
            onPick={selectItem}
            onHover={setHover}
            db={db}
          />
        )}
        {mode === "Гистограмма" && (
          <HistChart rows={shown} yField={effectiveY} selected={selectedItemId} onPick={selectItem} onHover={setHover} db={db} />
        )}
        {mode === "Этапы (Гантт)" && <GanttChart rows={shown} selected={selectedItemId} onPick={selectItem} onHover={setHover} db={db} />}
      </div>
      <div className="legend">
        {legendStatuses.map((s) => (
          <span
            key={s.name}
            className="li"
            onClick={() => {
              useApp.getState().setStatusFilter(s.name);
            }}
            title={`Показать только «${s.name}»`}
          >
            <span className="dot" style={{ background: POINT_COLORS[s.name] ?? "#4BACC6" }} />
            {s.name}
          </span>
        ))}
        <span
          className="li"
          onClick={() => useApp.getState().setStatusFilter(ALL)}
          title="Показать все статусы"
        >
          (сброс фильтра)
        </span>
      </div>
    </div>
  );
}

function validY(name: string, y: number): number | null {
  if (isNaN(y)) return null;
  if (name.toLowerCase().includes("масс") && y <= 0) return null;
  return y;
}

// ---------------------------------------------------------------- Разброс
const PAD = { l: 58, r: 14, t: 12, b: 34 };

function dateTicks(min: Date, max: Date): { value: Date; label: string }[] {
  const spanDays = (max.getTime() - min.getTime()) / 86400000;
  const out: { value: Date; label: string }[] = [];
  let stepDays: number;
  let fmt: (d: Date) => string;
  if (spanDays <= 21) {
    stepDays = spanDays <= 10 ? 1 : 2;
    fmt = (d) => fmtDt(d, false).slice(0, 5);
  } else if (spanDays <= 130) {
    stepDays = 15;
    fmt = (d) => fmtDt(d, false);
  } else if (spanDays <= 550) {
    stepDays = 30;
    fmt = (d) => fmtDt(d, false);
  } else {
    stepDays = 91;
    fmt = (d) => `${d.getMonth() + 1}.${d.getFullYear()}`;
  }
  let t = new Date(min.getFullYear(), min.getMonth(), 1);
  while (t <= max) {
    if (t >= min) out.push({ value: t, label: fmt(t) });
    t = new Date(t.getFullYear(), t.getMonth(), t.getDate() + stepDays);
  }
  if (!out.length) out.push({ value: min, label: fmt(min) });
  return out;
}

function niceTicks(min: number, max: number): number[] {
  if (max - min < 1e-9) return [min];
  const span = max - min;
  const step = Math.pow(10, Math.floor(Math.log10(span)) - 0.3);
  const out: number[] = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step / 2; v += step) {
    out.push(Math.round(v * 1e6) / 1e6);
  }
  return out.length > 12 ? out.filter((_, i) => i % 2 === 0) : out;
}

function ScatterChart({
  rows,
  xField,
  yField,
  selected,
  onPick,
  onHover,
  db,
}: {
  rows: ItemData[];
  xField: string;
  yField: string;
  selected: number | null;
  onPick: (id: number) => void;
  onHover: (s: string) => void;
  db: Database;
}) {
  const [size, setSize] = useState({ w: 800, h: 380 });

  const pts = useMemo(() => {
    const out: Array<{ it: ItemRow; x: Date; y: number }> = [];
    for (const r of rows) {
      let x = parseDt(r.vals[xField]);
      if (x === null && xField === "Дата заливки") x = r.date;
      if (x === null) continue;
      const y = validY(yField, parseNum(r.vals[yField], NaN));
      if (y === null) continue;
      out.push({ it: r.it, x, y });
    }
    return out.sort((a, b) => a.x.getTime() - b.x.getTime());
  }, [rows, xField, yField]);

  const geom = useMemo(() => {
    if (!pts.length) return null;
    const xs = pts.map((p) => p.x.getTime());
    const ys = pts.map((p) => p.y);
    const xMin = Math.min(...xs);
    const xMax = Math.max(...xs);
    const xSpan = Math.max(xMax - xMin, 3600000);
    const yMin = Math.min(...ys);
    const yMax = Math.max(...ys);
    const ySpan = Math.max(yMax - yMin, Math.abs(yMax || 1) * 0.05, 1);
    const pad = (yMax - yMin) * 0.08 || Math.abs(yMax) * 0.05 || 1;
    const y0 = yMin - pad;
    const y1 = yMax + pad;
    const X = (v: number) => PAD.l + ((v - xMin) / xSpan) * (size.w - PAD.l - PAD.r);
    const Y = (v: number) => PAD.t + (1 - (v - y0) / (y1 - y0)) * (size.h - PAD.t - PAD.b);
    const yTicks = niceTicks(y0, y1);
    const xTicks = dateTicks(new Date(xMin), new Date(xMax));
    return { X, Y, yTicks, xTicks, xMin, xMax };
  }, [pts, size]);

  return (
    <SizeSensor onSize={setSize}>
      {geom && pts.length ? (
        <svg className="chart-svg" viewBox={`0 0 ${size.w} ${size.h}`} preserveAspectRatio="none">
          <g>
            {geom.yTicks.map((t) => (
              <g key={t}>
                <line x1={PAD.l} x2={size.w - PAD.r} y1={geom.Y(t)} y2={geom.Y(t)} stroke="#e6e6e6" />
                <text x={PAD.l - 6} y={geom.Y(t) + 4} textAnchor="end" fontSize={11} fill="#555">
                  {t}
                </text>
              </g>
            ))}
            {geom.xTicks.map((t) => (
              <g key={t.value.getTime()}>
                <line x1={geom.X(t.value.getTime())} x2={geom.X(t.value.getTime())} y1={PAD.t} y2={size.h - PAD.b} stroke="#f0f0f0" />
                <text x={geom.X(t.value.getTime())} y={size.h - PAD.b + 16} textAnchor="middle" fontSize={10} fill="#555">
                  {t.label}
                </text>
              </g>
            ))}
            {pts.map((p) => {
              const isSel = p.it.id === selected;
              const batch = db.itemsByBatch(p.it.batch_id);
              const siblings = batch.filter((s) => s.id !== p.it.id && s.status === p.it.status);
              const color = POINT_COLORS[p.it.status] ?? "#4BACC6";
              return (
                <g key={p.it.id}>
                  {siblings.slice(0, 12).map((sib) => {
                    const sp = pts.find((q) => q.it.id === sib.id);
                    if (!sp) return null;
                    return (
                      <circle
                        key={sib.id}
                        cx={geom.X(sp.x.getTime())}
                        cy={geom.Y(sp.y)}
                        r={7}
                        fill="none"
                        stroke={color}
                        strokeDasharray="2 3"
                        strokeWidth={1}
                      />
                    );
                  })}
                  {isSel && <circle cx={geom.X(p.x.getTime())} cy={geom.Y(p.y)} r={9} fill="none" stroke="#C00000" strokeWidth={2} />}
                  <circle
                    cx={geom.X(p.x.getTime())}
                    cy={geom.Y(p.y)}
                    r={5}
                    fill={color}
                    stroke="#000"
                    strokeWidth={0.6}
                    style={{ cursor: "pointer" }}
                    onClick={() => onPick(p.it.id)}
                    onMouseEnter={() => onHover(`${p.it.number}  ${fmtDt(p.x)}  ${yField} = ${p.y}  [${p.it.status}]`)}
                    onMouseLeave={() => onHover("")}
                  >
                    <title>{`${p.it.number}\n${fmtDt(p.x)}\n${yField} = ${p.y}\n[${p.it.status}]`}</title>
                  </circle>
                </g>
              );
            })}
          </g>
        </svg>
      ) : (
        <ChartEmpty text={`В графе «${yField}» нет значений за выбранный период.\nВнесите их в таблице внизу или выберите другую ось Y.`} />
      )}
    </SizeSensor>
  );
}

// ------------------------------------------------------------ Гистограмма
function HistChart({
  rows,
  yField,
  selected,
  onPick,
  onHover,
  db,
}: {
  rows: ItemData[];
  yField: string;
  selected: number | null;
  onPick: (id: number) => void;
  onHover: (s: string) => void;
  db: Database;
}) {
  const [size, setSize] = useState({ w: 800, h: 380 });
  const values = useMemo(
    () =>
      rows
        .map((r) => ({ it: r.it, y: validY(yField, parseNum(r.vals[yField], NaN)) }))
        .filter((x): x is { it: ItemRow; y: number } => x.y !== null),
    [rows, yField],
  );

  const geom = useMemo(() => {
    if (!values.length) return null;
    const ys = values.map((v) => v.y);
    const mean = ys.reduce((a, b) => a + b, 0) / ys.length;
    const std = Math.sqrt(ys.reduce((a, b) => a + (b - mean) ** 2, 0) / ys.length) || 1;
    const bins = Math.min(24, Math.max(6, Math.ceil(Math.sqrt(values.length))));
    const lo = mean - 3.2 * std;
    const hi = mean + 3.2 * std;
    const counts = new Array(bins).fill(0) as number[];
    const itemsInBin: ItemRow[][] = Array.from({ length: bins }, () => []);
    for (const v of values) {
      let i = Math.floor(((v.y - lo) / (hi - lo)) * bins);
      i = Math.max(0, Math.min(bins - 1, i));
      counts[i] += 1;
      itemsInBin[i].push(v.it);
    }
    const maxCount = Math.max(...counts, 1);
    const bw = (size.w - PAD.l - PAD.r) / bins;
    const X = (v: number) => PAD.l + ((v - lo) / (hi - lo)) * (size.w - PAD.l - PAD.r);
    const Y = (c: number) => PAD.t + (1 - c / maxCount) * (size.h - PAD.t - PAD.b);
    return { mean, std, lo, hi, bins, counts, itemsInBin, maxCount, bw, X, Y };
  }, [values, size]);

  return (
    <SizeSensor onSize={setSize}>
      {geom && values.length ? (
        <svg className="chart-svg" viewBox={`0 0 ${size.w} ${size.h}`} preserveAspectRatio="none">
          <g>
            {niceTicks(0, geom.maxCount).map((t) => (
              <g key={t}>
                <line x1={PAD.l} x2={size.w - PAD.r} y1={geom.Y(t)} y2={geom.Y(t)} stroke="#e6e6e6" />
                <text x={PAD.l - 6} y={geom.Y(t) + 4} textAnchor="end" fontSize={11} fill="#555">
                  {t}
                </text>
              </g>
            ))}
            {niceTicks(geom.lo, geom.hi).map((t) => (
              <text key={t} x={geom.X(t)} y={size.h - PAD.b + 16} textAnchor="middle" fontSize={10} fill="#555">
                {Math.round(t * 100) / 100}
              </text>
            ))}
            {Array.from({ length: geom.bins }, (_, i) => {
              const h = (geom.Y(0) - geom.Y(geom.counts[i])) * 0 + geom.Y(geom.counts[i]);
              const y0 = geom.Y(geom.counts[i]);
              const x0 = PAD.l + i * geom.bw;
              return (
                <rect
                  key={i}
                  x={x0 + 1}
                  y={y0}
                  width={geom.bw - 2}
                  height={size.h - PAD.b - y0}
                  fill="#7d9ec0"
                  stroke="#fff"
                  strokeWidth={0.5}
                  style={{ cursor: "pointer" }}
                  onClick={() => geom.itemsInBin[i][0] && onPick(geom.itemsInBin[i][0].id)}
                  onMouseEnter={() =>
                    onHover(`Интервал ${i + 1}: ${geom.counts[i]} шт., от ${Math.round(geom.lo + (i * (geom.hi - geom.lo)) / geom.bins)} до ${Math.round(geom.lo + ((i + 1) * (geom.hi - geom.lo)) / geom.bins)}`)
                  }
                  onMouseLeave={() => onHover("")}
                >
                  <title>{geom.itemsInBin[i].map((x) => x.number).join("\n")}</title>
                </rect>
              );
            })}
            {[-3, -2, -1, 0, 1, 2, 3].map((k) => {
              const x = geom.X(geom.mean + k * geom.std);
              return (
                <line key={k} x1={x} x2={x} y1={PAD.t} y2={size.h - PAD.b} stroke={k === 0 ? "#C00000" : "#2F5597"} strokeDasharray="4 3" strokeWidth={1} />
              );
            })}
            <text x={geom.X(geom.mean)} y={PAD.t + 12} fontSize={11} fill="#C00000">
              среднее {Math.round(geom.mean * 100) / 100} (±σ = {Math.round(geom.std * 100) / 100})
            </text>
          </g>
        </svg>
      ) : (
        <ChartEmpty text={`В графе «${yField}» нет значений за выбранный период.`} />
      )}
    </SizeSensor>
  );
}

// ------------------------------------------------------------------ Гантт
function GanttChart({
  rows,
  selected,
  onPick,
  onHover,
  db,
}: {
  rows: ItemData[];
  selected: number | null;
  onPick: (id: number) => void;
  onHover: (s: string) => void;
  db: Database;
}) {
  const [size, setSize] = useState({ w: 800, h: 420 });
  const items = useMemo(() => {
    const out = rows
      .filter((r) => r.plan !== null)
      .sort((a, b) => (a.plan!.tp_start.getTime() - b.plan!.tp_start.getTime()));
    return out.slice(-GANTT_MAX);
  }, [rows]);

  const geom = useMemo(() => {
    if (!items.length) return null;
    const starts = items.map((r) => r.plan!.tp_start.getTime());
    const ends = items.map((r) => r.plan!.cure_end.getTime());
    const xMin = Math.min(...starts);
    const xMax = Math.max(...ends, Date.now());
    const span = Math.max(xMax - xMin, 3600000);
    const rowH = Math.max(12, (size.h - PAD.t - PAD.b) / items.length);
    const X = (v: number) => PAD.l + ((v - xMin) / span) * (size.w - PAD.l - PAD.r);
    const xTicks = dateTicks(new Date(xMin), new Date(xMax));
    return { X, rowH, xTicks };
  }, [items, size]);

  return (
    <SizeSensor onSize={setSize}>
      {geom && items.length ? (
        <svg className="chart-svg" viewBox={`0 0 ${size.w} ${size.h}`} preserveAspectRatio="none">
          <g>
            {geom.xTicks.map((t) => (
              <g key={t.value.getTime()}>
                <line x1={geom.X(t.value.getTime())} x2={geom.X(t.value.getTime())} y1={PAD.t} y2={size.h - PAD.b} stroke="#f0f0f0" />
                <text x={geom.X(t.value.getTime())} y={PAD.t + 12} textAnchor="middle" fontSize={10} fill="#555">
                  {t.label}
                </text>
              </g>
            ))}
            {items.map((r, i) => {
              const p = r.plan!;
              const y = PAD.t + i * geom.rowH;
              const barH = Math.max(4, geom.rowH * 0.55);
              const tpEnd = p.cure_start;
              const cureEnd = p.cure_end;
              const vals = r.vals;
              const sborka = parseDt(vals["Дата сборки"]);
              const otgruzka = parseDt(vals["Дата отгрузки"]);
              const ispytanie = parseDt(vals["Дата испытания"]);
              const isSel = r.it.id === selected;
              return (
                <g
                  key={r.it.id}
                  style={{ cursor: "pointer" }}
                  onClick={() => onPick(r.it.id)}
                  onMouseEnter={() =>
                    onHover(`${r.it.number}  ТП: ${fmtDt(p.tp_start)} — ${fmtDt(p.cure_start)}  Отв.: ${fmtDt(p.cure_start)} — ${fmtDt(p.cure_end)} (${p.cure_hours} ч${p.extended ? ", удлинено" : ""})  [${r.it.status}]`)
                  }
                  onMouseLeave={() => onHover("")}
                >
                  {isSel && <rect x={PAD.l - 6} y={y - 2} width={size.w - PAD.l - PAD.r + 6} height={geom.rowH - 2} fill="#FFF2CC" opacity={0.6} />}
                  <text x={PAD.l - 8} y={y + geom.rowH / 2 + 4} textAnchor="end" fontSize={11} fontWeight={isSel ? 700 : 400}>
                    {r.it.number}
                  </text>
                  <rect x={geom.X(p.tp_start.getTime())} y={y} width={Math.max(2, geom.X(tpEnd.getTime()) - geom.X(p.tp_start.getTime()))} height={barH} fill="#E8743B" rx={2} />
                  <rect x={geom.X(tpEnd.getTime())} y={y} width={Math.max(2, geom.X(cureEnd.getTime()) - geom.X(tpEnd.getTime()))} height={barH} fill={p.extended ? "#D62728" : "#5BC0BE"} rx={2} />
                  {sborka && <text x={geom.X(sborka.getTime())} y={y + barH + 4} fontSize={9} fill="#2F5597">▲</text>}
                  {otgruzka && <text x={geom.X(otgruzka.getTime())} y={y + geom.rowH - 3} fontSize={9} fill="#2F5597">▬</text>}
                  {ispytanie && <text x={geom.X(ispytanie.getTime())} y={y + barH + 4} fontSize={9} fill="#2F5597">★</text>}
                  <title>{r.it.number}</title>
                </g>
              );
            })}
            <line x1={geom.X(Date.now())} x2={geom.X(Date.now())} y1={PAD.t} y2={size.h - PAD.b} stroke="#C00000" strokeWidth={1.2} strokeDasharray="5 4" />
            <text x={geom.X(Date.now())} y={size.h - PAD.b + 16} fontSize={10} fill="#C00000">
              сейчас
            </text>
          </g>
        </svg>
      ) : (
        <ChartEmpty text="Нет данных о ТП за выбранный период." />
      )}
    </SizeSensor>
  );
}

function ChartEmpty({ text }: { text: string }) {
  return (
    <div style={{ height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#777", whiteSpace: "pre-wrap", textAlign: "center" }}>
      {text}
    </div>
  );
}

/** Отслеживает размер контейнера для SVG. */
function SizeSensor({ children, onSize }: { children: React.ReactNode; onSize: (s: { w: number; h: number }) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => onSize({ w: Math.max(300, el.clientWidth), h: Math.max(200, el.clientHeight) });
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [onSize]);
  return (
    <div ref={ref} style={{ width: "100%", height: "100%" }}>
      {children}
    </div>
  );
}

export { hoursBetween };
