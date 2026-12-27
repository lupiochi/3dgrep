#!/usr/bin/env python3
"""3dgrep on the whole human AlphaFold proteome (UP000005640), beside Folddisco.

    python3 -I bench/run_human_proteome_bench.py                 # everything, then the report
    python3 -I bench/run_human_proteome_bench.py --only systems  # one step (comma-separated)

Steps, each of which adds its results to `bench/human_results.json`:

    corpus    what is in `bench/human_afdb/cif/` (written by bench/fetch_human_proteome.py): the
              proteins, their residues, and each residue's pLDDT, read from the model files
    systems   index build of the whole proteome, 12 threads: 3dgrep as it is, 3dgrep at other
              memory limits, the 3dgrep of the previous milestone (which held every key in
              memory), and Folddisco; wall time, peak memory, size on disk
    latency   the 12 M-CSA catalytic-site queries against both indexes: time per query
    kinase    the imatinib pocket of 1IEP (`--ligand STI`) against every human protein
    plddt     the catalytic triad, the zinc finger and the 12 M-CSA sites against every human
              protein, with and without confidence weighting, scored with UniProt's annotations
              (`bench/human_uniprot_annotations.tsv`, written by bench/fetch_human_uniprot.py)
    report    `bench/HUMAN_PROTEOME.md` from the results

Nothing here talks to the network, and no parameter of the search is chosen here: every query
runs with the settings frozen in Milestone 9. Model files and the UniProt table are read as
text, never executed. Standard library only.
"""

import argparse
import csv
import hashlib
import json
import os
import platform
import re
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def sibling(name):
    """bench/<name>.py as a module (`python3 -I` keeps this folder off the import path)."""
    import importlib.util
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


C = sibling("run_folddisco_comparison")
B = sibling("run_benchmark")
scoring = sibling("scoring")

CIF_DIR = os.path.join(HERE, "human_afdb", "cif")
WORK = os.path.join(HERE, "human_afdb", "index")
PLDDT_BIN = os.path.join(HERE, "human_afdb", "plddt.bin")
PLDDT_INDEX = os.path.join(HERE, "human_afdb", "plddt_index.json")
PROTEOME_MANIFEST = os.path.join(HERE, "human_proteome_manifest.json")
UNIPROT = os.path.join(HERE, "human_uniprot_annotations.tsv")
UNIPROT_META = os.path.join(HERE, "human_uniprot_annotations.meta.json")
RAW = os.path.join(HERE, "human_results.json")
REPORT = os.path.join(HERE, "HUMAN_PROTEOME.md")

GREP3D = C.GREP3D
GREP3D_M9 = os.path.join(HERE, "bin", "3dgrep_m9")
FOLDDISCO = C.FOLDDISCO
THREADS = 12
MIB = 1024.0 * 1024.0
GIB = 1024.0 * MIB
WARM_RUNS = 5

INDEX = {
    "3dgrep": os.path.join(WORK, "human.3dg"),
    "3dgrep_groups": os.path.join(WORK, "human_groups.3dg"),
    "3dgrep_m9": os.path.join(WORK, "human_m9.3dg"),
    "folddisco": os.path.join(WORK, "folddisco", "index"),
}
ACCESSION = re.compile(r"AF-([A-Z0-9]+(?:-\d+)?)-F(\d+)", re.I)


def accession_of(name):
    """`.../AF-P00519-F1-model_v6.cif` -> `P00519`; None for anything else."""
    found = ACCESSION.search(os.path.basename(name))
    return found.group(1).upper() if found else None


# ── running programs under a watch ───────────────────────────────────────────────────────────

def rss_of(pid):
    """Resident memory of `pid` right now, in bytes, or 0 when it cannot be read."""
    try:
        text = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout
        return int(text.strip()) * 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def run_watched(cmd, env=None, rss_limit=None, time_limit=None):
    """`C.run`, stopped when the program's resident memory passes `rss_limit` bytes or it runs
    longer than `time_limit` seconds. `stopped` says why, or is None when it ran to its end."""
    full = dict(os.environ)
    full.update(env or {})
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        started = time.perf_counter()
        child = subprocess.Popen(cmd, cwd=ROOT, env=full, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        over = threading.Event()
        state = {"stopped": None, "seen": 0}

        def watch():
            while not over.wait(1.0):
                rss = rss_of(child.pid)
                state["seen"] = max(state["seen"], rss)
                elapsed = time.perf_counter() - started
                why = None
                if rss_limit and rss > rss_limit:
                    why = f"stopped at {rss / GIB:.1f} GiB of resident memory after {elapsed:.0f} s (limit {rss_limit / GIB:.0f} GiB)"
                elif time_limit and elapsed > time_limit:
                    why = f"stopped after {elapsed:.0f} s (limit {time_limit:.0f} s)"
                if why and not over.is_set():
                    state["stopped"] = why
                    child.kill()
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        _, status, usage = os.wait4(child.pid, 0)
        wall = time.perf_counter() - started
        over.set()
        watcher.join()
        out.seek(0)
        err.seek(0)
        return {"code": os.waitstatus_to_exitcode(status), "wall_s": wall,
                "peak_rss": max(usage.ru_maxrss * C.RSS_UNIT, state["seen"]), "stopped": state["stopped"],
                "stdout": out.read().decode("utf-8", "replace"), "stderr": err.read().decode("utf-8", "replace")}


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    return digest.hexdigest()


# ── the corpus ───────────────────────────────────────────────────────────────────────────────

LOCAL_LOOP = "_ma_qa_metric_local.ordinal_id"


def plddt_of_model(path):
    """The pLDDT of each residue of an AlphaFold model, by residue number, as the model's
    `_ma_qa_metric_local` loop gives it (`A MET 1 2 57.69 1 1`), rounded to a whole number."""
    with open(path, "r", encoding="ascii", errors="replace") as handle:
        text = handle.read()
    at = text.find(LOCAL_LOOP)
    if at < 0:
        return None
    values = []
    for line in text[at + len(LOCAL_LOOP):].split("\n")[1:]:
        cells = line.split()
        if len(cells) < 7:
            break
        number = int(cells[2])
        while len(values) < number:
            values.append(0)
        values[number - 1] = min(100, max(0, int(float(cells[4]) + 0.5)))
    return bytes(values)


def ca_bfactors(path):
    """The same from the atoms: `B_iso_or_equiv` of each residue's CA, which is what 3dgrep reads."""
    values = {}
    with open(path, "r", encoding="ascii", errors="replace") as handle:
        for line in handle:
            if line.startswith("ATOM"):
                cells = line.split()
                if cells[3] == "CA":
                    values[int(cells[8])] = min(100, max(0, int(float(cells[14]) + 0.5)))
    return values


class Proteome:
    """The model files, the pLDDT of every residue, and what UniProt says about each protein."""

    def __init__(self):
        with open(PLDDT_INDEX, "r", encoding="utf-8") as handle:
            index = json.load(handle)
        self.files = index["files"]            # accession -> file name
        self.spans = index["spans"]            # accession -> [offset, residues]
        with open(PLDDT_BIN, "rb") as handle:
            self.plddt_bytes = handle.read()
        self.rows = {}
        with open(UNIPROT, "r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
                self.rows[row["Entry"]] = row
        # The proteins a hit can be judged on: modelled, and reviewed by UniProt.
        self.known = {acc for acc in self.files if acc in self.rows}

    def plddt(self, accession, number):
        offset, count = self.spans[accession]
        if number < 1 or number > count:
            return None
        return self.plddt_bytes[offset + number - 1]

    def gene(self, accession):
        row = self.rows.get(accession)
        return (row["Gene Names (primary)"] or row["Entry Name"]) if row else accession

    def with_pfam(self, accessions):
        wanted = set(accessions)
        return {acc for acc in self.known if wanted & set(filter(None, self.rows[acc]["Pfam"].split(";")))}

    def active_sites(self, accession, note=None):
        """Residue numbers of the ACT_SITE features of a protein (those whose note is `note`)."""
        out = []
        for feature in self.rows[accession]["Active site"].split("ACT_SITE ")[1:]:
            position = feature.split(";")[0].strip()
            if position.isdigit() and (note is None or f'/note="{note}"' in feature):
                out.append(int(position))
        return out

    def zinc_fingers(self, accession, kind=None):
        """(first, last) residue of each ZN_FING feature of a protein (those whose note starts
        with `kind`)."""
        out = []
        for feature in self.rows[accession]["Zinc finger"].split("ZN_FING ")[1:]:
            span = re.match(r"(\d+)\.\.(\d+)", feature)
            note = re.search(r'/note="([^"]*)"', feature)
            if span and (kind is None or (note and note.group(1).startswith(kind))):
                out.append((int(span.group(1)), int(span.group(2))))
        return out


def step_corpus(log):
    names = sorted(name for name in os.listdir(CIF_DIR) if name.endswith(".cif"))
    if not names:
        sys.exit("no models in bench/human_afdb/cif: run `python3 -I bench/fetch_human_proteome.py` first")
    files, spans, blob, sizes = {}, {}, bytearray(), 0
    below_50 = below_70 = unread = 0
    for count, name in enumerate(names, start=1):
        accession = accession_of(name)
        path = os.path.join(CIF_DIR, name)
        sizes += os.path.getsize(path)
        values = plddt_of_model(path) if accession else None
        if values is None:
            unread += 1
            continue
        files[accession] = name
        spans[accession] = [len(blob), len(values)]
        blob += values
        below_50 += sum(1 for v in values if v < 50)
        below_70 += sum(1 for v in values if v < 70)
        if count % 4000 == 0:
            log(f"  read the pLDDT of {count} / {len(names)} models")
    with open(PLDDT_BIN, "wb") as handle:
        handle.write(blob)
    with open(PLDDT_INDEX, "w", encoding="utf-8") as handle:
        json.dump({"files": files, "spans": spans}, handle)
    # The two places a model keeps its pLDDT agree: checked on every 400th model.
    checked = differing = 0
    for accession in sorted(files)[::400]:
        offset, count = spans[accession]
        for number, value in ca_bfactors(os.path.join(CIF_DIR, files[accession])).items():
            checked += 1
            differing += 0 if blob[offset + number - 1] == value else 1
    lengths = sorted(count for _, count in spans.values())
    with open(UNIPROT, "r", encoding="utf-8", newline="") as handle:
        reviewed = {row["Entry"] for row in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)}
    manifest, uniprot = {}, {}
    if os.path.exists(PROTEOME_MANIFEST):
        with open(PROTEOME_MANIFEST, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    if os.path.exists(UNIPROT_META):
        with open(UNIPROT_META, "r", encoding="utf-8") as handle:
            uniprot = json.load(handle)
    out = {"models": len(names), "unread": unread, "proteins": len(files), "residues": len(blob),
           "bytes": sizes, "median_length": lengths[len(lengths) // 2], "longest": lengths[-1],
           "residues_below_50": below_50, "residues_below_70": below_70,
           "reviewed": len(set(files) & reviewed), "unreviewed": len(set(files) - reviewed),
           "reviewed_without_model": len(reviewed - set(files)),
           "plddt_check": {"residues": checked, "differing": differing},
           "archive": dict(manifest.get("archive") or {}, counts=manifest.get("counts") or {}, source=manifest.get("source"),
                           fetched_utc=manifest.get("fetched_utc")),
           "fragmented": len(set((manifest.get("fragmented_proteins") or {}).get("accessions") or []) & set(files)),
           "uniprot": {key: uniprot.get(key) for key in ("uniprot_release", "uniprot_release_date", "rows", "sha256")}}
    log(f"  {out['proteins']} proteins, {out['residues']} residues; pLDDT < 50: {below_50 / len(blob):.1%}, "
        f"< 70: {below_70 / len(blob):.1%}; CA B-factor differs from the confidence loop on {differing} of {checked} residues")
    return out


# ── systems: building the index ──────────────────────────────────────────────────────────────

def build_3dgrep(out, binary=GREP3D, extra=(), rss_limit=None):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    for name in os.listdir(os.path.dirname(out)):
        if name.startswith(os.path.basename(out)):
            os.remove(os.path.join(os.path.dirname(out), name))
    env = {"BLOOD_THREADS": str(THREADS)}
    cmd = [binary, "index", CIF_DIR, "--out", out] + list(extra)
    done = run_watched(cmd, env, rss_limit=rss_limit, time_limit=3 * 3600)
    row = {"command": C.shown(cmd, env), "code": done["code"], "wall_s": done["wall_s"], "peak_rss": done["peak_rss"],
           "stopped": done["stopped"], "bytes": os.path.getsize(out) if os.path.exists(out) and done["code"] == 0 else 0,
           "summary": B.first_line(done["stdout"]), "parts": C.index_parts(done["stdout"]),
           "skipped": sum(1 for line in done["stdout"].splitlines() if line.startswith("skipped ")),
           "runs": int(m.group(1)) if (m := re.search(r"built from (\d+) temporary runs", done["stdout"])) else 0,
           "left_behind": sorted(name for name in os.listdir(os.path.dirname(out)) if name.endswith(".tmp"))}
    if done["code"] != 0 and not done["stopped"]:
        row["error"] = C.last_lines(done["stderr"] or done["stdout"], 2)
    found = re.search(r"indexed (\d+) structures", done["stdout"])
    row["structures"] = int(found.group(1)) if found else 0
    return row


def build_folddisco(out, rss_limit, time_limit):
    folder = os.path.dirname(out)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    cmd = [FOLDDISCO, "index", "-p", CIF_DIR, "-i", out, "-t", str(THREADS)]
    done = run_watched(cmd, rss_limit=rss_limit, time_limit=time_limit)
    row = {"command": C.shown(cmd), "code": done["code"], "wall_s": done["wall_s"], "peak_rss": done["peak_rss"],
           "stopped": done["stopped"], "bytes": C.folder_bytes(folder) if done["code"] == 0 else 0,
           "files": {name: os.path.getsize(os.path.join(folder, name)) for name in sorted(os.listdir(folder))}}
    if done["code"] != 0 and not done["stopped"]:
        row["error"] = C.last_lines(done["stderr"] or done["stdout"], 2)
    return row


def median_of(rows, key):
    return statistics.median(row[key] for row in rows)


def step_systems(log, data):
    proteins = data["corpus"]["proteins"]
    out = {"threads": THREADS, "power": C.power_state(), "proteins": proteins, "rows": []}
    log(f"  power: {out['power']}")

    def add(tool, label, runs, note=""):
        good = [run for run in runs if run["code"] == 0]
        row = {"tool": tool, "label": label, "runs": runs, "note": note, "completed": len(good)}
        if good:
            row.update({"wall_s": median_of(good, "wall_s"), "peak_rss": max(run["peak_rss"] for run in good),
                        "bytes": good[-1]["bytes"]})
        else:
            row.update({"wall_s": None, "peak_rss": max(run["peak_rss"] for run in runs), "bytes": 0})
        out["rows"].append(row)
        shown = f"{row['wall_s']:.1f} s" if good else f"did not finish ({runs[-1].get('stopped') or runs[-1].get('error')})"
        log(f"  index [{tool}]: {shown}, peak {row['peak_rss'] / GIB:.2f} GiB, {row['bytes'] / MIB:.0f} MiB on disk")
        return row

    # The previous milestone's build holds every key in memory. Stopped at 14 GiB: this machine
    # has 24, and the point is made well before it starts to swap.
    if os.path.exists(GREP3D_M9):
        add("3dgrep_m9", "3dgrep of Milestone 9 (every key in memory)",
            [build_3dgrep(INDEX["3dgrep_m9"], binary=GREP3D_M9, rss_limit=14 * GIB)])
    # Other memory limits, once each, then the default three times (the last build is kept).
    for mib in (128, 2048):
        scratch = os.path.join(WORK, f"human_k{mib}.3dg")
        row = add(f"3dgrep_k{mib}", f"3dgrep `--key-memory {mib}`", [build_3dgrep(scratch, extra=["--key-memory", str(mib)])])
        row["sha256"] = sha256_of(scratch) if row["completed"] else None
        if os.path.exists(scratch):
            os.remove(scratch)
    row = add("3dgrep", "3dgrep (default: `--key-memory 512`)", [build_3dgrep(INDEX["3dgrep"]) for _ in range(3)])
    row["sha256"] = sha256_of(INDEX["3dgrep"]) if row["completed"] else None
    previous = next((r for r in out["rows"] if r["tool"] == "3dgrep_m9"), None)
    if previous and previous["completed"]:
        previous["sha256"] = sha256_of(INDEX["3dgrep_m9"])
    if os.path.exists(INDEX["3dgrep_m9"]):
        os.remove(INDEX["3dgrep_m9"])
    out["same_bytes"] = sorted({r["sha256"] for r in out["rows"] if r.get("sha256")})
    add("3dgrep_groups", "3dgrep `--groups` (also indexes physicochemical-group keys)",
        [build_3dgrep(INDEX["3dgrep_groups"], extra=["--groups"])])
    # Folddisco: once, and twice more when a build is short enough to repeat.
    runs = [build_folddisco(INDEX["folddisco"], rss_limit=21 * GIB, time_limit=2 * 3600)]
    while runs[-1]["code"] == 0 and runs[0]["wall_s"] < 600 and len(runs) < 3:
        runs.append(build_folddisco(INDEX["folddisco"], rss_limit=21 * GIB, time_limit=2 * 3600))
    add("folddisco", "Folddisco (default hash, 12 threads)", runs)
    return out


# ── latency ──────────────────────────────────────────────────────────────────────────────────

def tier2_corpus():
    with open(C.MANIFEST, "r", encoding="utf-8") as handle:
        return C.Corpus(json.load(handle))


LATENCY_TOOLS = [
    ("3dgrep", "3dgrep, default (`--atoms func`, every residue)", "3dgrep", []),
    ("3dgrep_cacb", "3dgrep `--atoms cacb`", "3dgrep", ["--atoms", "cacb"]),
    ("3dgrep_auto", "3dgrep `--partial auto`", "3dgrep", ["--partial", "auto"]),
    ("folddisco", "Folddisco, default", "folddisco", []),
]


def step_latency(log, data):
    corpus = tier2_corpus()
    out = {"threads": THREADS, "warm": WARM_RUNS, "power": C.power_state(), "rows": [],
           "queries": [f["name"] for f in corpus.manifest["families"]]}
    for key, label, index, extra in LATENCY_TOOLS:
        if not os.path.exists(INDEX[index]):
            out["rows"].append({"tool": key, "label": label, "error": "no index"})
            log(f"  latency [{key}]: no index")
            continue
        per_query, cold, inner, memory, hits, example = [], [], [], [], [], ""
        for family in corpus.manifest["families"]:
            structure = corpus.path[family["reference"]]
            selectors = family["query"].split(",")
            walls, timers = [], []
            for attempt in range(WARM_RUNS + 1):
                if index == "3dgrep":
                    result = C.grep3d_query(INDEX[index], structure, residues=",".join(selectors), extra=extra)
                else:
                    result = C.folddisco_query(INDEX[index], structure, C.folddisco_residues(selectors), extra)
                example = example or result["command"]
                if attempt == 0:
                    cold.append(result["wall_s"] * 1000.0)
                    hits.append(len(result["matches"]))
                    continue
                walls.append(result["wall_s"] * 1000.0)
                memory.append(result["peak_rss"])
                if "elapsed_ms" in result:
                    timers.append(result["elapsed_ms"])
            per_query.append(statistics.median(walls))
            if timers:
                inner.append(statistics.median(timers))
        row = {"tool": key, "label": label, "example": example, "process_ms": C.spread(per_query),
               "per_query_ms": per_query, "first_run_ms": cold, "peak_rss": max(memory), "hits": hits}
        if inner:
            row["search_ms"] = C.spread(inner)
            row["per_query_search_ms"] = inner
        out["rows"].append(row)
        log(f"  latency [{key}]: p50 {row['process_ms']['p50']:.1f} ms, p95 {row['process_ms']['p95']:.1f} ms"
            + (f"; search alone p50 {row['search_ms']['p50']:.1f} ms, p95 {row['search_ms']['p95']:.1f} ms" if inner else ""))
    return out


# ── judging hits ─────────────────────────────────────────────────────────────────────────────

def number_of(residue):
    return int(C.selector_parts(residue)[1].rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"))


def annotate(result, proteome):
    """Puts the UniProt accession on every match of `result`, and the lowest and mean pLDDT of the
    residues it matched. Returns the matches on reviewed proteins and how many were on others."""
    out, other = [], 0
    for match in result["matches"]:
        accession = accession_of(match["id"])
        if accession not in proteome.known:
            other += 1
            continue
        values = [proteome.plddt(accession, number_of(r)) for r in (match["residues"] or []) if r]
        values = [v for v in values if v is not None]
        out.append(dict(match, id=accession, min_plddt=min(values) if values else None,
                        mean_plddt=statistics.fmean(values) if values else None))
    return out, other


def confident(matches, floor):
    """The matches whose every matched residue has a pLDDT of at least `floor`."""
    return [m for m in matches if m["min_plddt"] is None or m["min_plddt"] >= floor]


def judged(matches, truth):
    """Structure-level metrics of `matches` (already in rank order), plus what the report needs
    about confidence: how many of the false positives sit on residues AlphaFold is not sure of."""
    pairs = [(m["id"], None if m["residues"] is None else frozenset(r for r in m["residues"] if r)) for m in matches]
    out = scoring.structure_level(pairs, truth)
    first = {}
    for m in matches:
        first.setdefault(m["id"], m)
    ranked = [(sid, scoring.judge(sid, residues, truth)) for sid, residues in scoring.per_structure(pairs)]
    ranked = [(sid, verdict) for sid, verdict in ranked if verdict != "neutral"]
    for k in (10, 50, 100):
        top = ranked[:k]
        out[f"precision_at_{k}"] = (sum(1 for _, verdict in top if verdict == "tp") / len(top)) if top else None
    wrong = [first[sid] for sid, verdict in ranked if verdict != "tp"]
    right = [first[sid] for sid, verdict in ranked if verdict == "tp"]
    out["fp_below_50"] = sum(1 for m in wrong if m["min_plddt"] is not None and m["min_plddt"] < 50)
    out["fp_below_70"] = sum(1 for m in wrong if m["min_plddt"] is not None and m["min_plddt"] < 70)
    out["tp_below_50"] = sum(1 for m in right if m["min_plddt"] is not None and m["min_plddt"] < 50)
    out["tp_below_70"] = sum(1 for m in right if m["min_plddt"] is not None and m["min_plddt"] < 70)
    if out["first_fp"] is not None:
        hit = first[out["first_fp"]["id"]]
        out["first_fp"].update({"rmsd": hit.get("rmsd"), "min_plddt": hit["min_plddt"], "residues": hit["residues"]})
    out["wrong"] = [{"id": m["id"], "rmsd": m.get("rmsd"), "min_plddt": m["min_plddt"]} for m in wrong[:200]]
    out["found"] = out["found"][:2000]
    return out


# ── the kinase screen ────────────────────────────────────────────────────────────────────────

# Kinases that imatinib is known to bind: its clinical targets (ABL1, KIT, PDGFRA, PDGFRB), the
# close relative ABL2, and the kinases it inhibits in profiling panels (DDR1, DDR2, CSF1R, LCK
# and, weakly, SRC). Named by gene.
IMATINIB_TARGETS = ["ABL1", "ABL2", "KIT", "PDGFRA", "PDGFRB", "DDR1", "DDR2", "CSF1R", "LCK", "SRC"]
KINASE_ARMS = [
    ("exact", "3dgrep `--ligand STI`, default", "3dgrep", []),
    ("exact_plddt", "3dgrep `--ligand STI --plddt-weight`", "3dgrep", ["--plddt-weight"]),
    ("exact_cacb", "3dgrep `--ligand STI --atoms cacb`", "3dgrep", ["--atoms", "cacb"]),
    ("exact_floor50", "3dgrep `--ligand STI --min-plddt 50`", "3dgrep", ["--min-plddt", "50"]),
    ("group", "3dgrep `--ligand STI --group`", "3dgrep_groups", ["--group"]),
    ("group_plddt", "3dgrep `--ligand STI --group --plddt-weight`", "3dgrep_groups", ["--group", "--plddt-weight"]),
]


def is_kinase(row):
    return "protein kinase superfamily" in row["Protein families"].lower()


def kinase_summary(matches, proteome, kinases, gene_to_accession):
    first, order = {}, []
    for m in matches:
        if m["id"] not in first:
            first[m["id"]] = m
            order.append(m["id"])
    found = [acc for acc in order if acc in kinases]
    out = {"matches": len(matches), "proteins": len(order), "kinases": len(found),
           "kinase_share": len(found) / len(order) if order else None, "targets": {}}
    for k in (10, 50, 100, 200):
        top = order[:k]
        out[f"kinases_in_top_{k}"] = sum(1 for acc in top if acc in kinases) if top else None
    first_other = next((i for i, acc in enumerate(order, start=1) if acc not in kinases), None)
    out["kinases_before_first_other"] = (first_other - 1) if first_other else len(order)
    if first_other:
        acc = order[first_other - 1]
        out["first_other"] = {"id": acc, "gene": proteome.gene(acc), "rank": first_other,
                              "families": proteome.rows[acc]["Protein families"], "rmsd": first[acc].get("rmsd"),
                              "matched": first[acc].get("matched"), "min_plddt": first[acc]["min_plddt"]}
    for gene in IMATINIB_TARGETS:
        acc = gene_to_accession.get(gene)
        if acc in first:
            out["targets"][gene] = {"rank": order.index(acc) + 1, "rmsd": first[acc].get("rmsd"),
                                    "matched": first[acc].get("matched"), "min_plddt": first[acc]["min_plddt"]}
        else:
            out["targets"][gene] = None
    out["top"] = [{"id": acc, "gene": proteome.gene(acc), "kinase": acc in kinases, "rmsd": first[acc].get("rmsd"),
                   "matched": first[acc].get("matched"), "min_plddt": first[acc]["min_plddt"],
                   "family": proteome.rows[acc]["Protein families"]} for acc in order[:40]]
    by_family = {}
    for acc in found:
        family = ", ".join(proteome.rows[acc]["Protein families"].split(", ")[1:2]) or "other"
        by_family[family] = by_family.get(family, 0) + 1
    out["by_family"] = dict(sorted(by_family.items(), key=lambda item: -item[1]))
    return out


def step_kinase(log, data):
    proteome = Proteome()
    corpus = tier2_corpus()
    structure = corpus.path["1IEP"]
    kinases = {acc for acc in proteome.known if is_kinase(proteome.rows[acc])}
    gene_to_accession = {proteome.rows[acc]["Gene Names (primary)"]: acc for acc in proteome.known}
    out = {"query": "1IEP --ligand STI", "kinases_modelled": len(kinases), "proteins": len(proteome.known),
           "targets": IMATINIB_TARGETS, "arms": {}, "power": C.power_state()}
    pocket = None
    for key, label, index, extra in KINASE_ARMS:
        if not os.path.exists(INDEX[index]):
            out["arms"][key] = {"label": label, "error": "no index"}
            continue
        runs = [C.grep3d_query(INDEX[index], structure, ligand="STI", extra=extra) for _ in range(4)]
        last = runs[-1]
        if "error" in last:
            out["arms"][key] = {"label": label, "error": last["error"], "command": last["command"]}
            log(f"  kinase [{key}]: ERROR {last['error']}")
            continue
        pocket = pocket or last["query_residues"]
        matches, other = annotate(last, proteome)
        cell = kinase_summary(matches, proteome, kinases, gene_to_accession)
        cell.update({"label": label, "command": last["command"], "pocket": last["query_residues"],
                     "truncated": last.get("truncated", False),
                     "unreviewed_matches": other, "first_run_ms": runs[0]["wall_s"] * 1000.0,
                     "process_ms": statistics.median(r["wall_s"] for r in runs[1:]) * 1000.0,
                     "search_ms": statistics.median(r["elapsed_ms"] for r in runs[1:]),
                     "peak_rss": max(r["peak_rss"] for r in runs[1:])})
        for floor in (50, 70):
            kept = kinase_summary(confident(matches, floor), proteome, kinases, gene_to_accession)
            cell[f"min_plddt_{floor}"] = {k: kept[k] for k in ("proteins", "kinases", "kinase_share", "kinases_in_top_50",
                                                               "kinases_in_top_100", "kinases_before_first_other", "targets")}
        out["arms"][key] = cell
        found = [gene for gene, hit in cell["targets"].items() if hit]
        log(f"  kinase [{key}]: {cell['proteins']} proteins hit, {cell['kinases']} of them kinases; "
            f"targets found {len(found)}/{len(IMATINIB_TARGETS)}; {cell['process_ms']:.0f} ms")
    if pocket and os.path.exists(INDEX["folddisco"]):
        residues = C.folddisco_residues(pocket)
        runs = [C.folddisco_query(INDEX["folddisco"], structure, residues) for _ in range(4)]
        last = runs[-1]
        if "error" in last:
            out["arms"]["folddisco"] = {"label": "Folddisco, default, the same residues", "error": last["error"], "command": last["command"]}
        else:
            matches, other = annotate(last, proteome)
            cell = kinase_summary(matches, proteome, kinases, gene_to_accession)
            cell.update({"label": "Folddisco, default, the same residues", "command": last["command"],
                         "unreviewed_matches": other, "first_run_ms": runs[0]["wall_s"] * 1000.0,
                         "process_ms": statistics.median(r["wall_s"] for r in runs[1:]) * 1000.0,
                         "peak_rss": max(r["peak_rss"] for r in runs[1:])})
            out["arms"]["folddisco"] = cell
            found = [gene for gene, hit in cell["targets"].items() if hit]
            log(f"  kinase [folddisco]: {cell['proteins']} proteins hit, {cell['kinases']} of them kinases; "
                f"targets found {len(found)}/{len(IMATINIB_TARGETS)}; {cell['process_ms']:.0f} ms")
    return out


# ── confidence weighting ─────────────────────────────────────────────────────────────────────

# What a family's query is judged against, fixed before any search of the proteome was run:
#
#   positives   reviewed human proteins that carry the family's Pfam accession (the membership
#               rule of the Milestone 8 corpus) and have an active site annotated in UniProt
#   neutral     family members with no annotated active site (pseudo-enzymes: the motif is not
#               there to be found, and a hit could not be checked), and the members of the
#               family's `neutral_families` in bench/mcsa_manifest.json
#   everything else is a false positive
#
# For the two three-residue triad queries the residues are checked too: a hit on a positive must
# lie on its annotated charge-relay residues, and a hit on any other protein with an annotated
# charge-relay triad (the convergent triads of other folds) is neutral when it lies on that
# triad and a false positive when it does not. For the zinc finger: positives are the proteins
# with a C2H2-type zinc finger annotated, a hit must lie inside one annotated finger, and
# proteins with any other zinc finger annotated or the keyword `Zinc` are neutral.
CHARGE_RELAY = "Charge relay system"
PLDDT_ARMS = [
    ("cacb", "`--atoms cacb`", ["--atoms", "cacb", "--partial", "strict"]),
    ("func", "`--atoms func`", ["--atoms", "func", "--partial", "strict"]),
    ("func_plddt", "`--atoms func --plddt-weight`", ["--atoms", "func", "--partial", "strict", "--plddt-weight"]),
    ("func_floor50", "`--atoms func --min-plddt 50`", ["--atoms", "func", "--partial", "strict", "--min-plddt", "50"]),
    ("auto", "`--atoms func --partial auto`", ["--atoms", "func", "--partial", "auto"]),
    ("auto_plddt", "`--atoms func --partial auto --plddt-weight`", ["--atoms", "func", "--partial", "auto", "--plddt-weight"]),
    ("auto_floor50", "`--atoms func --partial auto --min-plddt 50`", ["--atoms", "func", "--partial", "auto", "--min-plddt", "50"]),
]
# Derived from an arm's hits without another search: only hits whose every residue is confident.
# These were looked at first, at the two floors named before any search (50 and 70); the native
# `--min-plddt 50` arms above were added after them, at the floor that lost no positive.
PLDDT_FILTERS = [("func", 50), ("func", 70), ("func_plddt", 50), ("auto", 50), ("auto", 70)]


def family_truth(proteome, corpus, family, triad):
    members = proteome.with_pfam(family["pfam"])
    positives = {acc for acc in members if proteome.active_sites(acc)}
    neutral = members - positives
    for other in family["neutral_families"]:
        neutral |= proteome.with_pfam(corpus.families[other]["pfam"])
    truth = {"positives": positives, "neutral": neutral - positives, "controls": set(), "sites": {}}
    if triad:
        relays = {acc: proteome.active_sites(acc, CHARGE_RELAY) for acc in proteome.known}
        relays = {acc: frozenset(f"A:{n}" for n in numbers) for acc, numbers in relays.items() if len(numbers) >= 3}
        truth["sites"] = {acc: [site] for acc, site in relays.items()}
        truth["controls"] = set(relays) - positives - truth["neutral"]
    return truth


def finger_truth(proteome):
    positives, neutral, sites = set(), set(), {}
    for acc in proteome.known:
        fingers = proteome.zinc_fingers(acc, "C2H2-type")
        if fingers:
            positives.add(acc)
            sites[acc] = [frozenset(f"A:{n}" for n in range(first, last + 1)) for first, last in fingers]
        elif proteome.rows[acc]["Zinc finger"] or "Zinc" in proteome.rows[acc]["Keywords"].split(";"):
            neutral.add(acc)
    return {"positives": positives, "neutral": neutral, "controls": set(), "sites": sites}


def plddt_queries(proteome, corpus):
    """(name, kind, split, structure, residues, truth) of every query of the ablation."""
    out = []
    trypsin = corpus.families["trypsin"]
    for q in C.EXP1_QUERIES:
        if q["name"] == "serine_triad":
            # The generic triad: both serine-peptidase clans are right, as in the earlier tiers.
            truth = family_truth(proteome, corpus, dict(trypsin, neutral_families=[]), triad=True)
            more = family_truth(proteome, corpus, dict(corpus.families["subtilisin"], neutral_families=[]), triad=True)
            truth["positives"] |= more["positives"]
            truth["neutral"] = (truth["neutral"] | more["neutral"]) - truth["positives"]
            truth["controls"] -= truth["positives"] | truth["neutral"]
        else:
            truth = finger_truth(proteome)
        out.append((q["name"], "motif", "-", corpus.path[q["structure"]], q["residues"], truth))
    development = set(C.development_families([f["name"] for f in corpus.manifest["families"]]))
    for family in corpus.manifest["families"]:
        triad = len(family["query"].split(",")) == 3
        truth = family_truth(proteome, corpus, family, triad)
        split = "development" if family["name"] in development else "held out"
        out.append((family["name"], "family", split, corpus.path[family["reference"]], family["query"], truth))
    return out


def step_plddt(log, data):
    proteome = Proteome()
    corpus = tier2_corpus()
    out = {"arms": [[key, label] for key, label, _ in PLDDT_ARMS], "filters": PLDDT_FILTERS, "queries": {},
           "order": [], "proteins": len(proteome.known)}
    for name, kind, split, structure, residues, truth in plddt_queries(proteome, corpus):
        cell = {"kind": kind, "split": split, "structure": os.path.basename(structure), "residues": residues,
                "positives": len(truth["positives"]), "neutral": len(truth["neutral"]),
                "controls": len(truth["controls"]), "arms": {}}
        raw = {}
        for key, label, extra in PLDDT_ARMS:
            result = C.grep3d_query(INDEX["3dgrep"], structure, residues=residues, extra=extra)
            if "error" in result:
                cell["arms"][key] = {"error": result["error"], "command": result["command"]}
                log(f"  {name} [{key}]: ERROR {result['error']}")
                continue
            matches, other = annotate(result, proteome)
            raw[key] = matches
            scored = judged(matches, truth)
            scored.update({"command": result["command"], "matches": len(matches), "unreviewed_matches": other,
                           "wall_s": result["wall_s"], "search_ms": result["elapsed_ms"],
                           "truncated": result.get("truncated", False),
                           "matches_below_50": sum(1 for m in matches if m["min_plddt"] is not None and m["min_plddt"] < 50)})
            cell["arms"][key] = scored
            log(f"  {name} [{key}]: {scored['tp']}/{scored['positives']} positives, {scored['fp']} false "
                f"({scored['fp_below_50']} below pLDDT 50), ROC1 {scored['roc1']:.2f}, P@K {scored['precision_at_k']:.2f}")
        for key, floor in PLDDT_FILTERS:
            if key in raw:
                scored = judged(confident(raw[key], floor), truth)
                scored["matches"] = len(confident(raw[key], floor))
                cell["arms"][f"{key}_min{floor}"] = scored
        if os.path.exists(INDEX["folddisco"]):
            result = C.folddisco_query(INDEX["folddisco"], structure, C.folddisco_residues(residues.split(",")))
            if "error" in result:
                cell["arms"]["folddisco"] = {"error": result["error"], "command": result["command"]}
            else:
                matches, other = annotate(result, proteome)
                scored = judged(matches, truth)
                scored.update({"command": result["command"], "matches": len(matches), "unreviewed_matches": other,
                               "wall_s": result["wall_s"]})
                cell["arms"]["folddisco"] = scored
                log(f"  {name} [folddisco]: {scored['tp']}/{scored['positives']} positives, {scored['fp']} false, "
                    f"ROC1 {scored['roc1']:.2f}, P@K {scored['precision_at_k']:.2f}")
        out["queries"][name] = cell
        out["order"].append(name)
    return out


# ── main ─────────────────────────────────────────────────────────────────────────────────────

STEPS = ["corpus", "systems", "latency", "kinase", "plddt"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default=",".join(STEPS + ["report"]),
                        help="comma-separated: " + ", ".join(STEPS + ["report"]) + " (default: all)")
    args = parser.parse_args()
    wanted = set(args.only.split(","))

    def log(message):
        print(message, flush=True)

    for path in (GREP3D, FOLDDISCO, C.MANIFEST, UNIPROT, CIF_DIR):
        if not os.path.exists(path):
            sys.exit("missing: " + os.path.relpath(path, ROOT))
    os.makedirs(WORK, exist_ok=True)
    data = {}
    if os.path.exists(RAW):
        with open(RAW, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    blood = B.find_blood()
    data["environment"] = {
        "date": time.strftime("%Y-%m-%d"), "machine": B.machine_text(), "cpus": os.cpu_count(),
        "memory_gib": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / GIB, 1),
        "python": platform.python_version(),
        "versions": {"3dgrep": B.tool_version([GREP3D, "--version"]),
                     "blood": B.tool_version([blood, "--version"]) if blood else "blood version not read",
                     "folddisco": B.tool_version([FOLDDISCO, "version"])},
    }
    functions = {"corpus": lambda: step_corpus(log), "systems": lambda: step_systems(log, data),
                 "latency": lambda: step_latency(log, data), "kinase": lambda: step_kinase(log, data),
                 "plddt": lambda: step_plddt(log, data)}
    for name in STEPS:
        if name not in wanted:
            continue
        if name != "corpus" and "corpus" not in data:
            sys.exit("run the `corpus` step first")
        log(f"{name} ...")
        started = time.time()
        data[name] = functions[name]()
        log(f"{name} done in {time.time() - started:.0f} s")
        with open(RAW + ".part", "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1, default=sorted)
        os.replace(RAW + ".part", RAW)
    if "report" in wanted:
        absent = [name for name in STEPS if name not in data]
        if absent:
            sys.exit("no results yet for: " + ", ".join(absent))
        sibling("human_report").write_report(data, REPORT)
        log(f"wrote {os.path.relpath(REPORT, ROOT)}")


if __name__ == "__main__":
    main()
