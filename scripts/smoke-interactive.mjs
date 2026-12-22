// Интерактивный смоук-тест: клики, меню, смена статуса, графики (CDP).
import { spawn } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";

const PORT = 9334;
const URL = "http://127.0.0.1:5199/";
const PROFILE = "/tmp/chrome-cdp-profile2";
rmSync(PROFILE, { recursive: true, force: true });
mkdirSync(PROFILE, { recursive: true });

const chrome = spawn(
  "google-chrome",
  ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-extensions", `--user-data-dir=${PROFILE}`, `--remote-debugging-port=${PORT}`, "about:blank"],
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
  const ws = new WebSocket(await getTarget());
  let id = 0;
  const pending = new Map();
  const errors = [];
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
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
  const evalJs = async (expression) => {
    const r = await send("Runtime.evaluate", {
      expression: `(async () => { ${expression} })()`,
      returnByValue: true,
      awaitPromise: true,
    });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? "eval failed");
    return r.result?.value;
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Page.navigate", { url: URL });
  await sleep(10000);

  const step = async (name, expr) => {
    try {
      const v = await evalJs(expr);
      console.log(`✓ ${name}:`, JSON.stringify(v));
      return v;
    } catch (e) {
      console.log(`✗ ${name}: ${e.message}`);
      return null;
    }
  };

  await step("клик по первой плитке -> таблица партии", `
    document.querySelector('.tile').dispatchEvent(new MouseEvent('click', {bubbles:true}));
    await new Promise(r=>setTimeout(r,400));
    return ({rows: document.querySelectorAll('table.data tbody tr').length,
      title: document.querySelector('.table-title')?.textContent ?? ''})
  `);

  await step("двойной клик -> карточка изделия", `
    document.querySelector('.tile').dispatchEvent(new MouseEvent('dblclick', {bubbles:true}));
    await new Promise(r=>setTimeout(r,300));
    return ({card: !!document.querySelector('.modal'), head: document.querySelector('.modal-head')?.textContent ?? ''})
  `);

  await step("закрыть карточку (Esc)", `
    window.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'}));
    await new Promise(r=>setTimeout(r,200));
    return ({open: !!document.querySelector('.modal')})
  `);

  await step("ПКМ по плитке -> контекстное меню", `
    document.querySelector('.tile').dispatchEvent(new MouseEvent('contextmenu', {bubbles:true, clientX:300, clientY:300}));
    await new Promise(r=>setTimeout(r,200));
    return ({menu: !!document.querySelector('.ctx-menu'),
      items: Array.from(document.querySelectorAll('.ctx-menu .item')).map(i=>i.textContent.trim()).slice(0,8)})
  `);

  await step("закрыть меню", `
    window.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'}));
    await new Promise(r=>setTimeout(r,150));
    return ({menu: !!document.querySelector('.ctx-menu')})
  `);

  await step("＋ В план добавляет партию", `
    const before = document.querySelectorAll('.tile').length;
    document.querySelector('.plan-bar .btn').click();
    await new Promise(r=>setTimeout(r,400));
    return ({before, after: document.querySelectorAll('.tile').length, toast: document.querySelector('.toast')?.textContent ?? ''})
  `);

  await step("переключить проект на Лунь", `
    Array.from(document.querySelectorAll('.project-btn')).find(b=>b.textContent.trim()==='Лунь').click();
    await new Promise(r=>setTimeout(r,300));
    return ({tiles: document.querySelectorAll('.tile').length, batches: document.querySelectorAll('.batch-head').length})
  `);

  await step("гистограмма переключается", `
    Array.from(document.querySelectorAll('.mode button')).find(b=>b.textContent.includes('Гистограмма')).click();
    await new Promise(r=>setTimeout(r,300));
    return ({svg: !!document.querySelector('.chart-svg')})
  `);

  await step("Гантт переключается", `
    Array.from(document.querySelectorAll('.mode button')).find(b=>b.textContent.includes('Гантт')).click();
    await new Promise(r=>setTimeout(r,300));
    return ({svg: !!document.querySelector('.chart-svg'), bars: document.querySelectorAll('.chart-svg rect').length})
  `);

  await step("настройки открываются", `
    Array.from(document.querySelectorAll('.toolbar .btn')).find(b=>b.textContent.includes('Настройки')).click();
    await new Promise(r=>setTimeout(r,300));
    return ({open: !!document.querySelector('.modal'), head: document.querySelector('.modal-head')?.textContent ?? ''})
  `);

  await step("Esc закрывает настройки", `
    window.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'}));
    await new Promise(r=>setTimeout(r,200));
    return ({open: !!document.querySelector('.modal')})
  `);

  await step("Типы 🔒 спрашивает пароль; неверный -> отказ", `
    Array.from(document.querySelectorAll('.toolbar .btn')).find(b=>b.textContent.includes('Типы')).click();
    await new Promise(r=>setTimeout(r,300));
    const head = document.querySelector('.modal-head')?.textContent ?? '';
    const input = document.querySelector('.modal input[type=password]');
    if (input) {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
      setter.call(input, '0000');
      input.dispatchEvent(new Event('input', {bubbles:true}));
      await new Promise(r=>setTimeout(r,100));
      document.querySelector('.modal .btn.primary').click();
      await new Promise(r=>setTimeout(r,400));
    }
    return ({head, stillOpen: !!document.querySelector('.modal'), errText: document.querySelector('.modal .warn')?.textContent ?? ''})
  `);

  await step("верный пароль 1234 -> редактор типов", `
    const input = document.querySelector('.modal input[type=password]');
    if (!input) return ({skip:true});
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    setter.call(input, '1234');
    input.dispatchEvent(new Event('input', {bubbles:true}));
    await new Promise(r=>setTimeout(r,100));
    document.querySelector('.modal .btn.primary').click();
    await new Promise(r=>setTimeout(r,600));
    return ({head: document.querySelector('.modal-head')?.textContent ?? ''})
  `);

  await step("закрыть редактор типов", `
    window.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'}));
    await new Promise(r=>setTimeout(r,200));
    return ({open: !!document.querySelector('.modal')})
  `);

  console.log("consoleErrors:", JSON.stringify(errors.slice(0, 5)));
  ws.close();
  chrome.kill("SIGKILL");
  process.exit(errors.length ? 2 : 0);
}

main().catch((e) => {
  console.error("SMOKE FAIL:", e.message);
  chrome.kill("SIGKILL");
  process.exit(1);
});
