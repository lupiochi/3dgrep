#!/usr/bin/env python3
"""The human proteome part of bench/PAPER_BENCHMARK.md: 3dgrep v2 on AlphaFold's models of
UP000005640, the first window of every protein (F1) and every window (F1..Fn), beside 3dgrep
v0.1 and Folddisco on the first windows.

    python3 -I bench/run_paper_human.py index       build the four indexes (size, time, memory)
    python3 -I bench/run_paper_human.py latency     query time over the 15 templates
    python3 -I bench/run_paper_human.py templates   true and false positives of the 15 templates
    python3 -I bench/run_paper_human.py kinase      the imatinib pocket of 1IEP against the kinome
    python3 -I bench/run_paper_human.py giants      a site deep inside each giant protein, searched for
    python3 -I bench/run_paper_human.py report      the tables, as Markdown, on standard output

The models come from bench/fetch_human_proteome.py (run twice: plain, then `--fragments`). The
templates, what each is judged against and the kinase screen are those of
bench/run_human_proteome_bench.py (the v0.1 study), unchanged. Results go to
bench/paper_human.json.
"""

import argparse
import glob
import importlib.util
import json
import os
import re
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


H = sibling("run_human_proteome_bench")
P = sibling("run_paper_benchmark")
C = H.C

RAW = os.path.join(HERE, "paper_human.json")
F1_DIR = os.path.join(HERE, "human_afdb", "cif")
MULTI_DIR = os.path.join(HERE, "human_afdb", "cif_multi")
WORK = os.path.join(HERE, "human_afdb", "index_paper")
INDEX = {"v2_f1": os.path.join(WORK, "v2_f1.3dg"), "v2_multi": os.path.join(WORK, "v2_multi.3dg"),
         "v01": os.path.join(WORK, "v01.3dg"), "folddisco": os.path.join(WORK, "folddisco", "index")}
THREADS = 12
WARM_RUNS = 5
V2_BUILDS = 3
GIANTS = ["TTN", "OBSCN", "ATM", "PRKDC", "BRCA2"]
# Where a site is taken from each giant protein, in the protein's own numbering: UniProt's
# active-site residue of the kinase domain of TTN and of both kinase domains of OBSCN, the
# aspartate of the catalytic loop of the two PI3K-like kinases, and a residue of BRCA2's
# DNA-binding domain. All lie beyond residue 1,400, the end of the first window.
GIANT_PLACES = [("TTN", 32298), ("OBSCN", 6587), ("OBSCN", 7791), ("ATM", 2870), ("PRKDC", 3922), ("BRCA2", 2723)]
WINDOW_STEP, CORE_FROM, CORE_TO = 200, 601, 800     # src/core/fragments.blood
E_LEVELS = [0.01, 0.1, 1.0, 10.0]

# (key, label, binary, index, extra arguments)
ARMS = [
    ("v2_f1", "v2, F1, rigid (default)", P.V2, "v2_f1", []),
    ("v2_f1_flex", "v2, F1, `--flexible`", P.V2, "v2_f1", ["--flexible"]),
    ("v2_f1_auto", "v2, F1, `--partial auto`", P.V2, "v2_f1", ["--partial", "auto"]),
    ("v2_f1_plddt", "v2, F1, `--plddt-weight`", P.V2, "v2_f1", ["--plddt-weight"]),
    ("v2_multi", "v2, F1..Fn, rigid (default)", P.V2, "v2_multi", []),
    ("v2_multi_flex", "v2, F1..Fn, `--flexible`", P.V2, "v2_multi", ["--flexible"]),
    ("v01", "v0.1, F1 (default)", P.V01, "v01", []),
    ("v01_auto", "v0.1, F1, `--partial auto`", P.V01, "v01", ["--partial", "auto"]),
]
LABEL = {key: label for key, label, _, _, _ in ARMS}
LABEL.update({"folddisco": "Folddisco, F1, default", "folddisco_conf": "Folddisco, F1, `--confident`"})
LATENCY = [("v2_f1", []), ("v2_f1_fixed", ["--calibrate", "fixed"]), ("v2_f1_flex", ["--flexible"]),
           ("v2_multi", []), ("v2_multi_flex", ["--flexible"]), ("v01", []), ("folddisco", [])]
LABEL["v2_f1_fixed"] = "v2, F1, `--calibrate fixed` (no mirror-image search)"


def log(text):
    print(text, file=sys.stderr, flush=True)


def load():
    if os.path.exists(RAW):
        with open(RAW) as handle:
            return json.load(handle)
    return {}


def save(data):
    with open(RAW + ".part", "w") as out:
        json.dump(data, out)
        out.write("\n")
    os.replace(RAW + ".part", RAW)


def arm_of(key):
    for arm in ARMS:
        if arm[0] == key:
            return arm
    raise KeyError(key)


def search(key, structure, residues=None, ligand=None, extra=None):
    """One search of arm `key` (`extra` in place of the arm's own arguments when given)."""
    if key.startswith("folddisco"):
        more = ["--confident"] if key == "folddisco_conf" else []
        return C.folddisco_query(INDEX["folddisco"], structure, C.folddisco_residues(residues), more, threads=THREADS)
    base = key if extra is None else {"v2_f1_fixed": "v2_f1"}.get(key, key)
    _, _, binary, index, own = arm_of(base)
    return P.grep_query(binary, INDEX[index], structure, residues, own if extra is None else extra, ligand=ligand)


# ── indexes ──────────────────────────────────────────────────────────────────────────────────

def built(cmd, env, out_path, folder=None):
    done = H.run_watched(cmd, env, time_limit=6 * 3600)
    size = 0
    if done["code"] == 0:
        size = C.folder_bytes(folder) if folder else os.path.getsize(out_path)
    row = {"command": C.shown(cmd, env), "code": done["code"], "wall_s": done["wall_s"], "peak_rss": done["peak_rss"],
           "bytes": size, "summary": C.B.first_line(done["stdout"]) if not folder else ""}
    found = re.search(r"indexed (\d+) structures \((\d+) residues, (\d+) residue pairs\)", done["stdout"])
    if found:
        row.update(structures=int(found.group(1)), residues=int(found.group(2)), pairs=int(found.group(3)))
    else:
        found = re.search(r"indexed (\d+) structures", done["stdout"])
        if found:
            row["structures"] = int(found.group(1))
    row["skipped"] = sum(1 for line in done["stdout"].splitlines() if line.startswith("skipped "))
    if done["code"] != 0:
        row["error"] = C.last_lines(done["stderr"] or done["stdout"], 2)
    return row


def step_index(data, args):
    out = data.setdefault("index", {})
    out["machine"] = P.idle_or_exit(args)
    out["models"] = {"f1": len(os.listdir(F1_DIR)), "multi": len(os.listdir(MULTI_DIR)) if os.path.isdir(MULTI_DIR) else 0}
    os.makedirs(WORK, exist_ok=True)
    env = {"BLOOD_THREADS": str(THREADS)}
    wanted = args.only.split(",") if args.only else ["v2_f1", "v2_multi", "v01", "folddisco"]
    for key, folder in (("v2_f1", F1_DIR), ("v2_multi", MULTI_DIR)):
        if key not in wanted:
            continue
        rows = []
        for _ in range(V2_BUILDS):
            if os.path.exists(INDEX[key]):
                os.remove(INDEX[key])
            rows.append(built([P.V2, "index", folder, "--out", INDEX[key]], env, INDEX[key]))
            log(f"  {key}: {rows[-1]['bytes'] / C.MIB:.1f} MiB in {rows[-1]['wall_s']:.1f} s, "
                f"peak {rows[-1]['peak_rss'] / C.MIB:.0f} MiB  {rows[-1]['summary']}")
            if rows[-1]["code"] != 0:
                break
        out[key] = dict(rows[-1], wall_runs=[r["wall_s"] for r in rows], rss_runs=[r["peak_rss"] for r in rows],
                        wall_s=statistics.median(r["wall_s"] for r in rows), peak_rss=max(r["peak_rss"] for r in rows))
        save(data)
    if "v01" in wanted:
        if os.path.exists(INDEX["v01"]):
            os.remove(INDEX["v01"])
        out["v01"] = built([P.V01, "index", F1_DIR, "--out", INDEX["v01"]], env, INDEX["v01"])
        log(f"  v01: {out['v01']['bytes'] / C.MIB:.1f} MiB in {out['v01']['wall_s']:.1f} s, peak {out['v01']['peak_rss'] / C.MIB:.0f} MiB")
        save(data)
    if "folddisco" in wanted:
        import shutil
        folder = os.path.dirname(INDEX["folddisco"])
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        out["folddisco"] = built([C.FOLDDISCO, "index", "-p", F1_DIR, "-i", INDEX["folddisco"], "-t", str(THREADS)],
                                 None, INDEX["folddisco"], folder=folder)
        out["folddisco"]["structures"] = out["models"]["f1"]
        log(f"  folddisco: {out['folddisco']['bytes'] / C.MIB:.1f} MiB in {out['folddisco']['wall_s']:.1f} s, "
            f"peak {out['folddisco']['peak_rss'] / C.MIB:.0f} MiB")
        save(data)


# ── latency ──────────────────────────────────────────────────────────────────────────────────

def step_latency(data, args):
    proteome = H.Proteome()
    corpus = H.tier2_corpus()
    queries = H.plddt_queries(proteome, corpus)
    out = {"machine": P.idle_or_exit(args), "threads": THREADS, "warm": WARM_RUNS, "rows": {},
           "queries": [q[0] for q in queries]}
    for key, extra in LATENCY:
        per_query, cold, inner, memory, hits, example = [], [], [], [], [], ""
        for name, _, _, structure, residues, _ in queries:
            selectors = residues.split(",")
            walls, timers = [], []
            for attempt in range(WARM_RUNS + 1):
                result = search(key, structure, selectors, extra=None if key.startswith("folddisco") else
                                (extra if key not in {a[0] for a in ARMS} else None))
                if "error" in result:
                    log(f"  latency [{key}] {name}: ERROR {result['error']}")
                    break
                example = example or result["command"]
                if attempt == 0:
                    cold.append(result["wall_s"] * 1000.0)
                    hits.append(len(result["matches"]))
                    continue
                walls.append(result["wall_s"] * 1000.0)
                memory.append(result["peak_rss"])
                if "elapsed_ms" in result:
                    timers.append(result["elapsed_ms"])
            if walls:
                per_query.append(statistics.median(walls))
            if timers:
                inner.append(statistics.median(timers))
        row = {"example": example, "process_ms": C.spread(per_query), "per_query_ms": per_query,
               "first_run_ms": cold, "peak_rss": max(memory) if memory else 0, "hits": hits}
        if inner:
            row["search_ms"] = C.spread(inner)
        out["rows"][key] = row
        log(f"  latency [{key}]: p50 {row['process_ms']['p50']:.1f} ms, p95 {row['process_ms']['p95']:.1f} ms"
            + (f"; search alone p50 {row['search_ms']['p50']:.1f} ms, p95 {row['search_ms']['p95']:.1f} ms" if inner else ""))
    data["latency"] = out
    save(data)


# ── the 15 templates ─────────────────────────────────────────────────────────────────────────

def scored(result, proteome, truth):
    matches, other = H.annotate(result, proteome)
    cell = H.judged(matches, truth)
    first = {}
    for m in matches:
        first.setdefault(m["id"], m)
    wrong = {w["id"] for w in cell["wrong"]}
    keep = {k: cell[k] for k in ("positives", "tp", "fp", "fn", "roc1", "average_precision", "precision_at_k",
                                 "tp_before_first_fp", "first_fp", "fp_below_50", "fp_below_70", "tp_below_50")}
    keep.update({"matches": len(matches), "unreviewed_matches": other, "wall_s": result["wall_s"],
                 "search_ms": result.get("elapsed_ms"), "sigma0": result.get("sigma0"), "command": result["command"],
                 "found": cell["found"]})
    if matches and matches[0].get("evalue") is not None:
        # How many proteins of each kind at each E-value: the E-value as a cut-off.
        keep["by_evalue"] = {str(x): {"tp": sum(1 for sid in cell["found"] if first[sid]["evalue"] <= x),
                                      "fp": sum(1 for sid in wrong if first[sid]["evalue"] <= x)} for x in E_LEVELS}
        keep["modes"] = {mode: sum(1 for sid in cell["found"] if first[sid].get("mode") == mode)
                         for mode in ("rigid", "tethered", "two_lobe")}
        keep["fp_modes"] = {mode: sum(1 for sid in wrong if first[sid].get("mode") == mode)
                            for mode in ("rigid", "tethered", "two_lobe")}
    return keep, matches


def step_templates(data, args):
    proteome = H.Proteome()
    corpus = H.tier2_corpus()
    out = {"proteins": len(proteome.known), "queries": {}, "order": [], "machine": P.idle_or_exit(args)}
    for name, kind, split, structure, residues, truth in H.plddt_queries(proteome, corpus):
        selectors = residues.split(",")
        cell = {"kind": kind, "split": split, "structure": os.path.basename(structure), "residues": residues,
                "positives": len(truth["positives"]), "neutral": len(truth["neutral"]), "arms": {}}
        for key in [a[0] for a in ARMS] + ["folddisco", "folddisco_conf"]:
            result = search(key, structure, selectors)
            if "error" in result:
                cell["arms"][key] = {"error": result["error"], "command": result["command"]}
                log(f"  {name} [{key}]: ERROR {result['error']}")
                continue
            keep, _ = scored(result, proteome, truth)
            cell["arms"][key] = keep
            log(f"  {name} [{key}]: {keep['tp']}/{keep['positives']} positives, {keep['fp']} false "
                f"({keep['fp_below_50']} below pLDDT 50), sens. to 1st FP {keep['roc1']:.2f}, AP {keep['average_precision']:.2f}")
        out["queries"][name] = cell
        out["order"].append(name)
        data["templates"] = out
        save(data)


# ── the kinase screen ────────────────────────────────────────────────────────────────────────

def giants(matches, proteome, gene_to_accession, kinases):
    order, first = [], {}
    for m in matches:
        if m["id"] not in first:
            first[m["id"]] = m
            order.append(m["id"])
    out = {}
    for gene in GIANTS:
        acc = gene_to_accession.get(gene)
        hit = first.get(acc)
        out[gene] = None if hit is None else {
            "accession": acc, "rank": order.index(acc) + 1, "model": hit.get("model"), "rmsd": hit.get("rmsd"),
            "evalue": hit.get("evalue"), "matched": hit.get("matched"), "mode": hit.get("mode"),
            "residues": hit.get("residues"), "kinase_family": acc in kinases,
            "all_models": sorted({m.get("model") for m in matches if m["id"] == acc and m.get("model")})}
    return out


def step_kinase(data, args):
    proteome = H.Proteome()
    corpus = H.tier2_corpus()
    structure = corpus.path["1IEP"]
    kinases = {acc for acc in proteome.known if H.is_kinase(proteome.rows[acc])}
    gene_to_accession = {proteome.rows[acc]["Gene Names (primary)"]: acc for acc in proteome.known}
    out = {"query": "1IEP --ligand STI", "kinases_modelled": len(kinases), "proteins": len(proteome.known),
           "targets": H.IMATINIB_TARGETS, "giants": {g: gene_to_accession.get(g) for g in GIANTS},
           "arms": {}, "machine": P.idle_or_exit(args)}
    pocket = None
    more = [("v2_f1_group", "v2, F1, `--group`", P.V2, "v2_f1", ["--group"]),
            ("v2_multi_group_flex", "v2, F1..Fn, `--group --flexible`", P.V2, "v2_multi", ["--group", "--flexible"])]
    for key, label, binary, index, extra in [a for a in ARMS if a[0] != "v2_f1_auto" and a[0] != "v01_auto"] + more:
        # Four runs, the first left out of the median; two of the `--group` searches, which take minutes.
        runs = [P.grep_query(binary, INDEX[index], structure, None, extra, ligand="STI") for _ in range(2 if "--group" in extra else 4)]
        last = runs[-1]
        if "error" in last:
            out["arms"][key] = {"label": label, "error": last["error"], "command": last["command"]}
            log(f"  kinase [{key}]: ERROR {last['error']}")
            continue
        if key == "v2_f1":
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
                     "giants": giants(matches, proteome, gene_to_accession, kinases)})
        if matches and matches[0].get("evalue") is not None:
            cell["by_evalue"] = {str(x): {"kinases": sum(1 for acc, m in first.items() if acc in kinases and m["evalue"] <= x),
                                          "others": sum(1 for acc, m in first.items() if acc not in kinases and m["evalue"] <= x)}
                                 for x in E_LEVELS}
            cell["modes"] = {mode: sum(1 for m in first.values() if m.get("mode") == mode) for mode in ("rigid", "tethered", "two_lobe")}
            for hit in cell["top"]:
                hit["evalue"] = first[hit["id"]].get("evalue")
                hit["mode"] = first[hit["id"]].get("mode")
        out["arms"][key] = cell
        found = [gene for gene, hit in cell["targets"].items() if hit]
        log(f"  kinase [{key}]: {cell['proteins']} proteins hit, {cell['kinases']} of them kinases; "
            f"targets found {len(found)}/{len(H.IMATINIB_TARGETS)}; giants "
            + ", ".join(f"{g} {'#' + str(h['rank']) if h else '-'}" for g, h in cell["giants"].items())
            + f"; {cell['process_ms']:.0f} ms")
        data["kinase"] = out
        save(data)
    if pocket:
        runs = [C.folddisco_query(INDEX["folddisco"], structure, C.folddisco_residues(pocket), threads=THREADS) for _ in range(4)]
        last = runs[-1]
        if "error" in last:
            out["arms"]["folddisco"] = {"label": LABEL["folddisco"] + ", the same residues", "error": last["error"], "command": last["command"]}
        else:
            matches, other = H.annotate(last, proteome)
            cell = H.kinase_summary(matches, proteome, kinases, gene_to_accession)
            cell.update({"label": LABEL["folddisco"] + ", the same residues", "command": last["command"],
                         "unreviewed_matches": other, "first_run_ms": runs[0]["wall_s"] * 1000.0,
                         "process_ms": statistics.median(r["wall_s"] for r in runs[1:]) * 1000.0,
                         "peak_rss": max(r["peak_rss"] for r in runs[1:]),
                         "giants": giants(matches, proteome, gene_to_accession, kinases)})
            out["arms"]["folddisco"] = cell
            log(f"  kinase [folddisco]: {cell['proteins']} proteins hit, {cell['kinases']} of them kinases")
    data["kinase"] = out
    save(data)


# ── the giant proteins ───────────────────────────────────────────────────────────────────────

def ca_table(path):
    """{residue number: (x, y, z, pLDDT)} of the CA atoms of an AlphaFold model."""
    columns, out = [], {}
    with open(path) as lines:
        for line in lines:
            if line.startswith("_atom_site."):
                columns.append(line.strip().split(".", 1)[1])
            elif columns and line.startswith("ATOM"):
                f = line.split()
                if f[columns.index("label_atom_id")] == "CA":
                    out[int(f[columns.index("label_seq_id")])] = tuple(
                        float(f[columns.index(c)]) for c in ("Cartn_x", "Cartn_y", "Cartn_z", "B_iso_or_equiv"))
    return out


def compact_site(table, centre, lo, hi):
    """Five residues around `centre` (or the nearest residue that allows it), all inside
    lo..hi, all with pLDDT >= 70: the centre and the four nearest by CA (within 10 Å) that are
    four or more residues from it along the chain and two or more from each other."""
    def dist(a, b):
        return sum((table[a][k] - table[b][k]) ** 2 for k in range(3)) ** 0.5
    sure = [n for n in table if lo <= n <= hi and table[n][3] >= 70.0]
    for step in range(0, 60):
        for c in ([centre] if step == 0 else [centre + step, centre - step]):
            if c not in sure:
                continue
            picked = []
            for n in sorted((n for n in sure if abs(n - c) >= 4 and dist(n, c) <= 10.0), key=lambda n: dist(n, c)):
                if all(abs(n - m) >= 2 for m in picked):
                    picked.append(n)
                if len(picked) == 4:
                    return [c] + picked
    return None


def step_giants(data, args):
    """Is a site that lies deep inside a giant protein found, once, and under the protein's own
    numbering? The site is cut from the window model that holds it in its core and searched for
    in the index of the first windows (where it cannot be) and in the index of all windows."""
    proteome = H.Proteome()
    gene_to_accession = {proteome.rows[acc]["Gene Names (primary)"]: acc for acc in proteome.known}
    out = {"machine": P.idle_or_exit(args), "sites": []}
    for gene, place in GIANT_PLACES:
        acc = gene_to_accession[gene]
        models = glob.glob(os.path.join(MULTI_DIR, f"AF-{acc}-F*-model_v*.cif"))
        number = max(1, min(len(models), (place - CORE_FROM) // WINDOW_STEP + 1))
        shift = WINDOW_STEP * (number - 1)
        path = [m for m in models if f"-F{number}-model" in m][0]
        table = ca_table(path)
        lo = 1 if number == 1 else CORE_FROM
        hi = max(table) if number == len(models) else CORE_TO
        local = compact_site(table, place - shift, lo, hi)
        row = {"gene": gene, "accession": acc, "place": place, "windows": len(models), "window": number,
               "model": os.path.basename(path), "indexes": {}}
        out["sites"].append(row)
        if local is None:
            row["error"] = "no confident compact site near the place"
            continue
        row["site"] = sorted(n + shift for n in local)
        expected = frozenset(f"A:{n + shift}" for n in local)
        for index in ("v2_f1", "v2_multi"):
            result = P.grep_query(P.V2, INDEX[index], path, [f"A:{n}" for n in local], [])
            if "error" in result:
                row["indexes"][index] = {"error": result["error"]}
                continue
            order, own = [], []
            for m in result["matches"]:
                a = H.accession_of(m["id"]) or m["id"]
                if a not in order:
                    order.append(a)
                if a == acc:
                    own.append(m)
            exact = [m for m in own if frozenset(m["residues"]) == expected]
            row["indexes"][index] = {
                "matches": len(result["matches"]), "proteins": len(order), "of_the_protein": len(own),
                "at_the_site": len(exact), "rank": order.index(acc) + 1 if acc in order else None,
                "rmsd": exact[0]["rmsd"] if exact else None, "evalue": exact[0]["evalue"] if exact else None,
                "model": exact[0]["model"] if exact else None, "wall_s": result["wall_s"]}
        cells = "; ".join(f"{k}: {v.get('at_the_site', v.get('error'))} at the site, rank {v.get('rank')}" for k, v in row["indexes"].items())
        log(f"  giants [{gene} {place}]: window {number} of {len(models)}, site {row['site']}; {cells}")
    data["giants"] = out
    save(data)


# ── the report ───────────────────────────────────────────────────────────────────────────────

def at_level(arm, level, kind):
    return arm.get("by_evalue", {}).get(str(level), {}).get(kind, 0)


def step_report(data):
    index = data.get("index", {})
    if index:
        print(f"Models: {index['models']['f1']} first windows, {index['models']['multi']} windows in all.\n")
        print("| Index | Models | Size | KiB / model | Build time | Peak RSS |\n|---|---:|---:|---:|---:|---:|")
        names = {"v2_f1": "3dgrep v2 (`3DGIDX05`), F1", "v2_multi": "3dgrep v2 (`3DGIDX05`), F1..Fn",
                 "v01": "3dgrep v0.1 (`3DGIDX04`), F1", "folddisco": "Folddisco, F1"}
        for key in ("v2_f1", "v2_multi", "v01", "folddisco"):
            b = index.get(key)
            if not b:
                continue
            if b.get("error"):
                print(f"| {names[key]} | | failed: {b['error']} | | | |")
                continue
            n = b.get("structures") or index["models"]["f1"]
            runs = f" (median of {len(b['wall_runs'])}: {', '.join(f'{w:.1f}' for w in b['wall_runs'])})" if "wall_runs" in b else ""
            print(f"| {names[key]} | {n} | {b['bytes'] / C.MIB:.1f} MiB | {b['bytes'] / 1024 / n:.1f} | "
                  f"{b['wall_s']:.1f} s{runs} | {b['peak_rss'] / C.MIB:.0f} MiB |")
        for key in ("v2_f1", "v2_multi"):
            if index.get(key, {}).get("summary"):
                print(f"\n`{key}`: {index[key]['summary']}")
        print()
    latency = data.get("latency")
    if latency:
        print(f"**Query time over the {len(latency['queries'])} templates** (median of {latency['warm']} warm runs each; "
              f"{latency['threads']} threads; load average at the start {latency['machine']['load_average'][0]})\n")
        print("| Search | Process p50 | Process p95 | Search alone p50 | Search alone p95 | Peak RSS |\n|---|---:|---:|---:|---:|---:|")
        for key, row in latency["rows"].items():
            inner = row.get("search_ms")
            print(f"| {LABEL[key]} | {row['process_ms']['p50']:.1f} ms | {row['process_ms']['p95']:.1f} ms | "
                  + (f"{inner['p50']:.1f} ms | {inner['p95']:.1f} ms" if inner else "– | –")
                  + f" | {row['peak_rss'] / C.MIB:.0f} MiB |")
        print()
    templates = data.get("templates")
    if templates:
        keys = [a[0] for a in ARMS] + ["folddisco", "folddisco_conf"]
        print(f"**The 15 templates, {templates['proteins']} reviewed proteins** (TP / FP; sensitivity to the first false positive)\n")
        print("| Template | Positives | " + " | ".join(LABEL[k] for k in keys) + " |")
        print("|---|---:|" + "---|" * len(keys))
        total = {k: [0, 0, 0.0, 0.0, 0] for k in keys}
        for name in templates["order"]:
            cell = templates["queries"][name]
            row = []
            for k in keys:
                arm = cell["arms"].get(k)
                if not arm or "error" in arm:
                    row.append("error")
                    continue
                row.append(f"{arm['tp']} / {arm['fp']} ({100 * arm['roc1']:.0f}%)")
                total[k][0] += arm["tp"]
                total[k][1] += arm["fp"]
                total[k][2] += arm["roc1"]
                total[k][3] += arm["average_precision"]
                total[k][4] += 1
            print(f"| {name} ({cell['split']}) | {cell['positives']} | " + " | ".join(row) + " |")
        print("| **all** | " + str(sum(templates["queries"][n]["positives"] for n in templates["order"])) + " | "
              + " | ".join(f"**{t[0]} / {t[1]}**; mean sens. {100 * t[2] / max(t[4], 1):.1f}%, mean AP {100 * t[3] / max(t[4], 1):.1f}%" for t in (total[k] for k in keys)) + " |")
        print()
        print("**E-value as a cut-off, summed over the templates** (proteins found: positives / false positives)\n")
        print("| Search | " + " | ".join(f"E ≤ {x:g}" for x in E_LEVELS) + " | any E |\n|---|" + "---:|" * (len(E_LEVELS) + 1))
        for k in keys:
            arms = [templates["queries"][n]["arms"].get(k, {}) for n in templates["order"]]
            # A search with no match at all has no E-value to count: it adds nothing at any level.
            if not any("by_evalue" in a for a in arms):
                continue
            cells = [f"{sum(at_level(a, x, 'tp') for a in arms)} / {sum(at_level(a, x, 'fp') for a in arms)}" for x in E_LEVELS]
            print(f"| {LABEL[k]} | " + " | ".join(cells) + f" | {sum(a['tp'] for a in arms)} / {sum(a['fp'] for a in arms)} |")
        print()
        with_e = [k for k in keys if any("by_evalue" in templates["queries"][n]["arms"].get(k, {}) for n in templates["order"])]
        print(f"**At E ≤ {E_LEVELS[0]:g}, by template** (positives / false positives)\n")
        print("| Template | " + " | ".join(LABEL[k] for k in with_e) + " |")
        print("|---|" + "---:|" * len(with_e))
        for n in templates["order"]:
            row = [templates["queries"][n]["arms"].get(k, {}) for k in with_e]
            print(f"| {n} | " + " | ".join(f"{at_level(a, E_LEVELS[0], 'tp')} / {at_level(a, E_LEVELS[0], 'fp')}" for a in row) + " |")
        print()
    kinase = data.get("kinase")
    if kinase:
        print(f"**The imatinib pocket of 1IEP against {kinase['proteins']} proteins, {kinase['kinases_modelled']} of them protein kinases**\n")
        print("| Search | Pocket residues | Proteins hit | Kinases | Kinases ahead of the first other protein | Kinases in top 50 / 100 | Imatinib targets found | Process time |")
        print("|---|---:|---:|---:|---:|---:|---|---:|")
        for key, cell in kinase["arms"].items():
            if "error" in cell:
                print(f"| {cell['label']} | error: {cell['error']} | | | | | | |")
                continue
            found = [f"{g} #{h['rank']}" for g, h in cell["targets"].items() if h]
            print(f"| {cell['label']} | {len(cell.get('pocket', [])) or '–'} | {cell['proteins']} | {cell['kinases']} | "
                  f"{cell['kinases_before_first_other']} | {cell.get('kinases_in_top_50')} / {cell.get('kinases_in_top_100')} | "
                  f"{len(found)}/{len(kinase['targets'])}: {', '.join(found)} | {cell['process_ms']:.0f} ms |")
        print()
        print("**The giant proteins** (rank among proteins; for v2 the window model, the E-value, the RMSD and how it was fitted; for Folddisco the RMSD)\n")
        print("| Search | " + " | ".join(GIANTS) + " |\n|---|" + "---|" * len(GIANTS))
        for key, cell in kinase["arms"].items():
            if "giants" not in cell:
                continue
            row = []
            for g in GIANTS:
                h = cell["giants"].get(g)
                if not h:
                    row.append("–")
                else:
                    e = f", E {h['evalue']:.2g}" if h.get("evalue") is not None else ""
                    numbers = sorted(int(r.split(":")[1]) for r in (h.get("residues") or []) if r)
                    span = f", residues {numbers[0]}–{numbers[-1]}" if numbers else ""
                    parts = [f"#{h['rank']}"]
                    if h.get("model"):
                        parts.append(h["model"])
                    if e:
                        parts.append(e[2:])
                    parts.append(f"{h['rmsd']:.2f} Å")
                    if h.get("mode"):
                        parts.append(h["mode"])
                    row.append(", ".join(parts) + span)
            print(f"| {cell['label']} | " + " | ".join(row) + " |")
        print()
        print("**E-value as a cut-off in the kinase screen** (kinases / other proteins)\n")
        print("| Search | " + " | ".join(f"E ≤ {x:g}" for x in E_LEVELS) + " |\n|---|" + "---:|" * len(E_LEVELS))
        for key, cell in kinase["arms"].items():
            if "by_evalue" in cell:
                print(f"| {cell['label']} | " + " | ".join(f"{cell['by_evalue'][str(x)]['kinases']} / {cell['by_evalue'][str(x)]['others']}" for x in E_LEVELS) + " |")

    sites = data.get("giants", {}).get("sites")
    if sites:
        print()
        print("**A site deep inside each giant protein, searched for** (five residues cut from the window model "
              "that holds them in its core; matches at exactly those residues, in the protein's numbering)\n")
        print("| Protein | Windows | Site (protein numbering) | Cut from | First windows only | All windows | Rank | RMSD | E-value | Reported from |")
        print("|---|---:|---|---|---:|---:|---:|---:|---:|---|")
        for row in sites:
            if "error" in row:
                print(f"| {row['gene']} | {row['windows']} | near {row['place']} | {row['model']} | {row['error']} | | | | | |")
                continue
            f1, multi = row["indexes"].get("v2_f1", {}), row["indexes"].get("v2_multi", {})
            shown = lambda cell: cell.get("error") or f"{cell['at_the_site']} ({cell['of_the_protein']} of the protein)"
            e = f"{multi['evalue']:.2g}" if multi.get("evalue") is not None else "–"
            r = f"{multi['rmsd']:.3f} Å" if multi.get("rmsd") is not None else "–"
            print(f"| {row['gene']} ({row['accession']}) | {row['windows']} | {', '.join(str(n) for n in row['site'])} | "
                  f"window {row['window']} | {shown(f1)} | {shown(multi)} | {multi.get('rank') or '–'} | {r} | {e} | {multi.get('model') or '–'} |")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["index", "latency", "templates", "kinase", "giants", "report"])
    parser.add_argument("--only", help="index: only these indexes, comma-separated (v2_f1, v2_multi, v01, folddisco)")
    parser.add_argument("--busy-ok", action="store_true", help="run even when the machine is busy (timings are then not to be used)")
    args = parser.parse_args()
    data = load()
    if args.step == "index":
        step_index(data, args)
    elif args.step == "latency":
        step_latency(data, args)
    elif args.step == "templates":
        step_templates(data, args)
    elif args.step == "kinase":
        step_kinase(data, args)
    elif args.step == "giants":
        step_giants(data, args)
    else:
        step_report(data)


if __name__ == "__main__":
    main()
