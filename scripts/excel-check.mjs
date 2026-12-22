// Проверка экспорта/импорта Excel (round-trip) через CDP.
import { spawn } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";
const PORT = 9336;
const URL = "http://127.0.0.1:5199/";
const PROFILE = "/tmp/chrome-cdp-profile4";
rmSync(PROFILE, { recursive: true, force: true });
mkdirSync(PROFILE, { recursive: true });
const chrome = spawn(
  "google-chrome",
  ["--headless=new", "--no-sandbox", "--disable-gpu", `--user-data-dir=${PROFILE}`, `--remote-debugging-port=${PORT}`, "about:blank"],
  { stdio: "ignore" },
);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws;
let id = 0;
const pending = new Map();
async function main() {
  let t;
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const a = await r.json();
      t = a.find((x) => x.type === "page");
      if (t) break;
    } catch {}
    await sleep(500);
  }
  ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const { resolve, reject } = pending.get(m.id);
      pending.delete(m.id);
      m.error ? reject(new Error(m.error.message)) : resolve(m.result);
    }
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const mid = ++id;
      pending.set(mid, { resolve, reject });
      ws.send(JSON.stringify({ id: mid, method, params }));
    });
  const evalJs = async (expression) => {
    const r = await send("Runtime.evaluate", {
      expression: `(async()=>{${expression}})()`,
      returnByValue: true,
      awaitPromise: true,
    });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? "eval");
    return r.result?.value;
  };
  await send("Page.enable");
  await send("Page.navigate", { url: URL });
  await sleep(10000);
  const out = await evalJs(`
    const m = await import('/src/db/excel.ts');
    const st = await import('/src/state/store.ts');
    const db = st.useApp.getState().db;
    const bytes = m.exportWorkbook(db);
    const { buildEmptyDatabase } = await import('/src/db/database.ts');
    const fresh = await buildEmptyDatabase();
    const buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    const report = m.importWorkbook(fresh, buf, (l)=>console.log('[imp]',l));
    return { xlsxBytes: bytes.length, imported: report.byType, linked: report.linked, itemsAfter: fresh.items().length, typesAfter: fresh.types().map(t=>t.name) };
  `);
  console.log(JSON.stringify(out, null, 2));
  ws.close();
  chrome.kill("SIGKILL");
  process.exit(0);
}
main().catch((e) => {
  console.error("FAIL:", e.message);
  chrome.kill("SIGKILL");
  process.exit(1);
});
