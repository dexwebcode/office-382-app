// Скриншот приложения через headless Chrome (CDP).
import { spawn } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";

const PORT = 9335;
const URL = process.argv[2] ?? "http://127.0.0.1:5199/";
const OUT = process.argv[3] ?? "screenshot.png";
const PROFILE = "/tmp/chrome-cdp-profile3";
rmSync(PROFILE, { recursive: true, force: true });
mkdirSync(PROFILE, { recursive: true });

const chrome = spawn(
  "google-chrome",
  ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-extensions", "--window-size=1700,950", `--user-data-dir=${PROFILE}`, `--remote-debugging-port=${PORT}`, "about:blank"],
  { stdio: "ignore" },
);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  let target;
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const targets = await res.json();
      target = targets.find((t) => t.type === "page");
      if (target) break;
    } catch {}
    await sleep(500);
  }
  if (!target) throw new Error("no target");
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
    }
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const mid = ++id;
      pending.set(mid, { resolve, reject });
      ws.send(JSON.stringify({ id: mid, method, params }));
    });

  await send("Page.enable");
  await send("Page.navigate", { url: URL });
  await sleep(12000);
  // выбрать первое изделие, чтобы таблица партии заполнилась
  await send("Runtime.evaluate", {
    expression: `document.querySelector('.tile')?.dispatchEvent(new MouseEvent('click', {bubbles:true}))`,
  });
  await sleep(800);
  const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
  writeFileSync(OUT, Buffer.from(shot.data, "base64"));
  console.log("saved", OUT);
  ws.close();
  chrome.kill("SIGKILL");
  process.exit(0);
}

main().catch((e) => {
  console.error("FAIL:", e.message);
  chrome.kill("SIGKILL");
  process.exit(1);
});
