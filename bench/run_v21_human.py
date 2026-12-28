#!/usr/bin/env python3
"""3dgrep v2.1 on the human proteome (section 4), on a laptop, beside v2.0, v0.1, Folddisco and
Foldseek run on the same laptop.

    python3 -I bench/run_v21_human.py index       build the indexes (size, time, memory)     12 threads, idle
    python3 -I bench/run_v21_human.py latency     query time over the 15 templates            12 threads, idle
    python3 -I bench/run_v21_human.py kinase      the imatinib pocket of 1IEP, the giants     12 threads, idle
    python3 -I bench/run_v21_human.py templates   true and false positives of the 15 templates  6 threads
    python3 -I bench/run_v21_human.py giants      a site deep inside each giant protein          6 threads
    python3 -I bench/run_v21_human.py report      the tables, as Markdown

The templates, their truth and the kinase screen are those of bench/run_paper_human.py (v2.0) and
bench/run_human_proteome_bench.py (v0.1), unchanged; the steps are theirs where they could be
used as they are. Every child process goes through bench/guard.py (one at a time, nice -n 15,
stopped at 14 GiB), nothing runs unless src/ is the frozen one, and every index is written
outside the package (../corpora/index_v21/human). Results go to bench/v21_human.json.

Folddisco's index of the 20,550 first windows is not built again: the one this laptop built for
the v0.1 study (bench/human_afdb/index/folddisco, 86 s and 13.1 GiB then, a gigabyte under the
watchdog's limit) is searched, and its build figures are quoted from bench/human_results.json.
"""

import argparse
import json
import os
import importlib.util
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def sibling(name):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


guard = sibling("guard")
PH = sibling("run_paper_human")
H, P, C = PH.H, PH.P, PH.C

V21 = os.path.join(HERE, "bin", "3dgrep_v21")
V20 = P.V2
V01 = P.V01
RAW = os.path.join(HERE, "v21_human.json")
OLD = os.path.join(HERE, "human_results.json")           # the v0.1 study, run on this laptop
WORK = os.path.join(guard.OUTSIDE, "index_v21", "human")
INDEX = {"v21_f1": os.path.join(WORK, "v21_f1.3dg"), "v21_multi": os.path.join(WORK, "v21_multi.3dg"),
         "v2_f1": os.path.join(WORK, "v2_f1.3dg"), "v2_multi": os.path.join(WORK, "v2_multi.3dg"),
         "v01": os.path.join(WORK, "v01.3dg"),
         "folddisco": os.path.join(HERE, "human_afdb", "index", "folddisco", "index"),
         "foldseek": os.path.join(WORK, "foldseek", "db")}
QUERY_LIMIT = 1200.0
BUILDS = 3

# (key, label, binary, index, extra arguments)
ARMS = [
    ("v21_f1", "v2.1, F1, default", V21, "v21_f1", []),
    ("v21_f1_sens", "v2.1, F1, `--sensitive`", V21, "v21_f1", ["--sensitive"]),
    ("v21_f1_strict", "v2.1, F1, `--strict`", V21, "v21_f1", ["--strict"]),
    ("v21_f1_fast", "v2.1, F1, `--fast`", V21, "v21_f1", ["--fast"]),
    ("v21_f1_flex", "v2.1, F1, `--flexible`", V21, "v21_f1", ["--flexible"]),
    ("v21_f1_plddt", "v2.1, F1, `--plddt-weight`", V21, "v21_f1", ["--plddt-weight"]),
    ("v21_f1_swap", "v2.1, F1, conservative completion (`--knobs swap_reach=1.1`)", V21, "v21_f1", ["--knobs", "swap_reach=1.1"]),
    ("v21_f1_einf", "v2.1, F1, `--max-evalue inf`", V21, "v21_f1", ["--max-evalue", "inf"]),
    ("v21_multi", "v2.1, F1..Fn, default", V21, "v21_multi", []),
    ("v21_multi_sens", "v2.1, F1..Fn, `--sensitive`", V21, "v21_multi", ["--sensitive"]),
    ("v21_multi_flex", "v2.1, F1..Fn, `--flexible`", V21, "v21_multi", ["--flexible"]),
    ("v2_f1", "v2.0, F1, rigid (default)", V20, "v2_f1", []),
    ("v2_f1_auto", "v2.0, F1, `--partial auto`", V20, "v2_f1", ["--partial", "auto"]),
    ("v2_f1_flex", "v2.0, F1, `--flexible`", V20, "v2_f1", ["--flexible"]),
    ("v2_multi", "v2.0, F1..Fn, rigid (default)", V20, "v2_multi", []),
    ("v01", "v0.1, F1 (default)", V01, "v01", []),
    ("v01_auto", "v0.1, F1, `--partial auto`", V01, "v01", ["--partial", "auto"]),
    ("foldseek", "Foldseek, F1, whole structure", None, "foldseek", []),
]
LABEL = {key: label for key, label, _, _, _ in ARMS}
LABEL.update({"folddisco": "Folddisco, F1, default", "folddisco_conf": "Folddisco, F1, `--confident`",
              "v2_f1_fixed": "v2.0, F1, `--calibrate fixed` (no mirror-image search)"})
LATENCY = [("v21_f1", []), ("v21_f1_fast", []), ("v21_f1_sens", []), ("v21_f1_strict", []), ("v21_f1_flex", []),
           ("v21_multi", []), ("v21_multi_flex", []), ("v2_f1", []), ("v2_f1_fixed", ["--calibrate", "fixed"]),
           ("v2_f1_flex", []), ("v2_multi", []), ("v01", []), ("folddisco", []), ("foldseek", [])]
KINASE = [
    ("v21_f1", "v2.1, F1, default", V21, "v21_f1", []),
    ("v21_f1_fast", "v2.1, F1, `--fast`", V21, "v21_f1", ["--fast"]),
    ("v21_f1_e1", "v2.1, F1, `--max-evalue 1`", V21, "v21_f1", ["--max-evalue", "1"]),
    ("v21_f1_flex", "v2.1, F1, `--flexible`", V21, "v21_f1", ["--flexible"]),
    ("v21_f1_plddt", "v2.1, F1, `--plddt-weight`", V21, "v21_f1", ["--plddt-weight"]),
    ("v21_multi", "v2.1, F1..Fn, default", V21, "v21_multi", []),
    ("v21_multi_flex", "v2.1, F1..Fn, `--flexible`", V21, "v21_multi", ["--flexible"]),
    ("v21_f1_group", "v2.1, F1, `--group`", V21, "v21_f1", ["--group"]),
    ("v21_multi_group_flex", "v2.1, F1..Fn, `--group --flexible`", V21, "v21_multi", ["--group", "--flexible"]),
    ("v2_f1", "v2.0, F1, rigid (default)", V20, "v2_f1", []),
    ("v2_multi", "v2.0, F1..Fn, rigid (default)", V20, "v2_multi", []),
    ("v01", "v0.1, F1 (default)", V01, "v01", []),
]
SHOWN = ["v21_f1", "v21_f1_sens", "v21_f1_fast", "v21_multi", "v2_f1", "v2_f1_auto", "v01", "folddisco", "folddisco_conf", "foldseek"]
PHOSPHATASE = "tyrosine_phosphatase"


def log(text):
    print(text, file=sys.stderr, flush=True)


def machine(args):
    """The state of the laptop before a step; a timing step wants the load under 1.0."""
    load = os.getloadavg()
    if load[0] >= 1.0 and not args.busy_ok:
        sys.exit(f"the machine is busy (load average {load[0]:.2f}); a timing pass wants it under 1.0")
    power = subprocess.run(["/usr/bin/pmset", "-g", "batt"], capture_output=True, text=True).stdout.splitlines()
    modes = subprocess.run(["/usr/bin/pmset", "-g"], capture_output=True, text=True).stdout
    low = [line.split()[-1] for line in modes.splitlines() if line.split() and line.split()[0] in ("lowpowermode", "powermode")]
    return {"load_average": [round(x, 2) for x in load], "cpus": os.cpu_count(),
            "date": time.strftime("%Y-%m-%d %H:%M:%S"), "threads": PH.THREADS,
            "power": power[0].strip() if power else "", "low_power_mode": low[0] if low else None}


def foldseek_search(structure, selectors):
    """Whole-structure search with the template's file; only the rows of the chains that hold
    the motif are kept. As C.foldseek_query, with its scratch folder outside the package
    (Foldseek leaves a link in it)."""
    chains = {s.split(":")[0] for s in selectors}
    scratch = tempfile.mkdtemp(prefix="foldseek_", dir=guard.SCRATCH)
    table = os.path.join(scratch, "out.m8")
    cmd = [C.FOLDSEEK, "easy-search", structure, INDEX["foldseek"], table, os.path.join(scratch, "tmp"),
           "--threads", str(PH.THREADS), "-v", "1"]
    done = C.run(cmd)
    out = {"command": C.shown(cmd).replace(scratch, "SCRATCH"), "code": done["code"], "wall_s": done["wall_s"],
           "peak_rss": done["peak_rss"], "matches": []}
    if done["code"] != 0 or not os.path.exists(table):
        out["error"] = C.last_lines(done["stderr"] or done["stdout"], 1)
    else:
        rows = []
        with open(table, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                cells = line.rstrip("\n").split("\t")
                if len(cells) < 12:
                    continue
                chain = cells[0].partition("_")[2]
                if chains and chain and chain not in chains:
                    continue
                rows.append((float(cells[11]), cells))
        rows.sort(key=lambda row: -row[0])
        for bits, cells in rows:
            out["matches"].append({"id": cells[1], "residues": None, "bits": bits, "foldseek_evalue": float(cells[10])})
    shutil.rmtree(scratch, ignore_errors=True)
    return out


def search(key, structure, residues=None, ligand=None, extra=None):
    if key == "foldseek":
        return foldseek_search(structure, residues)
    return PLAIN_SEARCH(key, structure, residues, ligand, extra)


PLAIN_SEARCH = PH.search


def wire(threads):
    guard.frozen_or_exit()
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(guard.SCRATCH, exist_ok=True)
    PH.RAW, PH.WORK, PH.INDEX, PH.ARMS, PH.LABEL, PH.LATENCY = RAW, WORK, INDEX, ARMS, LABEL, LATENCY
    PH.THREADS = P.THREADS = threads
    PH.search = search
    P.idle_or_exit = machine
    guard.install(H, "run_watched", "watched")
    # The two older runners each load their own copy of run_folddisco_comparison: both are wired.
    for module in (C, P.C):
        module.run = lambda cmd, env=None, cwd=ROOT: guard.run(cmd, env, cwd, time_limit=QUERY_LIMIT)
        module.B.run = lambda cmd, cwd=ROOT: guard.run(cmd, None, cwd)


# ── indexes ──────────────────────────────────────────────────────────────────────────────────

def step_index(data, args):
    out = data.setdefault("index", {})
    out["machine"] = machine(args)
    out["models"] = {"f1": len(os.listdir(PH.F1_DIR)),
                     "multi": len(os.listdir(PH.MULTI_DIR)) if os.path.isdir(PH.MULTI_DIR) else 0}
    env = {"BLOOD_THREADS": str(PH.THREADS)}
    wanted = args.only.split(",") if args.only else ["v21_f1", "v21_multi", "v2_f1", "v2_multi", "v01", "foldseek"]
    for key, binary, folder, times in (("v21_f1", V21, PH.F1_DIR, BUILDS), ("v21_multi", V21, PH.MULTI_DIR, BUILDS),
                                       ("v2_f1", V20, PH.F1_DIR, BUILDS), ("v2_multi", V20, PH.MULTI_DIR, BUILDS),
                                       ("v01", V01, PH.F1_DIR, 1)):
        if key not in wanted:
            continue
        if not os.path.isdir(folder):
            log(f"  {key}: no {folder}")
            continue
        rows = []
        for _ in range(times):
            if os.path.exists(INDEX[key]):
                os.remove(INDEX[key])
            rows.append(PH.built([binary, "index", folder, "--out", INDEX[key]], env, INDEX[key]))
            log(f"  {key}: {rows[-1]['bytes'] / C.MIB:.1f} MiB in {rows[-1]['wall_s']:.1f} s, "
                f"peak {rows[-1]['peak_rss'] / C.MIB:.0f} MiB  {rows[-1]['summary']}")
            if rows[-1]["code"] != 0:
                break
        out[key] = dict(rows[-1], wall_runs=[r["wall_s"] for r in rows], rss_runs=[r["peak_rss"] for r in rows],
                        wall_s=statistics.median(r["wall_s"] for r in rows), peak_rss=max(r["peak_rss"] for r in rows))
        PH.save(data)
    if "foldseek" in wanted:
        folder = os.path.dirname(INDEX["foldseek"])
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        out["foldseek"] = PH.built([C.FOLDSEEK, "createdb", PH.F1_DIR, INDEX["foldseek"], "--threads", str(PH.THREADS), "-v", "1"],
                                   None, INDEX["foldseek"], folder=folder)
        out["foldseek"]["structures"] = out["models"]["f1"]
        log(f"  foldseek: {out['foldseek']['bytes'] / C.MIB:.1f} MiB in {out['foldseek']['wall_s']:.1f} s, "
            f"peak {out['foldseek']['peak_rss'] / C.MIB:.0f} MiB")
        PH.save(data)


def old_folddisco():
    """Folddisco's build of this index on this laptop, as the v0.1 study recorded it."""
    try:
        with open(OLD) as handle:
            rows = json.load(handle)["systems"]["rows"]
    except (OSError, KeyError, ValueError):
        return None
    for row in rows:
        if "folddisco" in row.get("tool", "").lower() and row.get("wall_s"):
            return {"wall_s": row["wall_s"], "peak_rss": row["peak_rss"], "bytes": row.get("bytes"),
                    "threads": 12, "note": "built for the v0.1 study on this laptop; not built again"}
    return None


# ── the kinase screen ────────────────────────────────────────────────────────────────────────

def step_kinase(data, args):
    """PH.step_kinase with the arms of this study."""
    proteome = H.Proteome()
    corpus = H.tier2_corpus()
    structure = corpus.path["1IEP"]
    kinases = {acc for acc in proteome.known if H.is_kinase(proteome.rows[acc])}
    gene_to_accession = {proteome.rows[acc]["Gene Names (primary)"]: acc for acc in proteome.known}
    out = {"query": "1IEP --ligand STI", "kinases_modelled": len(kinases), "proteins": len(proteome.known),
           "targets": H.IMATINIB_TARGETS, "giants": {g: gene_to_accession.get(g) for g in PH.GIANTS},
           "arms": {}, "machine": machine(args)}
    pocket = None
    for key, label, binary, index, extra in KINASE:
        if not os.path.exists(INDEX[index]):
            continue
        runs = [P.grep_query(binary, INDEX[index], structure, None, extra, ligand="STI") for _ in range(2 if "--group" in extra else 4)]
        last = runs[-1]
        if "error" in last:
            out["arms"][key] = {"label": label, "error": last["error"], "command": last["command"]}
            log(f"  kinase [{key}]: ERROR {last['error']}")
            continue
        if key == "v21_f1":
            pocket = last["query_residues"]
        matches, other = H.annotate(last, proteome)
        cell = H.kinase_summary(matches, proteome, kinases, gene_to_accession)
        first = {}
        for m in matches:
            first.setdefault(m["id"], m)
        cell.update({"label": label, "command": last["command"], "pocket": last["query_residues"],
                     "truncated": last.get("truncated", False), "sigma0": last.get("sigma0"),
                     "unreviewed_matches": other, "first_run_ms": runs[0]["wall_s"] * 1000.0,
                     "process_ms": statistics.median(r["wall_s"] for r in runs[1:]) * 1000.0,
                     "search_ms": statistics.median(r["elapsed_ms"] for r in runs[1:]),
                     "peak_rss": max(r["peak_rss"] for r in runs[1:]),
                     "giants": PH.giants(matches, proteome, gene_to_accession, kinases)})
        if matches and matches[0].get("evalue") is not None:
            cell["by_evalue"] = {str(x): {"kinases": sum(1 for acc, m in first.items() if acc in kinases and m["evalue"] <= x),
                                          "others": sum(1 for acc, m in first.items() if acc not in kinases and m["evalue"] <= x)}
                                 for x in PH.E_LEVELS}
            cell["modes"] = {mode: sum(1 for m in first.values() if m.get("mode") == mode) for mode in ("rigid", "tethered", "two_lobe")}
            for hit in cell["top"]:
                hit["evalue"] = first[hit["id"]].get("evalue")
                hit["mode"] = first[hit["id"]].get("mode")
        out["arms"][key] = cell
        found = [gene for gene, hit in cell["targets"].items() if hit]
        log(f"  kinase [{key}]: {cell['proteins']} proteins hit, {cell['kinases']} of them kinases; "
            f"targets found {len(found)}/{len(H.IMATINIB_TARGETS)}; giants "
            + ", ".join(f"{g} {'#' + str(h['rank']) if h else '-'}" for g, h in cell["giants"].items())
            + f"; {cell['process_ms']:.0f} ms, peak {cell['peak_rss'] / C.MIB:.0f} MiB")
        data["kinase"] = out
        PH.save(data)
    if pocket:
        for key, more in (("folddisco", []), ("folddisco_conf", ["--confident"])):
            runs = [C.folddisco_query(INDEX["folddisco"], structure, C.folddisco_residues(pocket), more, threads=PH.THREADS) for _ in range(4)]
            last = runs[-1]
            if "error" in last:
                out["arms"][key] = {"label": LABEL[key] + ", the same residues", "error": last["error"], "command": last["command"]}
                continue
            matches, other = H.annotate(last, proteome)
            cell = H.kinase_summary(matches, proteome, kinases, gene_to_accession)
            cell.update({"label": LABEL[key] + ", the same residues", "command": last["command"],
                         "unreviewed_matches": other, "first_run_ms": runs[0]["wall_s"] * 1000.0,
                         "process_ms": statistics.median(r["wall_s"] for r in runs[1:]) * 1000.0,
                         "peak_rss": max(r["peak_rss"] for r in runs[1:]),
                         "giants": PH.giants(matches, proteome, gene_to_accession, kinases)})
            out["arms"][key] = cell
            log(f"  kinase [{key}]: {cell['proteins']} proteins hit, {cell['kinases']} of them kinases; {cell['process_ms']:.0f} ms")
    data["kinase"] = out
    PH.save(data)


def step_giants(data, args):
    """PH.step_giants, searching with v2.1: its two index names stand for the v2.1 indexes."""
    PH.INDEX = dict(INDEX, v2_f1=INDEX["v21_f1"], v2_multi=INDEX["v21_multi"])
    P.V2 = V21
    try:
        PH.step_giants(data, args)
    finally:
        PH.INDEX = INDEX
        P.V2 = V20


# ── the report ───────────────────────────────────────────────────────────────────────────────

def conditions(data):
    """The state of the laptop at the start of each step: what every timing table is read against."""
    mode = {"0": "automatic", "1": "low power", "2": "high power"}
    print("| Step | Started | Threads | Load average (1, 5, 15 min) | Power source | Power mode |\n|---|---|---:|---|---|---|")
    for step in ("index", "latency", "kinase", "templates", "giants"):
        m = data.get(step, {}).get("machine")
        if m:
            source = "mains" if "AC Power" in m.get("power", "") else "battery" if "Battery" in m.get("power", "") else "?"
            print(f"| {step} | {m['date']} | {m['threads']} | {', '.join(f'{x:.2f}' for x in m['load_average'])} | {source} | "
                  f"{mode.get(str(m.get('low_power_mode')), m.get('low_power_mode'))} |")
    print()


def evalue_levels(templates, keys):
    """Section 4.6 for every arm: what each E-value level keeps, summed over the templates.

    The tools without an E-value are listed under "any E" alone, so that the levels are read against them."""
    levels = PH.E_LEVELS
    names = templates["order"]
    print("**E-value as a cut-off, every search, summed over the 15 templates** (proteins found: positives / false positives)\n")
    print("| Search | " + " | ".join(f"E ≤ {x:g}" for x in levels) + " | any E |\n|---|" + "---:|" * (len(levels) + 1))
    print("| matches expected by chance in 15 searches | " + " | ".join(f"{15 * x:g}" for x in levels) + " | |")
    for k in keys:
        arms = [templates["queries"][n]["arms"].get(k) for n in names]
        arms = [a for a in arms if a and "error" not in a]
        if not arms:
            continue
        total = f"{sum(a['tp'] for a in arms):,} / {sum(a['fp'] for a in arms):,}"
        if not any("by_evalue" in a for a in arms):
            print(f"| {LABEL[k]} (no E-value) | " + " | ".join("–" for _ in levels) + f" | {total} |")
            continue
        cells = [f"{sum(PH.at_level(a, x, 'tp') for a in arms):,} / {sum(PH.at_level(a, x, 'fp') for a in arms):,}" for x in levels]
        print(f"| {LABEL[k]}{LAPTOP_V20 if k.startswith('v2_') else ''} | " + " | ".join(cells) + f" | {total} |")
    released = released_v20().get("templates")
    if released:
        for k, label in (("v2_f1", "rigid (default)"), ("v2_f1_auto", "`--partial auto`"), ("v2_f1_flex", "`--flexible`"), ("v2_multi", "F1..Fn, rigid (default)")):
            arms = [released["queries"][n]["arms"].get(k) for n in released["order"]]
            arms = [a for a in arms if a and "error" not in a]
            if arms and any("by_evalue" in a for a in arms):
                cells = [f"{sum(PH.at_level(a, x, 'tp') for a in arms):,} / {sum(PH.at_level(a, x, 'fp') for a in arms):,}" for x in levels]
                print(f"| v2.0 as released, {label} [delta run, 27 Dec 2026] | " + " | ".join(cells)
                      + f" | {sum(a['tp'] for a in arms):,} / {sum(a['fp'] for a in arms):,} |")
    print()


LAPTOP_V20 = " [laptop build of v2.0]"


def released_v20():
    """The v2.0 human-proteome results as measured on delta with the released binary (archived, read only)."""
    path = os.path.join(HERE, "archive_v20", "paper_human.json")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def kinase_levels(kinase):
    """Section 4.7's E-value table for every arm of the kinase screen, with what each returns at any E."""
    levels = PH.E_LEVELS
    print("**E-value as a cut-off in the kinase screen, every search** (protein kinases / other proteins)\n")
    print("| Search | " + " | ".join(f"E ≤ {x:g}" for x in levels) + " | any E |\n|---|" + "---:|" * (len(levels) + 1))
    for key, cell in kinase["arms"].items():
        if "error" in cell or "kinases" not in cell:
            continue
        total = f"{cell['kinases']:,} / {cell['proteins'] - cell['kinases']:,}"
        if "by_evalue" in cell:
            mark = LAPTOP_V20 if key.startswith("v2_") else ""
            print(f"| {cell['label']}{mark} | " + " | ".join(f"{cell['by_evalue'][str(x)]['kinases']} / {cell['by_evalue'][str(x)]['others']}" for x in levels) + f" | {total} |")
        else:
            print(f"| {cell['label']} (no E-value) | " + " | ".join("–" for _ in levels) + f" | {total} |")
    released = released_v20().get("kinase", {}).get("arms", {})
    for key in ("v2_f1", "v2_multi"):
        cell = released.get(key)
        if cell and "by_evalue" in cell:
            label = cell["label"].replace("v2, ", "v2.0 as released, ")
            print(f"| {label} [delta run, 27 Dec 2026] | " + " | ".join(f"{cell['by_evalue'][str(x)]['kinases']} / {cell['by_evalue'][str(x)]['others']}" for x in levels)
                  + f" | {cell['kinases']:,} / {cell['proteins'] - cell['kinases']:,} |")
    print()


def step_report(data):
    conditions(data)
    index = data.get("index", {})
    if index:
        m = index["machine"]
        print(f"Models: {index['models']['f1']:,} first windows, {index['models']['multi']:,} windows in all. "
              f"Builds at {m['threads']} threads, load average {m['load_average'][0]} at the start, {m['power']}.\n")
        print("| Index | Models | Size | KiB / model | Build time | Peak RSS |\n|---|---:|---:|---:|---:|---:|")
        names = {"v21_f1": "3dgrep v2.1 (`3DGIDX06`), F1", "v21_multi": "3dgrep v2.1 (`3DGIDX06`), F1..Fn",
                 "v2_f1": "3dgrep v2.0 (`3DGIDX05`), F1", "v2_multi": "3dgrep v2.0 (`3DGIDX05`), F1..Fn",
                 "v01": "3dgrep v0.1 (`3DGIDX04`), F1", "foldseek": "Foldseek database, F1"}
        for key in names:
            b = index.get(key)
            if not b:
                continue
            if b.get("error"):
                print(f"| {names[key]} | | failed: {b['error']} | | | |")
                continue
            n = b.get("structures") or index["models"]["f1"]
            runs = f" (median of {len(b['wall_runs'])}: {', '.join(f'{w:.1f}' for w in b['wall_runs'])})" if len(b.get("wall_runs", [])) > 1 else ""
            print(f"| {names[key]} | {n:,} | {b['bytes'] / C.MIB:.1f} MiB | {b['bytes'] / 1024 / n:.1f} | "
                  f"{b['wall_s']:.1f} s{runs} | {b['peak_rss'] / C.MIB:.0f} MiB |")
        old = old_folddisco()
        size = C.folder_bytes(os.path.dirname(INDEX["folddisco"])) if os.path.isdir(os.path.dirname(INDEX["folddisco"])) else 0
        if old:
            print(f"| Folddisco, F1 (built for the v0.1 study on this laptop, not built again) | {index['models']['f1']:,} | "
                  f"{size / C.MIB:.1f} MiB | {size / 1024 / index['models']['f1']:.1f} | {old['wall_s']:.1f} s | {old['peak_rss'] / C.MIB:.0f} MiB |")
        for key in ("v21_f1", "v21_multi"):
            if index.get(key, {}).get("summary"):
                print(f"\n`{key}`: {index[key]['summary']}")
        print()
    templates = data.get("templates")
    if templates:
        keys = [a[0] for a in ARMS] + ["folddisco", "folddisco_conf"]
        names = templates["order"]
        print(f"**The 15 templates, summed** ({templates['proteins']:,} reviewed proteins; {templates['machine']['threads']} threads)\n")
        print("| Search | TP | FP | FP below pLDDT 50 | Mean sens. to 1st FP | Mean AP | Development families TP / FP | Held-out families TP / FP |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|")
        for k in keys:
            arms = [(n, templates["queries"][n]["arms"].get(k)) for n in names]
            good = [(n, a) for n, a in arms if a and "error" not in a]
            if not good:
                continue
            part = lambda split: " / ".join(str(sum(a[f] for n, a in good if templates["queries"][n]["split"] == split)) for f in ("tp", "fp"))
            bad = f" ({len(arms) - len(good)} failed)" if len(good) < len(arms) else ""
            print(f"| {LABEL[k]}{bad} | {sum(a['tp'] for _, a in good):,} | {sum(a['fp'] for _, a in good):,} | "
                  f"{sum(a['fp_below_50'] for _, a in good):,} | {100 * statistics.fmean(a['roc1'] for _, a in good):.1f}% | "
                  f"{100 * statistics.fmean(a['average_precision'] for _, a in good):.1f}% | {part('development')} | {part('held out')} |")
        print()
        cell = templates["queries"].get(PHOSPHATASE)
        if cell:
            print(f"**The tyrosine phosphatases (1BZC, {cell['residues']}; {cell['positives']} positives)**\n")
            print("| Search | Found | False positives | Sens. to 1st FP | AP |\n|---|---:|---:|---:|---:|")
            for k in keys:
                a = cell["arms"].get(k)
                if a and "error" not in a:
                    print(f"| {LABEL[k]} | {a['tp']} / {a['positives']} | {a['fp']} | {100 * a['roc1']:.0f}% | {100 * a['average_precision']:.1f}% |")
            print()
        evalue_levels(templates, keys)
        PH.ARMS = [a for a in ARMS if a[0] in SHOWN]
    rest = {k: v for k, v in data.items() if k != "index"}
    PH.step_report(rest)
    PH.ARMS = ARMS
    if data.get("kinase"):
        kinase_levels(data["kinase"])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["index", "latency", "templates", "kinase", "giants", "report"])
    parser.add_argument("--only", help="index: only these indexes, comma-separated")
    parser.add_argument("--threads", type=int, help="threads (default: 12 for index, latency and kinase; 6 for the counts)")
    parser.add_argument("--busy-ok", action="store_true", help="run even when the load average is 1.0 or more (counts only)")
    args = parser.parse_args()
    timed = args.step in ("index", "latency", "kinase")
    wire(args.threads or (12 if timed else 6))
    if not timed:
        args.busy_ok = True
    data = PH.load()
    if args.step == "index":
        step_index(data, args)
    elif args.step == "latency":
        PH.step_latency(data, args)
    elif args.step == "templates":
        PH.step_templates(data, args)
    elif args.step == "kinase":
        step_kinase(data, args)
    elif args.step == "giants":
        step_giants(data, args)
    else:
        step_report(data)
    for cmd, why in guard.KILLED:
        log(f"  stopped by the watchdog: {cmd}: {why}")
    if guard.KILLED:
        data.setdefault("stopped", []).extend([list(k) for k in guard.KILLED])
        PH.save(data)


if __name__ == "__main__":
    main()
