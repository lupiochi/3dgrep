// Writes site/wasm_bundle.js: the WebAssembly module as base64, the structures of the three
// presets reduced to their atom table, and the result of preset 01 so the page can draw it
// before the module has compiled.
//
//   node web/make_bundle.mjs
//
// Inputs: web/build/grep3d.wasm (the module built from web/src), web/data/*.cif (the full
// structure files), site/grep3d.js (the loader the page ships, used here as the page uses it).
// The script refuses to write a bundle whose reduced structures do not give exactly the hits
// and scenes of the full files.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const site = join(here, "..", "site");
const fail = (why) => { console.error("make_bundle: " + why); process.exit(1); };

// The page's loader, run as a classic script exactly as a browser runs it.
const sandbox = { TextDecoder, TextEncoder, WebAssembly, atob, performance, Map, Math, JSON, Float64Array, Uint8Array, ArrayBuffer, Promise, Error, console };
sandbox.self = sandbox;
vm.runInNewContext(readFileSync(join(site, "grep3d.js"), "utf8"), sandbox, { filename: "site/grep3d.js" });
const Grep3D = sandbox.Grep3D;

const STRUCTURES = {
  "1SGT": "1SGT.cif",
  "1CSE": "1CSE.cif",
  "1IEP": "1IEP.cif",
  "AF-Q08345-F1-model_v6": "AF-Q08345-F1-model_v6.cif",
  "1G2F": "1G2F.cif",
};

const PRESETS = {
  convergent: {
    query: "1SGT", target: "1CSE", queryId: "1SGT", targetId: "1CSE",
    residues: "A:57,A:102,A:195",
    legendQuery: "QUERY 1SGT TRYPSIN", legendHit: "HIT 1CSE SUBTILISIN",
    title: "Trypsin (1SGT) superposed on subtilisin Carlsberg (1CSE)",
    note: "Two unrelated folds, a β-barrel and an α/β fold, carry the same His, Asp, Ser catalytic triad. The query is the triad of trypsin; the search finds the triad of subtilisin.",
  },
  imatinib: {
    query: "1IEP", target: "AF-Q08345-F1-model_v6", queryId: "1IEP", targetId: "AF-Q08345-F1-model_v6",
    ligand: "STI",
    legendQuery: "QUERY 1IEP ABL1 POCKET", legendHit: "HIT DDR1 ALPHAFOLD MODEL",
    title: "The imatinib pocket of ABL1 (1IEP) found in DDR1",
    note: "The query is the 28 residues of ABL1 within 5 Å of imatinib (ligand STI in 1IEP). The target is the AlphaFold model of DDR1 (AF-Q08345), a known off-target of the drug.",
  },
  zinc: {
    query: "1G2F", target: "1G2F", queryId: "1G2F", targetId: "1G2F",
    residues: "C:137,C:140,C:153,C:157", skipSelf: true,
    legendQuery: "QUERY 1G2F FINGER 2", legendHit: "HIT 1G2F ANOTHER FINGER",
    title: "One Cys2His2 zinc site, six fingers in 1G2F",
    note: "The query is the two cysteines and two histidines of one zinc finger. The search finds all six fingers of the two protein chains; the view opens on the closest one that is not the query.",
  },
};

// ---------------------------------------------------------------- reduce a structure file

const KEEP = new Set(["group_PDB", "type_symbol", "label_atom_id", "auth_atom_id", "label_alt_id", "label_comp_id", "auth_comp_id", "label_asym_id", "auth_asym_id", "label_seq_id", "auth_seq_id", "pdbx_PDB_ins_code", "Cartn_x", "Cartn_y", "Cartn_z", "B_iso_or_equiv", "pdbx_PDB_model_num"]);

/** Splits one mmCIF row into its tokens, keeping quotes as written. */
function tokens(line) {
  const out = [];
  let i = 0;
  while (i < line.length) {
    while (i < line.length && (line[i] === " " || line[i] === "\t")) i++;
    if (i >= line.length) break;
    const start = i;
    if (line[i] === "'" || line[i] === '"') {
      const q = line[i];
      i++;
      while (i < line.length && !(line[i] === q && (i + 1 === line.length || line[i + 1] === " " || line[i + 1] === "\t"))) i++;
      i++;
    } else {
      while (i < line.length && line[i] !== " " && line[i] !== "\t") i++;
    }
    out.push(line.slice(start, i));
  }
  return out;
}

/** The atom table of an mmCIF file with the columns the module reads, waters left out. */
function reduce(text, id) {
  const lines = text.split(/\r?\n/);
  let at = lines.findIndex((l, i) => l.trim() === "loop_" && (lines[i + 1] || "").startsWith("_atom_site."));
  if (at < 0) fail(`${id}: no _atom_site loop`);
  at += 1;
  const names = [];
  while (lines[at].startsWith("_atom_site.")) { names.push(lines[at].trim().slice("_atom_site.".length)); at++; }
  const keep = names.map((n, i) => (KEEP.has(n) ? i : -1)).filter((i) => i >= 0);
  const comp = [names.indexOf("label_comp_id"), names.indexOf("auth_comp_id")].filter((i) => i >= 0);
  const out = [`data_${id}`, "#", "loop_"];
  for (const i of keep) out.push("_atom_site." + names[i]);
  let rows = 0, waters = 0;
  for (; at < lines.length; at++) {
    const line = lines[at];
    if (line === "" || line[0] === "#" || line[0] === "_" || line.startsWith("loop_") || line.startsWith("data_")) break;
    const t = tokens(line);
    if (t.length !== names.length) fail(`${id}: an atom row has ${t.length} fields, expected ${names.length}`);
    if (comp.some((i) => t[i] === "HOH" || t[i] === "DOD")) { waters++; continue; }
    out.push(keep.map((i) => t[i]).join(" "));
    rows++;
  }
  out.push("#", "");
  return { text: out.join("\n"), rows, waters };
}

// ---------------------------------------------------------------- build

const wasm = readFileSync(join(here, "build", "grep3d.wasm"));
const module = new WebAssembly.Module(wasm);
const imports = WebAssembly.Module.imports(module);
const exports = WebAssembly.Module.exports(module);
console.log(`grep3d.wasm: ${wasm.length} bytes`);
console.log(`  imports (${imports.length}): ${imports.map((i) => `${i.module}.${i.name}`).join(", ") || "none"}`);
console.log(`  exports (${exports.length}): ${exports.map((e) => `${e.name} [${e.kind}]`).join(", ")}`);

const engine = await Grep3D.loadEngine(new Uint8Array(wasm));

const full = {}, structures = {};
for (const [id, name] of Object.entries(STRUCTURES)) {
  const text = readFileSync(join(here, "data", name), "utf8");
  const r = reduce(text, id);
  full[id] = text;
  structures[id] = r.text;
  console.log(`${id}: ${text.length} bytes in the file, ${r.text.length} in the bundle (${r.rows} atoms, ${r.waters} water atoms left out)`);
}

const strip = (result) => JSON.stringify({ report: result.report, scenes: result.scenes });
const reducedBundle = { structures, presets: PRESETS };
const fullBundle = { structures: full, presets: PRESETS };
let first = null;
for (const key of Object.keys(PRESETS)) {
  const a = Grep3D.runPreset(engine, reducedBundle, key);
  const b = Grep3D.runPreset(engine, fullBundle, key);
  if (strip(a.result) !== strip(b.result)) fail(`preset ${key}: the reduced structures do not give the result of the full files`);
  const hit = a.result.report.hits[0];
  console.log(`preset ${key}: ${a.result.report.total_hits} hit(s), best ${hit.structure} rmsd ${hit.rmsd.toFixed(3)} cacb ${hit.cacb_rmsd.toFixed(3)} ${hit.matched}/${hit.query_residues}; same as the full files; ${a.ms.toFixed(0)} ms`);
  if (key === "convergent") first = { key, result: a.result, scene: a.scene };
}

// The plain JavaScript camera must agree with the module's.
{
  const geo = Grep3D.buildGeometry(first.result.scenes[0], "context");
  const w = engine.projector(), p = new Grep3D.PlainProjector();
  w.load(geo.points); p.load(geo.points);
  let worst = 0;
  for (const cam of [[0.6, -0.25, 1, 800, 500], [2.1, 0.9, 1.7, 390, 380], [-1.3, 1.55, 0.5, 1200, 700]]) {
    const camera = [...cam, geo.centre[0], geo.centre[1], geo.centre[2], geo.radius, 4];
    const a = w.project(camera), b = p.project(camera);
    for (let i = 0; i < a.length; i++) worst = Math.max(worst, Math.abs(a[i] - b[i]));
  }
  if (!(worst < 1e-6)) fail(`the plain camera differs from the module's by ${worst}`);
  console.log(`camera: plain JavaScript and wasm agree within ${worst.toExponential(1)} over ${geo.points.length / 3} points`);
}

const bundle = {
  wasmBytes: wasm.length,
  imports: imports.length,
  presets: PRESETS,
  first,
  structures,
  wasmBase64: wasm.toString("base64"),
};
const js = "// Written by web/make_bundle.mjs; do not edit. Holds the 3dgrep WebAssembly module (base64),\n"
  + "// the structures of the three presets and the result of preset 01. A classic script: it\n"
  + "// defines one global, GREP3D_BUNDLE, and fetches nothing.\n"
  + "(function (root) {\n  root.GREP3D_BUNDLE = " + JSON.stringify(bundle) + ";\n})(typeof self !== \"undefined\" ? self : globalThis);\n";
if (/[\u00b7\u2022\u2219\u22c5]/.test(js)) fail("the bundle would contain a separator dot");
writeFileSync(join(site, "wasm_bundle.js"), js);
console.log(`site/wasm_bundle.js: ${js.length} bytes`);
