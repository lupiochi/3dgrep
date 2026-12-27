// Steps film/agent_loop/index.html frame by frame in headless Chrome over the DevTools protocol
// and writes one PNG per frame. Nothing is installed: Node's own fetch and WebSocket are used.
//
//   node film/agent_loop/capture.mjs OUT_DIR [frames] [scale] [port]
//
//   OUT_DIR  where f00000.png ... go (created if missing)
//   frames   "all" (default) or a comma list of frame numbers, for example 120,450,750
//   scale    device scale factor, default 2 (2400 by 1360 pixels)
//   port     DevTools port, default 9417
//
// Chrome is taken from $CHROME or its usual place on macOS. It runs with a throwaway profile
// inside OUT_DIR, which is removed at the end, and it is stopped by its own process id.
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(process.argv[2] || "");
if (!process.argv[2]) { console.error("usage: node capture.mjs OUT_DIR [frames] [scale] [port]"); process.exit(2); }
const which = process.argv[3] || "all";
const scale = Number(process.argv[4] || 2);
const port = process.argv[5] || "9417";
const WIDTH = 1200, HEIGHT = 680;
const url = pathToFileURL(path.join(here, "index.html")).href + "?capture";
mkdirSync(outDir, { recursive: true });
const prof = path.join(outDir, "chrome_profile");
rmSync(prof, { recursive: true, force: true });
mkdirSync(prof, { recursive: true });

const chrome = spawn(process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  "--headless=new", "--remote-debugging-port=" + port, "--user-data-dir=" + prof, "--no-first-run",
  "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars", "--force-color-profile=srgb",
  "--window-size=" + WIDTH + "," + HEIGHT, "about:blank",
], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let ws, nextId = 1;
const waiting = new Map();
async function connect() {
  for (let i = 0; i < 80; i++) {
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
    if (msg.id && waiting.has(msg.id)) {
      const w = waiting.get(msg.id); waiting.delete(msg.id);
      msg.error ? w.rej(new Error(msg.error.message)) : w.res(msg.result);
    }
  };
}
const send = (method, params = {}) => new Promise((res, rej) => {
  const id = nextId++; waiting.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params }));
});
const ev = async (expr) => {
  const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error("evaluate failed: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
};
// The faces Chrome actually used for the text of one element.
async function facesOf(selector) {
  const { root } = await send("DOM.getDocument", { depth: 0 });
  const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector });
  const { fonts } = await send("CSS.getPlatformFontsForNode", { nodeId });
  return fonts.map((f) => f.familyName + " (" + f.glyphCount + " glyphs)").join(", ");
}

let status = 0;
try {
  await connect();
  await send("Page.enable"); await send("Runtime.enable"); await send("DOM.enable"); await send("CSS.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: WIDTH, height: HEIGHT, deviceScaleFactor: scale, mobile: false });
  await send("Page.navigate", { url });
  for (let i = 0; i < 100 && !(await ev("!!(window.renderAt && window.AGENT_LOOP)")); i++) await sleep(100);
  await ev("document.fonts.ready.then(function () { return true; })");
  const info = await ev("JSON.stringify(window.AGENT_LOOP)");
  const { fps, frames } = JSON.parse(info);
  const list = which === "all" ? Array.from({ length: frames }, (_, i) => i) : which.split(",").map(Number);
  await ev("renderAt(7.5)");
  console.log("monospace face: " + await facesOf("#small"));
  console.log("answer face: " + await facesOf("#answer"));
  const t0 = Date.now();
  for (const i of list) {
    // Render the frame, then let the compositor present it twice before the screenshot.
    await ev("renderAt(" + i + " / " + fps + "), new Promise(function (r) { requestAnimationFrame(function () { requestAnimationFrame(function () { r(true); }); }); })");
    const r = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(path.join(outDir, "f" + String(i).padStart(5, "0") + ".png"), Buffer.from(r.data, "base64"));
    if (list.length > 20 && i % 100 === 0) console.log("frame " + i + " of " + frames);
  }
  console.log("captured " + list.length + " frames at " + WIDTH * scale + "x" + HEIGHT * scale + " in " + ((Date.now() - t0) / 1000).toFixed(1) + " s");
} catch (e) {
  console.error(String(e && e.stack || e));
  status = 1;
} finally {
  try { ws && ws.close(); } catch (e) { /* closed */ }
  chrome.kill();
  await sleep(300);
  rmSync(prof, { recursive: true, force: true });
}
process.exit(status);
