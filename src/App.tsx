import { useEffect, useRef, useState } from "react";

import { useApp, wirePersistence } from "./services/state/store";
import { loadFromStorage, createDatabase, saveToStorage } from "./db/persistence";
import { applyHolidaysFromSettings } from "./services/state/commands/shared";
import { Toolbar, ProjectSwitcher } from "./components/Toolbar";
import { PlanBar } from "./components/PlanBar";
import { TileFlow } from "./components/tiles/TileFlow";
import { StatsPanel } from "./components/stats/StatsPanel";
import { ItemTabs } from "./components/table/ItemTabs";
import { ContextMenu } from "./components/common/ContextMenu";
import { Dialogs } from "./components/dialogs/Dialogs";

export default function App() {
  const ready = useApp((s) => s.ready);
  const version = useApp((s) => s.version);
  const toast = useApp((s) => s.toast);
  const clearToast = useApp((s) => s.clearToast);
  const tilesWidth = useApp((s) => s.tilesWidth);
  const setTilesWidth = useApp((s) => s.setTilesWidth);
  const statsHeight = useApp((s) => s.statsHeight);
  const setStatsHeight = useApp((s) => s.setStatsHeight);
  const db = useApp((s) => s.db);

  const [vDrag, setVDrag] = useState(false);
  const [hDrag, setHDrag] = useState(false);
  const toastTimer = useRef<number | undefined>(undefined);

  // загрузка базы
  useEffect(() => {
    (async () => {
      if (useApp.getState().db) return;
      let database = loadFromStorage();
      if (!database) database = await createDatabase(true); // первое открытие — реальные данные оригинала
      wirePersistence(database);
      useApp.getState().init(database);
      saveToStorage(database);
      applyHolidaysFromSettings();
      const types = database.types();
      if (types.length) useApp.getState().setCurrentType(types[0].id);
    })();
  }, []);

  useEffect(() => {
    if (toast) {
      window.clearTimeout(toastTimer.current);
      toastTimer.current = window.setTimeout(clearToast, 3500);
    }
  }, [toast, clearToast]);

  // разделители
  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (vDrag) {
        const w = Math.min(window.innerWidth * 0.62, Math.max(260, e.clientX - 20));
        setTilesWidth(w);
      }
      if (hDrag) {
        const h = Math.min(window.innerHeight - 220, Math.max(180, window.innerHeight - e.clientY - 60));
        setStatsHeight(h);
      }
    };
    const onUp = () => {
      setVDrag(false);
      setHDrag(false);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [vDrag, hDrag, setTilesWidth, setStatsHeight]);

  void version;
  void db;

  if (!ready) {
    return <div style={{ padding: 40, color: "#666" }}>Загрузка базы…</div>;
  }

  return (
    <div className="app">
      <Toolbar />
      <ProjectSwitcher />
      <div className="main">
        <div className="left-pane" style={{ width: tilesWidth }}>
          <PlanBar />
          <TileFlow />
        </div>
        <div
          className={`sash-v${vDrag ? " dragging" : ""}`}
          onMouseDown={(e) => {
            e.preventDefault();
            setVDrag(true);
          }}
        />
        <div className="right-pane">
          <div style={{ height: statsHeight, display: "flex", flexDirection: "column" }}>
            <StatsPanel />
          </div>
          <div
            className={`sash-h${hDrag ? " dragging" : ""}`}
            onMouseDown={(e) => {
              e.preventDefault();
              setHDrag(true);
            }}
          />
          <ItemTabs />
        </div>
      </div>
      <ContextMenu />
      <Dialogs />
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
