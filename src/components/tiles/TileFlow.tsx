// Поток плиток изделий по партиям (порт tile_canvas.TileFlow).

import { useEffect, useMemo, useRef, useState } from "react";
import { ALL, useApp } from "../../state/store";
import { itemPlan, substatus } from "../../core/appLogic";
import { subColor, PLAN } from "../../core/consts";
import { areaMenuItems, itemMenuItems, multiMenuItems, planMenuItems } from "../../state/menus";
import { commands } from "../../state/commands";
import type { BatchRow, ItemRow } from "../../core/types";

const CHUNK = 15;

export function TileFlow() {
  const db = useApp((s) => s.db)!;
  const version = useApp((s) => s.version);
  const currentTypeId = useApp((s) => s.currentTypeId);
  const selectedItemId = useApp((s) => s.selectedItemId);
  const multiSel = useApp((s) => s.multiSel);
  const search = useApp((s) => s.search);
  const statusFilter = useApp((s) => s.statusFilter);
  const tilesWidth = useApp((s) => s.tilesWidth);
  const selectItem = useApp((s) => s.selectItem);
  const setMultiSel = useApp((s) => s.setMultiSel);
  const openMenu = useApp((s) => s.openMenu);
  const openModal = useApp((s) => s.openModal);
  const refresh = useApp((s) => s.refresh);

  const scrollRef = useRef<HTMLDivElement>(null);
  const [limit, setLimit] = useState(CHUNK);

  const type = currentTypeId !== null ? db.typeRow(currentTypeId) : undefined;

  const batches = useMemo(() => {
    if (!type) return [];
    const out: BatchRow[] = [];
    for (const b of db.batches(type.id)) {
      const items = db.itemsByBatch(b.id).filter((it) => {
        const okStatus = statusFilter === ALL || it.status === statusFilter;
        const okSearch = !search || it.number.toUpperCase().includes(search.toUpperCase());
        return okStatus && okSearch;
      });
      if (items.length) out.push(b);
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [db, type, version, statusFilter, search]);

  const visibleBatches = useMemo(() => batches.slice(0, limit), [batches, limit]);

  // порядок плиток для Shift-диапазона
  const tileOrder = useMemo(() => {
    const ids: number[] = [];
    for (const b of visibleBatches) {
      for (const it of db.itemsByBatch(b.id).filter((x) => {
        const okStatus = statusFilter === ALL || x.status === statusFilter;
        const okSearch = !search || x.number.toUpperCase().includes(search.toUpperCase());
        return okStatus && okSearch;
      })) {
        ids.push(it.id);
      }
    }
    return ids;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visibleBatches, db, version, statusFilter, search]);

  useEffect(() => {
    setLimit(CHUNK);
  }, [currentTypeId, statusFilter, search, version]);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    if (el.scrollTop + el.clientHeight > el.scrollHeight - 200 && limit < batches.length) {
      setLimit((l) => l + CHUNK);
    }
  };

  const cols = Math.max(1, Math.floor((tilesWidth - 20) / 103));

  const click = (e: React.MouseEvent, id: number, batch: BatchRow) => {
    e.stopPropagation();
    const st = useApp.getState();
    if (e.shiftKey && st.selectedItemId !== null) {
      const cur = tileOrder;
      const a = cur.indexOf(st.selectedItemId);
      const b = cur.indexOf(id);
      if (a !== -1 && b !== -1) {
        const lo = Math.min(a, b);
        const hi = Math.max(a, b);
        setMultiSel(cur.slice(lo, hi + 1));
        selectItem(id);
        return;
      }
    }
    if (e.ctrlKey || e.metaKey) {
      const set = new Set(st.multiSel.length ? st.multiSel : [st.selectedItemId!].filter(Boolean));
      if (set.has(id)) set.delete(id);
      else set.add(id);
      setMultiSel([...set]);
      selectItem(id);
      return;
    }
    selectItem(id);
    void batch;
  };

  const dblClick = (id: number) => {
    openModal({ kind: "itemInfo", props: { itemId: id } });
  };

  const contextMenu = (e: React.MouseEvent, id: number) => {
    e.preventDefault();
    e.stopPropagation();
    const d = useApp.getState().db!;
    const it = d.item(id);
    if (!it) return;
    if (it.status === PLAN) {
      openMenu({ x: e.clientX, y: e.clientY, kind: "plan", itemId: id, extra: planMenuItems(it.batch_id, id) });
      return;
    }
    const sel = useApp.getState().multiSel.length ? useApp.getState().multiSel : [id];
    if (sel.length > 1 && sel.includes(id)) {
      openMenu({ x: e.clientX, y: e.clientY, kind: "item", itemId: id, extra: multiMenuItems(sel, it.status) });
      return;
    }
    selectItem(id);
    openMenu({ x: e.clientX, y: e.clientY, kind: "item", itemId: id, extra: itemMenuItems(id) });
  };

  const areaMenu = (e: React.MouseEvent, batchId: number | null) => {
    e.preventDefault();
    const ids = useApp.getState().multiSel.length
      ? useApp.getState().multiSel
      : useApp.getState().selectedItemId !== null
        ? [useApp.getState().selectedItemId]
        : [];
    if (ids.length) {
      openMenu({ x: e.clientX, y: e.clientY, kind: "area", itemId: null, extra: areaMenuItems(batchId) });
    } else {
      openMenu({ x: e.clientX, y: e.clientY, kind: "area", itemId: null, extra: areaMenuItems(batchId) });
    }
  };

  if (!type) {
    return (
      <div className="tiles-scroll">
        <div className="tiles-hint">Выберите проект или создайте тип изделия.</div>
      </div>
    );
  }

  return (
    <div className="tiles-scroll" ref={scrollRef} onScroll={onScroll} onContextMenu={(e) => areaMenu(e, null)}>
      <div className="tiles-inner">
        {visibleBatches.map((b) => {
          const items = db
            .itemsByBatch(b.id)
            .filter((it) => {
              const okStatus = statusFilter === ALL || it.status === statusFilter;
              const okSearch = !search || it.number.toUpperCase().includes(search.toUpperCase());
              return okStatus && okSearch;
            })
            .sort((a, b2) => (a.status === PLAN ? -1 : 1) - (b2.status === PLAN ? -1 : 1) || a.number.localeCompare(b2.number));
          return (
            <div key={b.id} onContextMenu={(e) => areaMenu(e, b.id)}>
              <div className="batch-head">
                <span>{b.number}</span>
                <span className="sub">
                  {b.recipe ? `марка: ${b.recipe}` : ""}
                  {b.cure_hours ? ` · отв. ${b.cure_hours} ч` : ""}
                </span>
              </div>
              <div className="tile-row">
                {items.map((it) => (
                  <TileView
                    key={it.id}
                    it={it}
                    batch={b}
                    selected={selectedItemId === it.id}
                    multi={multiSel.includes(it.id)}
                    onClick={(e) => click(e, it.id, b)}
                    onDouble={() => dblClick(it.id)}
                    onContext={(e) => contextMenu(e, it.id)}
                  />
                ))}
              </div>
            </div>
          );
        })}
        {batches.length === 0 && <div className="tiles-hint">Нет изделий по текущему фильтру.</div>}
        {limit < batches.length && <div className="tiles-hint">Прокрутите вниз — подгрузится ещё…</div>}
      </div>
      <span style={{ display: "none" }}>{cols}</span>
    </div>
  );
}

function TileView({
  it,
  batch,
  selected,
  multi,
  onClick,
  onDouble,
  onContext,
}: {
  it: ItemRow;
  batch: BatchRow;
  selected: boolean;
  multi: boolean;
  onClick: (e: React.MouseEvent) => void;
  onDouble: () => void;
  onContext: (e: React.MouseEvent) => void;
}) {
  const db = useApp.getState().db!;
  const plan = itemPlan(db, it);
  const sub = substatus(db, it, plan);
  const vals = db.values(it.id);
  const fields = db.fields(it.type_id).filter((f) => f.on_tile);
  const shortNum = it.number.startsWith(batch.number + ".") ? it.number.slice(batch.number.length) : it.number;
  const kids = db.children(it.id);
  const parent = it.parent_id ? db.item(it.parent_id) : undefined;
  const color = db.statusColor(it.status);

  return (
    <div
      className={`tile${selected || multi ? " selected" : ""}`}
      style={{ background: color }}
      onClick={onClick}
      onDoubleClick={onDouble}
      onContextMenu={onContext}
      title={`${it.number} — ${it.status}`}
    >
      <div className="num">{shortNum}</div>
      <div className="sub" style={{ color: subColor(sub) }}>{sub}</div>
      {fields.map((f) => (
        <div key={f.id} className="field">
          {f.name}: <b>{vals[f.name] || "—"}</b>
        </div>
      ))}
      <div className="links">
        {parent ? <span>← {parent.number}</span> : ""}
        {kids.length ? <span> → {kids.length} шт.</span> : ""}
      </div>
      {!!it.in_work && <span className="inwork" title="В работе">⚒</span>}
    </div>
  );
}
