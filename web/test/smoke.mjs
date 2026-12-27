// Drives headless Chrome over the DevTools protocol against site/index.html and prints what it
// saw: the pre-filled HTML against what the wasm writes, the three presets, the view modes, orbit
// and zoom, the benchmark tabs, a search of your own files, the agent loop (plays by itself on
// screen, rests off screen, waits for a press under reduced motion), a scroll through the whole
// page, the trailer, light and dark mode, every request and every console error. Screenshots go to
// web/build/smoke/.
// Exit status 0 when every check passes. Every browser call has a deadline, so it cannot hang.
// Usage, from anywhere: node web/test/smoke.mjs [url] [width] [height] [port]
// With no url it opens site/index.html from file://. Chrome is taken from $CHROME or its usual
// place on macOS.
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const url = process.argv[2] || pathToFileURL(path.join(root, "site", "index.html")).href;
const width = Number(process.argv[3] || 1280), height = Number(process.argv[4] || 900);
const port = process.argv[5] || "9351";
mkdirSync(path.join(root, "web", "build", "smoke"), { recursive: true });
const out = path.join(root, "web", "build", "smoke", (url.startsWith("file:") ? "file" : "http") + "_" + width);
const fails = [];
const must = (ok, what) => { if (!ok) fails.push(what); };
const prof = out + "_prof";
rmSync(prof, { recursive: true, force: true });
mkdirSync(prof, { recursive: true });
const chrome = spawn(process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  "--headless=new", "--remote-debugging-port=" + port, "--user-data-dir=" + prof, "--no-first-run",
  "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars", "--window-size=" + width + "," + height,
  "about:blank",
], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const say = (k, v) => console.log(k + ": " + (typeof v === "string" ? v : JSON.stringify(v)));

let ws, nextId = 1;
const waiting = new Map();
const errors = [], consoleLines = [], requests = [];
async function connect() {
  for (let i = 0; i < 60; i++) {
    try {
      const list = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
      const page = list.find((t) => t.type === "page");
      if (page) { ws = new WebSocket(page.webSocketDebuggerUrl); break; }
    } catch (e) { /* not up yet */ }
    await sleep(150);
  }
  if (!ws) throw new Error("Chrome did not come up");
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.id && waiting.has(msg.id)) { const w = waiting.get(msg.id); waiting.delete(msg.id); msg.error ? w.rej(new Error(msg.error.message)) : w.res(msg.result); return; }
    if (msg.method === "Runtime.exceptionThrown") errors.push("exception: " + (msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text));
    if (msg.method === "Runtime.consoleAPICalled") { const t = msg.params.args.map((a) => a.value ?? a.description).join(" "); consoleLines.push(msg.params.type + ": " + t); if (msg.params.type === "error") errors.push("console.error: " + t); }
    if (msg.method === "Log.entryAdded") { consoleLines.push("log " + msg.params.entry.level + ": " + msg.params.entry.text + " " + (msg.params.entry.url || "")); if (msg.params.entry.level === "error") errors.push("log error: " + msg.params.entry.text + " " + (msg.params.entry.url || "")); }
    if (msg.method === "Network.requestWillBeSent") requests.push(msg.params.request.url);
  };
}
const send = (method, params = {}, ms = 20000) => new Promise((res, rej) => {
  const id = nextId++;
  const late = setTimeout(() => { waiting.delete(id); rej(new Error(method + " did not answer within " + ms + " ms")); }, ms);
  waiting.set(id, { res: (v) => { clearTimeout(late); res(v); }, rej: (e) => { clearTimeout(late); rej(e); } });
  ws.send(JSON.stringify({ id, method, params }));
});
const phone = width < 600;
const metrics = (deviceScaleFactor) => send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor, mobile: phone });
const ev = async (expr) => {
  const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error("evaluate failed: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
};
const until = async (expr, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await ev(expr)) return true; await sleep(60); } return false; };
// Shots taller than the window are made at scale 1. Chrome never answers a capture whose surface
// reaches about 64 MiB, which the phone page does at scale 2 (780 x 21,754 pixels); the page itself
// keeps running at full frame rate meanwhile, so this is a limit of the capture, not of the page.
const shot = async (name, full, clip) => {
  if (full && phone) { await metrics(1); await sleep(200); }
  try {
    const r = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: !!full, ...(clip ? { clip } : {}) });
    writeFileSync(out + "_" + name + ".png", Buffer.from(r.data, "base64"));
  } finally {
    if (full && phone) { await metrics(2); await sleep(200); }
  }
};
const panel = () => ev(`(function(){
  var rows = [].map.call(document.querySelectorAll("#dev tbody tr"), function (tr) { return [].map.call(tr.cells, function (c) { return c.textContent; }).join(" | "); });
  var c = document.getElementById("view"), g = c.getContext("2d"), d = g.getImageData(0, 0, c.width, c.height).data, n = 0;
  for (var i = 3; i < d.length; i += 4) if (d[i]) n++;
  return { title: document.getElementById("scene-title").textContent, rmsd: document.getElementById("st-rmsd").textContent, cacb: document.getElementById("st-cacb").textContent,
    matched: document.getElementById("st-matched").textContent, time: document.getElementById("engine-time").textContent, meta: document.getElementById("scene-meta").textContent,
    legend: document.getElementById("legend-query").textContent + " / " + document.getElementById("legend-hit").textContent,
    hits: document.querySelectorAll("#hits .hit-btn").length, hitsHidden: document.getElementById("hits").hidden, rowCount: rows.length, rows: rows.slice(0, 4), canvas: c.width + "x" + c.height, paintedPixels: n,
    badge: document.getElementById("wasm-badge").textContent, badgeState: document.getElementById("wasm-badge").getAttribute("data-state"), status: document.getElementById("status").textContent };
})()`);
const PRE = `[].map.call(document.querySelectorAll("#dev tbody tr"), function (tr) { return [].map.call(tr.cells, function (c) { return c.textContent + (c.className ? "[" + c.className + "]" : ""); }).join(" | "); }).join(" ; ") + " ## " + ["st-rmsd","st-cacb","st-matched","scene-title","scene-note","legend-query","legend-hit","scene-meta"].map(function (i) { return document.getElementById(i).textContent; }).join(" ## ")`;

try {
  await connect();
  await send("Runtime.enable"); await send("Log.enable"); await send("Network.enable"); await send("Page.enable");
  await metrics(phone ? 2 : 1);
  // The HTML as served, before any script: a first pass with scripting off.
  await send("Emulation.setScriptExecutionDisabled", { value: true });
  await send("Page.navigate", { url });
  await sleep(700);
  const r0 = await send("Runtime.evaluate", { expression: PRE, returnByValue: true });
  const before = r0.result.value;
  await send("Emulation.setScriptExecutionDisabled", { value: false });
  requests.length = 0; errors.length = 0; consoleLines.length = 0;
  await send("Page.navigate", { url });
  const ok = await until(`window.GREP3D_PAGE && (window.GREP3D_PAGE.engine === "ready" || window.GREP3D_PAGE.engine === "error")`);
  say("engine reached a final state", ok);
  must(ok && await ev(`window.GREP3D_PAGE.engine`) === "ready", "the wasm engine is ready");
  await sleep(500);
  const after = await ev(PRE);
  say("pre-filled HTML equals what the wasm wrote", before === after);
  must(before === after, "pre-filled HTML equals what the wasm wrote");
  if (before !== after) { say("  html", before); say("  wasm", after); } else say("  both", after);
  say("GREP3D_PAGE", await ev(`JSON.stringify(window.GREP3D_PAGE)`));
  say("paint entries", await ev(`JSON.stringify(performance.getEntriesByType("paint").map(function (p) { return [p.name, Math.round(p.startTime * 10) / 10]; }))`));
  say("navigation", await ev(`(function(){ var n = performance.getEntriesByType("navigation")[0]; return JSON.stringify({ responseEnd: Math.round(n.responseEnd), domInteractive: Math.round(n.domInteractive), domContentLoaded: Math.round(n.domContentLoadedEventEnd), load: Math.round(n.loadEventEnd) }); })()`));
  say("convergent (live)", await panel());
  await shot("top");

  for (const key of ["imatinib", "zinc"]) {
    const title = await ev(`document.getElementById("scene-title").textContent`);
    await ev(`document.querySelector('.preset-btn[data-preset="${key}"]').click()`);
    await until(`document.getElementById("scene-title").textContent !== ${JSON.stringify(title)} && document.querySelector('.preset-btn[data-preset="${key}"]').getAttribute("aria-pressed") === "true"`);
    await sleep(500);
    const seen = await panel();
    say(key, seen);
    must(seen.rowCount > 0 && seen.paintedPixels > 1000 && seen.badgeState === "ready", key + " preset shows rows and a picture");
    await ev(`document.getElementById("workbench").scrollIntoView()`);
    await sleep(200);
    await shot(key);
  }
  if (await ev(`document.querySelectorAll("#hits .hit-btn").length`) > 2) {
    say("zinc hit list", await ev(`[].map.call(document.querySelectorAll("#hits .hit-btn"), function (b) { return b.textContent; }).join(" ; ")`));
    await ev(`document.querySelectorAll("#hits .hit-btn")[2].click()`);
    await sleep(300);
    const p = await panel();
    say("zinc, third hit picked", { rmsd: p.rmsd, rows: p.rows, pressed: await ev(`[].map.call(document.querySelectorAll("#hits .hit-btn"), function (b) { return b.getAttribute("aria-pressed"); }).join(",")`) });
  }
  const b0 = await ev(`document.getElementById("scene-title").textContent`);
  await ev(`document.querySelector('.preset-btn[data-preset="convergent"]').click()`);
  await until(`document.getElementById("scene-title").textContent !== ${JSON.stringify(b0)}`);
  await sleep(300);
  for (const v of ["atoms", "stubs", "context"]) {
    await ev(`document.querySelector('.view-btn[data-view="${v}"]').click()`);
    await sleep(250);
    const p = await panel();
    say("view " + v, { painted: p.paintedPixels, pressed: await ev(`[].map.call(document.querySelectorAll(".view-btn"), function (b) { return b.getAttribute("data-view") + "=" + b.getAttribute("aria-pressed"); }).join(",")`) });
    if (v !== "context") await shot("view_" + v);
  }
  // Orbit by pointer and zoom by button: the picture has to change, then hold still.
  const sig = () => ev(`(function(){ var c = document.getElementById("view"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data, s = 0; for (var i = 0; i < d.length; i += 97) s = (s * 31 + d[i]) >>> 0; return s; })()`);
  await ev(`document.getElementById("workbench").scrollIntoView()`);
  const box = await ev(`(function(){ var r = document.getElementById("view").getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: box.x, y: box.y, button: "left", clickCount: 1 });
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: box.x, y: box.y, button: "left", clickCount: 1 });
  await sleep(300);
  const s1 = await sig();
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: box.x, y: box.y, button: "left", clickCount: 1 });
  for (let i = 1; i <= 8; i++) await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: box.x + i * 12, y: box.y + i * 4, button: "left", buttons: 1 });
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: box.x + 96, y: box.y + 32, button: "left", clickCount: 1 });
  await sleep(300);
  const s2 = await sig();
  await ev(`document.getElementById("zoom-in").click()`);
  await sleep(300);
  const s3 = await sig();
  await sleep(600);
  const s4 = await sig();
  await ev(`document.getElementById("zoom-reset").click()`);
  say("orbit changed the picture", s1 !== s2);
  say("zoom changed the picture", s2 !== s3);
  say("picture holds still after interaction", s3 === s4);
  must(s1 !== s2, "orbit changes the picture");
  must(s2 !== s3, "zoom changes the picture");

  // Benchmark tabs.
  must(await ev(`!document.getElementById("bench-human").hidden && document.getElementById("bench-crystal").hidden && document.getElementById("bench-holo").hidden`), "the human proteome tab is the one open on load");
  say("bench panels on load", await ev(`[].map.call(document.querySelectorAll("#benchmarks .panel"), function (p) { return p.id + (p.hidden ? " hidden" : " shown"); }).join(", ")`));
  for (const t of ["tab-human", "tab-crystal", "tab-holo"]) {
    await ev(`document.getElementById("${t}").click()`);
    await sleep(250);
    say("after " + t, await ev(`[].map.call(document.querySelectorAll("#benchmarks .panel"), function (p) { return p.id + (p.hidden ? " hidden" : " shown"); }).join(", ")`));
    await shot(t, true);
  }
  await ev(`document.getElementById("tab-human").click()`);
  await ev(`document.querySelector('.cmd-tabs button[data-cmd="mcp"]').click()`);
  say("hero command after picking claude mcp", await ev(`document.getElementById("hero-cmd").textContent`));
  await ev(`document.querySelector('.cmd-tabs button[data-cmd="tui"]').click()`);

  // Own files: the full 1CSE triad against the full 1SGT file.
  {
    await ev(`document.getElementById("own").open = true`);
    const doc = await send("DOM.getDocument", { depth: 0 });
    for (const [slot, file] of [["query", "1CSE.cif"], ["target", "1SGT.cif"]]) {
      const node = await send("DOM.querySelector", { nodeId: doc.root.nodeId, selector: "#own-" + slot });
      await send("DOM.setFileInputFiles", { nodeId: node.nodeId, files: [path.join(root, "web/data", file)] });
      await until(`/residues/.test(document.getElementById("own-${slot}-info").textContent)`, 8000);
      say("own " + slot, await ev(`document.getElementById("own-${slot}-info").textContent`));
    }
    const t1 = await ev(`document.getElementById("scene-title").textContent`);
    await ev(`(function(){ var i = document.getElementById("own-residues"); i.value = "E:32,E:64,E:221"; document.getElementById("own-run").click(); })()`);
    await until(`document.getElementById("scene-title").textContent !== ${JSON.stringify(t1)}`, 8000);
    await sleep(300);
    const mine = await panel();
    say("own search", mine);
    must(mine.rmsd === "0.849 Å" && mine.matched === "3 / 3", "own-file search finds the triad at 0.849 Å");
    say("own message", await ev(`document.getElementById("own-msg").textContent`));
    await ev(`(function(){ var i = document.getElementById("own-residues"); i.value = "Z:1"; document.getElementById("own-run").click(); })()`);
    await sleep(600);
    say("own search with a residue that is not there", await ev(`document.getElementById("own-msg").textContent + " ## class " + document.getElementById("own-msg").className + " ## status " + document.getElementById("status").textContent`));
    await ev(`document.getElementById("own").scrollIntoView()`);
    await sleep(200);
    await shot("own");
    await ev(`document.getElementById("own").open = false; document.querySelector('.preset-btn[data-preset="convergent"]').click()`);
    await sleep(600);
  }
  await ev(`window.scrollTo(0, 0)`);
  await sleep(300);
  // The agents section: present, complete and inside the page width. Other tools are named only in
  // the benchmarks section and in the two hero figures that are comparisons.
  const agents = JSON.parse(await ev(`(function () {
    var s = document.getElementById("agents");
    if (!s) return JSON.stringify({ found: false });
    var text = s.textContent, box = s.getBoundingClientRect(), wide = [];
    [].forEach.call(s.querySelectorAll("*"), function (el) {
      var r = el.getBoundingClientRect();
      if (r.width && (r.right > box.right + 0.5 || r.left < box.left - 0.5) && !el.closest("pre")) wide.push(el.tagName + "." + el.className);
    });
    var outside = document.body.cloneNode(true), bench = outside.querySelector("#benchmarks");
    if (bench) bench.remove();
    [].forEach.call(outside.querySelectorAll(".hero .kpi-label"), function (el) { el.remove(); });
    [].forEach.call(outside.querySelectorAll("script"), function (el) { el.remove(); });
    return JSON.stringify({
      found: true,
      tools: /search_ligand_pocket/.test(text) && /audit_dataset_split/.test(text),
      figures: /"total_hits": 281/.test(text) && /"leaked_sites": 7/.test(text),
      after: s.previousElementSibling && s.previousElementSibling.id, before: s.nextElementSibling && s.nextElementSibling.id,
      nav: !!document.querySelector('.topnav a[href="#agents"]'),
      columns: getComputedStyle(s.querySelector(".agents-flow")).gridTemplateColumns.split(" ").length,
      wide: wide, namesElsewhere: (outside.textContent.match(/Folddisco|Foldseek/g) || []).length });
  })()`));
  say("agents section", agents);
  must(agents.found && agents.tools && agents.figures, "the agents section shows both tool names and its figures");
  must(agents.after === "workbench" && agents.before === "trailer" && agents.nav, "the agents section sits between the playground and the trailer and is in the nav");
  must(agents.columns === (width > 860 ? 2 : 1), "the agents section has " + (width > 860 ? "two columns" : "one column") + " at this width");
  must(agents.wide && agents.wide.length === 0, "nothing in the agents section is wider than the section");
  must(agents.namesElsewhere === 0, "no competitor is named outside the benchmarks section and the hero figures");
  const clip = JSON.parse(await ev(`(function () { var r = document.getElementById("agents").getBoundingClientRect(); return JSON.stringify({ x: 0, y: r.top + window.scrollY, width: document.documentElement.clientWidth, height: r.height, scale: 1 }); })()`));
  await shot("agents", true, clip);
  await shot("full", true);
  must(await ev(`document.documentElement.scrollWidth <= document.documentElement.clientWidth`), "no horizontal overflow");
  say("layout", await ev(`JSON.stringify({ scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth, height: document.documentElement.scrollHeight })`));

  // The agent loop: at rest off screen, moving and silent as soon as it is on screen, and the
  // video's title says what a press will do.
  const loopState = async () => JSON.parse(await ev(`(function () { var v = document.getElementById("agent-loop-video"), b = v; return JSON.stringify({ paused: v.paused, t: v.currentTime, muted: v.muted, button: b.title }); })()`));
  const toLoop = () => ev(`document.getElementById("agent-loop-video").scrollIntoView({ block: "center" })`);
  const movedPast = (t) => `(function () { var v = document.getElementById("agent-loop-video"); return !v.paused && v.currentTime > ${t + 0.3}; })()`;
  await ev(`window.scrollTo(0, 0)`); await sleep(400);
  const off = await loopState();
  await toLoop();
  const moved = await until(movedPast(off.t), 8000);
  const on = await loopState();
  await shot("loop");
  await ev(`document.getElementById("agent-loop-video").click()`); await sleep(200);
  const stopped = await loopState();
  await ev(`document.getElementById("agent-loop-video").click()`); await sleep(200);
  const again = await loopState();
  await ev(`window.scrollTo(0, 0)`); await sleep(400);
  const away = await loopState();
  say("agent loop", { off, on, stopped, again, away });
  must(off.paused && off.button === "Play", "the agent loop rests while it is off screen");
  must(moved && !on.paused && on.muted && on.button === "Pause", "the agent loop plays by itself, muted, once on screen, and its title says Pause");
  must(stopped.paused && stopped.button === "Play" && !again.paused && again.button === "Pause", "a press on the loop pauses and resumes it");
  must(away.paused, "the agent loop pauses when scrolled away");

  // Scroll through the whole page in window-sized steps: it has to keep drawing all the way down.
  const walk = JSON.parse(await ev(`(async function () {
    var end = document.documentElement.scrollHeight - innerHeight, worst = 0, frames = 0, last = performance.now();
    var frame = function () { return new Promise(function (r) { requestAnimationFrame(function () { var now = performance.now(); worst = Math.max(worst, now - last); last = now; frames++; r(); }); }); };
    for (var y = 0; y <= end; y += Math.round(innerHeight / 2)) { scrollTo(0, y); for (var i = 0; i < 6; i++) await frame(); }
    scrollTo(0, 0);
    return JSON.stringify({ frames: frames, longestGapMs: Math.round(worst) });
  })()`));
  say("scroll through the page", walk);
  must(walk.longestGapMs < 500, "the page keeps drawing while it is scrolled from top to bottom");

  say("video", await ev(`(function(){ var v = document.getElementById("film"); return JSON.stringify({ preload: v.preload, readyState: v.readyState }); })()`));
  await ev(`document.querySelector('[data-seek="14.5"]').click()`);
  await until(`document.getElementById("film").readyState >= 1 && Math.abs(document.getElementById("film").currentTime - 14.5) < 3`, 8000);
  say("video after the 14.5 s keyframe", await ev(`(function(){ var v = document.getElementById("film"); return JSON.stringify({ duration: v.duration, currentTime: Math.round(v.currentTime * 10) / 10, size: v.videoWidth + "x" + v.videoHeight, error: v.error ? v.error.message : null }); })()`));
  await ev(`document.getElementById("film").pause()`);
  await sleep(300);

  // The same page for a visitor who asked for less motion: the loop waits for a press.
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await send("Page.navigate", { url });
  await until(`window.GREP3D_PAGE && window.GREP3D_PAGE.engine === "ready"`);
  await toLoop(); await sleep(900);
  const calm = await loopState();
  await ev(`document.getElementById("agent-loop-video").click()`);
  const asked = await until(movedPast(calm.t), 8000);
  say("agent loop under reduced motion", { calm, playsWhenAsked: asked });
  must(calm.paused && calm.t === 0 && calm.button === "Play", "under reduced motion the agent loop does not start by itself");
  must(asked, "under reduced motion a press still plays the agent loop");

  // Light and dark. With nothing stored the page follows the system, also while it is open; the
  // button flips the theme, says what a press will do, and its choice survives a reload; the 3D
  // view is redrawn in the palette of the theme.
  const scheme = (v) => send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: v }] });
  const themeState = async () => JSON.parse(await ev(`(function () {
    var b = document.getElementById("theme-toggle"), c = document.getElementById("view"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data, sum = 0, n = 0;
    for (var i = 0; i < d.length; i += 4) if (d[i + 3] > 200) { sum += d[i] + d[i + 1] + d[i + 2]; n++; }
    var shown = [].filter.call(b.querySelectorAll("span"), function (el) { return getComputedStyle(el).display !== "none"; }).map(function (el) { return el.textContent; });
    var stored = null; try { stored = localStorage.getItem("3dgrep-theme"); } catch (e) { stored = "unreadable"; }
    return JSON.stringify({ theme: document.documentElement.getAttribute("data-theme"), button: shown.join("|"), stored: stored,
      page: getComputedStyle(document.body).backgroundColor, ink: n ? Math.round(sum / n / 3) : -1, overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth });
  })()`));
  await scheme("dark");
  await ev(`(function () { try { localStorage.removeItem("3dgrep-theme"); } catch (e) {} })()`);
  await send("Page.navigate", { url });
  await until(`window.GREP3D_PAGE && window.GREP3D_PAGE.engine === "ready"`);
  await sleep(500);
  const sysDark = await themeState();
  await shot("full_dark", true);
  await scheme("light"); await sleep(500);
  const sysLight = await themeState();
  await shot("full_light", true);
  await ev(`document.getElementById("theme-toggle").click()`); await sleep(500);
  const chosenDark = await themeState();
  await send("Page.navigate", { url });
  await until(`window.GREP3D_PAGE && window.GREP3D_PAGE.engine === "ready"`);
  await sleep(500);
  const kept = await themeState();
  await ev(`document.getElementById("theme-toggle").click()`); await sleep(500);
  const chosenLight = await themeState();
  await ev(`(function () { try { localStorage.removeItem("3dgrep-theme"); } catch (e) {} })()`);
  say("themes", { sysDark, sysLight, chosenDark, kept, chosenLight });
  must(sysDark.theme === "dark" && sysDark.button === "Light mode" && sysDark.stored === null, "with nothing stored and a dark system the page is dark and offers Light mode");
  must(sysLight.theme === "light" && sysLight.button === "Dark mode" && sysLight.stored === null, "with nothing stored the page follows the system to light while it is open");
  must(sysDark.page !== sysLight.page, "the page background differs between the two themes");
  must(sysDark.ink >= 0 && sysLight.ink >= 0 && Math.abs(sysDark.ink - sysLight.ink) > 8, "the 3D view is redrawn in the palette of the theme");
  must(chosenDark.theme === "dark" && chosenDark.stored === "dark" && chosenDark.button === "Light mode", "the button switches to dark and stores the choice");
  must(kept.theme === "dark" && kept.stored === "dark", "the stored choice survives a reload and wins over the system");
  must(chosenLight.theme === "light" && chosenLight.stored === "light" && chosenLight.button === "Dark mode", "the button switches back to light");
  must(!sysDark.overflow && !sysLight.overflow, "no horizontal overflow in either theme");
  say("requests", requests.map((u) => u.length > 90 ? u.slice(0, 40) + "..." + u.slice(-45) : u));
  say("console lines", consoleLines);
  say("errors", errors.length + (errors.length ? " " + JSON.stringify(errors) : ""));
  must(errors.length === 0, "no console error and no exception");
  const origin = url.startsWith("file:") ? "file://" : new URL(url).origin;
  const foreign = requests.filter((u) => !u.startsWith(origin) && !u.startsWith("data:"));
  must(foreign.length === 0, "no request leaves the page's own origin: " + foreign.join(", "));
  say("checks failed", fails.length + (fails.length ? " " + JSON.stringify(fails) : ""));
} catch (e) {
  console.log("DRIVER FAILED: " + (e && e.stack || e));
  fails.push("the driver failed");
  say("errors so far", errors);
} finally {
  try { ws && ws.close(); } catch (e) { /* closed */ }
  chrome.kill("SIGTERM");
  await sleep(400);
  if (chrome.exitCode === null && chrome.signalCode === null) { chrome.kill("SIGKILL"); await sleep(200); }
  rmSync(prof, { recursive: true, force: true });
}
process.exit(fails.length ? 1 : 0);
