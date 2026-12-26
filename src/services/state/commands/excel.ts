import { useApp } from "../store";
import { downloadWorkbook, importWorkbook } from "../../../db/excel";
import { getDb, applyHolidaysFromSettings } from "./shared";

export async function importExcel(file: File) {
  const db = getDb();
  const st = useApp.getState();
  const buf = await file.arrayBuffer();
  const report = importWorkbook(db, buf, (line) => console.log("[import]", line));
  applyHolidaysFromSettings();
  st.refresh();
  const total = Object.values(report.byType).reduce((a, b) => a + b, 0);
  st.showToast(`Импорт завершён: новых изделий ${total}, связей деления ${report.linked}`);
}

export function exportExcel() {
  downloadWorkbook(getDb());
  useApp.getState().showToast("Экспорт в Excel готов");
}