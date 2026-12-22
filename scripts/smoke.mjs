// Смоук-тест: headless Chrome через CDP (Node WebSocket).
import { spawn } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";

const PORT = 9333;
const URL = process.argv[2] ?? "http://127.0.0.1:5199/";
const PROFILE = "/tmp/chrome-cdp-profile";
rmSync(PROFILE, { recursive: true, force: true });
mkdirSync(PROFILE, { recursive: true });

const chrome = spawn(
  "google-chrome",
  [
    "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-extensions",
    `--user-data-dir=${PROFILE}`, `--remote-debugging-port=${PORT}`, "about:blank",
  ],
  { stdio: "ignore" },
);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getTarget() {
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const targets = await res.json();
      const page = targets.find((t) => t.type === "page");
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(500);
  }
  throw new Error("target not found");
}

async function main() {
  const wsUrl = await getTarget();
  const ws = new WebSocket(wsUrl);
  let id = 0;
  const pending = new Map();
  const errors = [];
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = reject;
  });
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message));
      else resolve(msg.result);
    } else if (msg.method === "Runtime.exceptionThrown") {
      errors.push(msg.params.exceptionDetails?.exception?.description ?? "exception");
    } else if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") {
      errors.push(msg.params.args.map((a) => a.value ?? a.description ?? "").join(" "));
    }
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const mid = ++id;
      pending.set(mid, { resolve, reject });
      ws.send(JSON.stringify({ id: mid, method, params }));
    });

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Page.navigate", { url: URL });
  await sleep(12000); // ждём загрузку seed и рендер

  const evalJs = (expression) =>
    send("Runtime.evaluate", { expression, returnByValue: true }).then((r) => r.result?.value);

  const out = {};
  out.title = await evalJs("document.title");
  out.bodyLen = await evalJs("document.body.innerHTML.length");
  out.tiles = await evalJs("document.querySelectorAll('.tile').length");
  out.projects = await evalJs("Array.from(document.querySelectorAll('.project-btn')).map(b=>b.textContent.trim()).join(',')");
  out.batchHeads = await evalJs("document.querySelectorAll('.batch-head').length");
  out.tableRows = await evalJs("document.querySelectorAll('table.data tbody tr').length");
  out.statsButtons = await evalJs("Array.from(document.querySelectorAll('.mode button')).map(b=>b.textContent.trim()).join(',')");
  out.chartExists = await evalJs("!!document.querySelector('.chart-svg')");
  out.toast = await evalJs("document.querySelector('.toast')?.textContent ?? ''");
  out.storageSaved = await evalJs("(localStorage.getItem('item_reg_db_v1')||'').length");
  console.log(JSON.stringify(out, null, 2));
  console.log("consoleErrors:", JSON.stringify(errors.slice(0, 10)));
  ws.close();
  chrome.kill("SIGKILL");
  process.exit(errors.length ? 2 : 0);
}

main().catch((e) => {
  console.error("SMOKE FAIL:", e.message);
  chrome.kill("SIGKILL");
  process.exit(1);
});
