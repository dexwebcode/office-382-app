// Карточка изделия «?» (порт dialogs.InfoWindow): партия, расчёт ТП,
// происхождение, все значения, журнал.

import { Modal } from "../common/Modal";
import { useApp } from "../../state/store";
import { itemPlan, calcValues } from "../../core/appLogic";
import { fmtDt } from "../../core/datetime";
import type { ItemRow } from "../../core/types";

type Tree = Array<[ItemRow, Tree]>;

function TreeView({ tree, selected }: { tree: Tree; selected: number }) {
  if (!tree.length) return <span style={{ color: "#999" }}>нет</span>;
  return (
    <ul>
      {tree.map(([it, kids]) => (
        <li key={it.id}>
          <span style={it.id === selected ? { fontWeight: 700, color: "#2F5597" } : undefined}>
            {it.number} <span style={{ color: "#888" }}>· {it.status}</span>
          </span>
          <TreeView tree={kids} selected={selected} />
        </li>
      ))}
    </ul>
  );
}

export function ItemInfoDialog() {
  const db = useApp((s) => s.db)!;
  const modal = useApp((s) => s.modal);
  const itemId = modal?.props?.itemId as number;
  const it = db.item(itemId);
  if (!it) return null;

  const batch = db.batch(it.batch_id);
  const t = db.typeRow(it.type_id);
  const vals = db.values(itemId);
  const plan = itemPlan(db, it);
  const calc = calcValues(db, it);
  const { chain, tree } = db.lineage(itemId);
  const history = db.history(it.number);
  const fields = db.fields(it.type_id);

  return (
    <Modal title={`Карточка ${it.number}`} width={640}>
      <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 10 }}>
        <div>
          <b>Партия</b>
          <div style={{ marginBottom: 8 }}>{batch?.number ?? "—"}</div>
          <b>Тип</b>
          <div style={{ marginBottom: 8 }}>{t?.name ?? "—"}</div>
          <b>Статус</b>
          <div style={{ marginBottom: 8 }}>
            <span className="status-badge" style={{ background: db.statusColor(it.status) }}>
              {it.status}
            </span>
          </div>
          <b>Расчёт ТП</b>
          <div style={{ whiteSpace: "pre-wrap", marginBottom: 8 }}>
            {plan
              ? `Начало ТП: ${fmtDt(plan.tp_start, true)}\nНачало отверждения: ${fmtDt(plan.cure_start, true)}\nСнятие: ${fmtDt(plan.cure_end, true)}\nОтверждение: ${plan.cure_hours} ч${plan.extended ? " (удлинено)" : ""}`
              : "нет данных"}
          </div>
          <b>Происхождение</b>
          <div style={{ whiteSpace: "pre-wrap" }}>
            {chain.length ? chain.map((a) => a.number).join(" ← ") + " ← " + it.number : "корень (без предков)"}
          </div>
          <div style={{ marginTop: 6 }}>
            <b>Потомки</b>
            <div className="card-tree">
              <TreeView tree={tree} selected={itemId} />
            </div>
          </div>
        </div>
        <div>
          <b>Значения</b>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "2px 12px", maxHeight: 200, overflow: "auto" }}>
            {fields.map((f) => {
              const v = vals[f.name] ?? "";
              const c = f.calc && calc[f.calc] ? ` (расч.: ${calc[f.calc]})` : "";
              return (
                <div key={f.id} style={{ fontSize: 12 }}>
                  <span style={{ color: "#666" }}>{f.name}:</span> <b>{v || "—"}</b>
                  {v ? "" : c}
                </div>
              );
            })}
          </div>
          <b style={{ display: "block", marginTop: 8 }}>Журнал</b>
          <div className="history">
            {history.length === 0 && <div style={{ padding: 6, color: "#999" }}>пусто</div>}
            {history.map((h) => (
              <div key={h.id} className="hrow">
                <span className="ts">[{h.ts?.replace("T", " ").slice(0, 19)}]</span> {h.action}
                {h.field ? ` · ${h.field}` : ""}
                {h.old || h.new ? (
                  <>
                    {" "}
                    <span style={{ color: "#a33" }}>{h.old}</span> → <span style={{ color: "#383" }}>{h.new}</span>
                  </>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      </div>
    </Modal>
  );
}
