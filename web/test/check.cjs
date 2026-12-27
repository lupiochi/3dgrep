// Headless check of the shipped site/ scripts: loads site/wasm_bundle.js and site/grep3d.js the
// way a browser does (classic scripts into one global), runs the three presets and a custom
// .cif search through the embedded module, and compares every hit with the native ./3dgrep.
// Usage, from anywhere: node web/test/check.cjs [repo root] [scratch dir]
// It needs the native ./3dgrep in the repo root. Exit status 0 when every check passes.
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const os = require("os");
const { execFileSync } = require("child_process");

const repo = process.argv[2] || path.resolve(__dirname, "..", "..");
const ownScratch = !process.argv[3];
const scratch = process.argv[3] || fs.mkdtempSync(path.join(os.tmpdir(), "grep3d-check-"));
process.on("exit", () => { if (ownScratch) fs.rmSync(scratch, { recursive: true, force: true }); });
const site = path.join(repo, "site");
const data = path.join(repo, "web", "data");
let failed = 0, passed = 0;
const check = (ok, what) => { if (ok) passed++; else { failed++; console.log("  FAIL " + what); } };
const near = (a, b, tol) => Math.abs(a - b) <= tol;

const win = { TextDecoder, TextEncoder, WebAssembly, atob, performance, Map, Math, JSON, Float64Array, Uint8Array, ArrayBuffer, Promise, Error, console };
win.self = win; win.window = win;
for (const name of ["wasm_bundle.js", "grep3d.js"]) {
  vm.runInNewContext(fs.readFileSync(path.join(site, name), "utf8"), win, { filename: "site/" + name });
}
const bundle = win.GREP3D_BUNDLE, G = win.Grep3D;
check(bundle && typeof bundle.wasmBase64 === "string", "wasm_bundle.js defines GREP3D_BUNDLE with the module");
check(G && typeof G.loadEngine === "function", "grep3d.js defines Grep3D");

function native(queryFile, targetFile, args) {
  const dir = path.join(scratch, "native_" + path.basename(targetFile, ".cif"));
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  fs.copyFileSync(path.join(data, targetFile), path.join(dir, targetFile));
  const index = path.join(dir, "t.3dg");
  execFileSync(path.join(repo, "3dgrep"), ["index", "-o", index, dir], { stdio: ["ignore", "ignore", "ignore"] });
  const out = execFileSync(path.join(repo, "3dgrep"), ["query", "--structure", path.join(data, queryFile), ...args, "--json", index], { encoding: "utf8", maxBuffer: 1 << 28 });
  return JSON.parse(out);
}

function finiteTriples(a) { return Array.isArray(a) && a.length >= 3 && a.length % 3 === 0 && a.every(Number.isFinite); }

function checkScenes(name, result) {
  check(result.scenes.length > 0, name + ": at least one scene");
  result.scenes.forEach((s, i) => {
    for (const side of ["query", "hit"]) {
      const motif = s[side].residues.filter((r) => r.motif);
      check(motif.length > 0, `${name} scene ${i} ${side}: motif residues present`);
      check(motif.every((r) => r.names.length > 0 && r.xyz.length === 3 * r.names.length && finiteTriples(r.xyz)), `${name} scene ${i} ${side}: atom coordinates non-empty and finite`);
      check(s[side].bonds.length >= 6 && s[side].bonds.length % 6 === 0 && s[side].bonds.every(Number.isFinite), `${name} scene ${i} ${side}: bonds present`);
      check(s[side].trace.length >= 6 && s[side].trace.every(Number.isFinite), `${name} scene ${i} ${side}: backbone trace present`);
    }
    // A glycine has no side-chain tip, so its tip deviation is null; everything else must be a number.
    check(s.pairs.length > 0 && s.pairs.every((p) => p.query && p.hit && [p.ca_dev, p.cb_dev].every(Number.isFinite) && finiteTriples(p.query_ca) && finiteTriples(p.hit_ca) && finiteTriples(p.query_cb) && finiteTriples(p.hit_cb) && (/:GLY/.test(p.query) || /:GLY/.test(p.hit) ? true : Number.isFinite(p.tip_dev) && finiteTriples(p.query_tip) && finiteTriples(p.hit_tip))), `${name} scene ${i}: matched residue rows with deviations`);
    for (const mode of ["context", "atoms", "stubs"]) {
      const geo = G.buildGeometry(s, mode);
      check(geo.points.length > 0 && geo.segs.length > 0 && geo.dots.length > 0 && Number.isFinite(geo.radius), `${name} scene ${i}: geometry for ${mode}`);
    }
  });
}

const EXPECT = {
  convergent: { file: ["1SGT.cif", "1CSE.cif"], args: ["-r", "A:57,A:102,A:195"], hits: 1, matched: 3, of: 3, rmsd: 0.849, cacb: 0.842 },
  imatinib: { file: ["1IEP.cif", "AF-Q08345-F1-model_v6.cif"], args: ["--ligand", "STI"], hits: 1, matched: 18, of: 28, rmsd: 0.748, cacb: 0.575 },
  zinc: { file: ["1G2F.cif", "1G2F.cif"], args: ["-r", "C:137,C:140,C:153,C:157"], hits: 6, matched: 4, of: 4, rmsd: 0.001, cacb: 0.001 },
};

(async () => {
  const engine = await G.loadEngine(bundle);
  console.log(`module: ${engine.size} bytes from base64, ${engine.imports} imports, exports ${engine.exports.join(", ")}`);
  check(engine.size === bundle.wasmBytes && engine.imports === 0, "module size and import count");

  console.log("preset       hits  matched  rmsd wasm  rmsd native  cacb wasm  cacb native  ms");
  for (const key of ["convergent", "imatinib", "zinc"]) {
    const want = EXPECT[key];
    const run = G.runPreset(engine, bundle, key);
    const hits = run.result.report.hits;
    const cli = native(want.file[0], want.file[1], want.args);
    const best = hits[0], bestCli = cli.hits[0];
    console.log(`${key.padEnd(12)} ${String(hits.length).padStart(4)}  ${(best.matched + "/" + best.query_residues).padStart(7)}  ${best.rmsd.toFixed(3).padStart(9)}  ${bestCli.rmsd.toFixed(3).padStart(11)}  ${best.cacb_rmsd.toFixed(3).padStart(9)}  ${bestCli.cacb_rmsd.toFixed(3).padStart(11)}  ${run.ms.toFixed(0)}`);
    check(hits.length === want.hits, `${key}: ${want.hits} hit(s)`);
    check(best.matched === want.matched && best.query_residues === want.of, `${key}: ${want.matched}/${want.of} residues matched`);
    check(near(best.rmsd, want.rmsd, 0.002), `${key}: weighted RMSD about ${want.rmsd}`);
    check(near(best.cacb_rmsd, want.cacb, 0.002), `${key}: CA+CB RMSD about ${want.cacb}`);
    check(cli.hits.length === hits.length, `${key}: native finds the same number of hits`);
    hits.forEach((h, i) => {
      const c = cli.hits[i];
      const same = c && c.structure === h.structure && c.matched === h.matched && near(c.rmsd, h.rmsd, 1e-9) && near(c.cacb_rmsd, h.cacb_rmsd, 1e-9) && JSON.stringify(c.pairs) === JSON.stringify(h.pairs);
      check(same, `${key} hit ${i}: identical to native (structure, residues matched, RMSDs, residue pairs)`);
    });
    checkScenes(key, run.result);
    if (key === "convergent") {
      check(JSON.stringify(bundle.first.result.report) === JSON.stringify(run.result.report) && JSON.stringify(bundle.first.result.scenes) === JSON.stringify(run.result.scenes), "the bundled first-frame result equals a live run");
      console.log("  rows: " + run.result.scenes[0].pairs.map((p) => `${p.query} > ${p.hit} ca ${p.ca_dev.toFixed(2)} cb ${p.cb_dev.toFixed(2)} tip ${p.tip_dev.toFixed(2)}`).join(" | "));
    }
    if (key === "zinc") console.log("  fingers: " + hits.map((h, i) => run.result.scenes[i].pairs.map((p) => p.hit).join(",") + " " + h.rmsd.toFixed(3)).join(" | ") + `; opens on scene ${run.scene}`);
  }

  // A custom search, as the drag-and-drop form does it: two full .cif files a user would drop
  // (not the bundled reductions), inspected and then searched with typed residues.
  const q = new Uint8Array(fs.readFileSync(path.join(data, "1CSE.cif")));
  const t = new Uint8Array(fs.readFileSync(path.join(data, "1SGT.cif")));
  const seen = engine.inspect(q);
  check(seen.mmcif === true && seen.residues === 337 && seen.chains.join(",") === "E,I", "custom: inspect 1CSE.cif (mmCIF, 337 residues, chains E and I)");
  const custom = engine.search(q, t, { queryId: "1CSE", targetId: "1SGT", residues: "E:32,E:64,E:221", scenes: 8 });
  const cliCustom = native("1CSE.cif", "1SGT.cif", ["-r", "E:32,E:64,E:221"]);
  const ch = custom.report.hits[0];
  console.log(`custom .cif  ${String(custom.report.hits.length).padStart(4)}  ${(ch.matched + "/" + ch.query_residues).padStart(7)}  ${ch.rmsd.toFixed(3).padStart(9)}  ${cliCustom.hits[0].rmsd.toFixed(3).padStart(11)}  ${ch.cacb_rmsd.toFixed(3).padStart(9)}  ${cliCustom.hits[0].cacb_rmsd.toFixed(3).padStart(11)}   (1CSE E:32,E:64,E:221 against 1SGT; ${custom.scenes[0].pairs.map((p) => p.hit).join(",")})`);
  check(custom.report.hits.length === 1 && ch.matched === 3 && near(ch.cacb_rmsd, 0.842, 0.002), "custom: subtilisin triad found in trypsin at about 0.84 Å");
  check(near(ch.rmsd, cliCustom.hits[0].rmsd, 1e-9) && JSON.stringify(ch.pairs) === JSON.stringify(cliCustom.hits[0].pairs), "custom: identical to native");
  checkScenes("custom", custom);

  // Errors must come back as exact messages.
  const errors = [];
  for (const [what, fn] of [
    ["a residue that is not there", () => engine.search(q, t, { residues: "Z:1,Z:2,Z:3" })],
    ["a file that is not a structure", () => engine.inspect(new TextEncoder().encode("hello, this is not a structure\n"))],
    ["no motif given", () => engine.search(q, t, {})],
  ]) {
    try { fn(); check(false, `error case (${what}) should have been refused`); }
    catch (e) { check(typeof e.message === "string" && e.message.length > 8, `error case (${what}) has a message`); errors.push(`${what}: "${e.message}"`); }
  }
  console.log("errors:\n  " + errors.join("\n  "));
  try { await G.loadEngine({ wasmBase64: bundle.wasmBase64.slice(0, 4000) }); check(false, "a cut module should not load"); }
  catch (e) { check(/did not compile|damaged/.test(e.message), "a cut module is reported"); console.log(`  a cut bundle: "${e.message}"`); }

  // The plain JavaScript camera of the first frame against the module's.
  const geo = G.buildGeometry(bundle.first.result.scenes[0], "context");
  const a = engine.projector(), b = new G.PlainProjector();
  a.load(geo.points); b.load(geo.points);
  const cam = [0.6, -0.25, 1, 812, 500, geo.centre[0], geo.centre[1], geo.centre[2], geo.radius, 4];
  const pa = a.project(cam), pb = b.project(cam);
  let worst = 0;
  for (let i = 0; i < pa.length; i++) worst = Math.max(worst, Math.abs(pa[i] - pb[i]));
  check(worst < 1e-6 && pa.length === geo.points.length, "first-frame camera agrees with the module");
  console.log(`camera: ${geo.points.length / 3} points, plain JavaScript and wasm differ by at most ${worst.toExponential(1)} px`);

  console.log(`${passed} checks passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error("verify failed: " + (e.stack || e)); process.exit(1); });
