#!/usr/bin/env python3
"""The M-CSA part of the v2.1 evaluation (sections 2 and 3), on one laptop.

    python3 -I bench/run_v21_mcsa.py index    [--only v21,v2,v01,folddisco,foldseek]
    python3 -I bench/run_v21_mcsa.py search   [--methods a,b] [--split dev|held_out] [--timing]
    python3 -I bench/run_v21_mcsa.py mirror   [--split dev|held_out]
    python3 -I bench/run_v21_mcsa.py report

It is bench/run_paper_benchmark.py (the v2.0 runner: same corpus, same truth, same scoring) with
the frozen v2.1 binary added, and with every child process run through bench/guard.py: one at a
time, `nice -n 15`, killed at 14 GiB of resident memory, and only on frozen sources.

Counts are made with V21_THREADS threads (default 6) and kept in bench/v21_mcsa.json. `--timing`
is the pass for wall times: 12 threads, refused unless the load average is under 1.0, kept in
bench/v21_mcsa_timing.json. The indexes are written outside the package (../corpora/index_v21),
as is the folder of links Foldseek reads its queries from.
"""

import argparse
import collections
import importlib.util
import json
import os
import shutil
import statistics
import sys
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
P = sibling("run_paper_benchmark")
C = P.C

V21 = os.path.join(HERE, "bin", "3dgrep_v21")
WORK = os.path.join(guard.OUTSIDE, "index_v21", "mcsa")
INDEX = {"v21": os.path.join(WORK, "v21.3dg"), "v2": os.path.join(WORK, "v2.3dg"),
         "v01": os.path.join(WORK, "v01.3dg"), "folddisco": os.path.join(WORK, "folddisco", "index"),
         "foldseek": os.path.join(WORK, "foldseek", "db")}
BINARY = {"v21": V21, "v2": P.V2, "v01": P.V01}
COUNTS = os.path.join(HERE, "v21_mcsa.json")
TIMING = os.path.join(HERE, "v21_mcsa_timing.json")
V20 = os.path.join(HERE, "paper_mcsa.json")      # v2.0, v0.1, Folddisco, Foldseek as run on delta

METHODS = [
    ("v21", "v2", "3dgrep v2.1 (default)", []),
    ("v21_sens", "v2", "3dgrep v2.1 `--sensitive`", ["--sensitive"]),
    ("v21_strict", "v2", "3dgrep v2.1 `--strict`", ["--strict"]),
    ("v21_flex", "v2", "3dgrep v2.1 `--flexible` (two-lobe only)", ["--flexible"]),
    ("v21_fast", "v2", "3dgrep v2.1 `--fast`", ["--fast"]),
    ("v21_fast_sens", "v2", "3dgrep v2.1 `--fast --sensitive`", ["--fast", "--sensitive"]),
    ("v21_einf", "v2", "3dgrep v2.1 `--max-evalue inf`", ["--max-evalue", "inf"]),
    ("v21_swap", "v2", "3dgrep v2.1, conservative stand-ins (`--knobs swap_reach=1.1`)", ["--knobs", "swap_reach=1.1"]),
    ("v21_rmsd", "v2", "3dgrep v2.1 `--sort rmsd`", ["--sort", "rmsd"]),
    ("v21_mirrorcal", "v2", "3dgrep v2.1 `--calibrate mirror`", ["--calibrate", "mirror"]),
    ("v21_metal", "v2", "3dgrep v2.1, metal ions added to the query", []),
    ("v2", "v2", "3dgrep v2.0, rigid (default)", []),
    ("v2_auto", "v2", "3dgrep v2.0 `--partial auto`", ["--partial", "auto"]),
    ("v2_auto_fixed", "v2", "3dgrep v2.0 `--partial auto --calibrate fixed --max-evalue 1`",
     ["--partial", "auto", "--calibrate", "fixed", "--max-evalue", "1"]),
    ("v01", "v01", "3dgrep v0.1 (default)", []),
    ("v01_auto", "v01", "3dgrep v0.1 `--partial auto`", ["--partial", "auto"]),
    ("fd", "folddisco", "Folddisco, default", []),
    ("fd_conf", "folddisco", "Folddisco `--confident`", ["--confident"]),
    ("fs", "foldseek", "Foldseek, default (3Di+AA)", []),
]
TIMED = ["v21", "v21_fast", "v21_sens", "v21_strict", "v21_flex", "v2", "v2_auto", "v01", "v01_auto", "fd", "fd_conf", "fs"]
MIRROR_ARMS = [("fixed", ["--mirror"]), ("fast", ["--mirror", "--fast"]),
               ("einf", ["--mirror", "--max-evalue", "inf"]),
               ("strict_einf", ["--mirror", "--strict", "--max-evalue", "inf"]),
               ("wide", ["--mirror", "--max-evalue", "inf", "--max-rmsd", "3.0"])]


def stage_corpus():
    """bench/data_mcsa/structures also holds the 75 downloads the manifest rejected. The corpus
    is the manifest's 2,527 structures: hard links to exactly those, outside the package."""
    folder = os.path.join(guard.OUTSIDE, "mcsa2527")
    os.makedirs(folder, exist_ok=True)
    with open(P.MANIFEST) as handle:
        ids = sorted(s["id"] for s in json.load(handle)["structures"])
    for sid in ids:
        target = os.path.join(folder, sid + ".cif")
        if not os.path.exists(target):
            os.link(os.path.join(HERE, "data_mcsa", "structures", sid + ".cif"), target)
    assert sorted(os.listdir(folder)) == [sid + ".cif" for sid in ids]
    return folder


def wire(threads, timing):
    """Points the v2.0 runner at this machine's files and at the guarded `run`."""
    P.CORPUS = stage_corpus()
    P.THREADS = threads
    P.METHODS = METHODS
    P.LABEL.update({key: label for key, _, label, _ in METHODS})
    P.LABEL["fd_by_rmsd"] = "Folddisco, default, re-ranked by RMSD"
    P.INDEX = INDEX
    P.MIRROR_ARMS = MIRROR_ARMS
    P.V2 = V21                 # what `step_mirror` searches with
    P.HERE = guard.SCRATCH     # where `foldseek_all` puts its folder of links: outside the package
    P.RAW = TIMING if timing else COUNTS
    P.RUN_TO_THE_END = guard.run
    limited = lambda cmd, env=None, cwd=ROOT: guard.run(cmd, env, cwd, time_limit=P.QUERY_LIMIT)
    C.run = limited
    C.B.run = lambda cmd, cwd=ROOT: guard.run(cmd, None, cwd)
    P.run_grep = run_grep
    if timing:
        P.idle_or_exit = idle_or_exit


def idle_or_exit(args):
    load = os.getloadavg()
    if load[0] >= 1.0 and not args.busy_ok:
        sys.exit(f"the machine is busy (load average {load[0]:.2f}); a timing pass wants it under 1.0")
    return {"load_average": [round(x, 2) for x in load], "cpus": os.cpu_count(),
            "date": time.strftime("%Y-%m-%d %H:%M:%S"), "threads": P.THREADS}


def run_grep(bench, q, method):
    key, _, _, extra = method
    # `step_search` knows the tools "v2" and "v01"; which v2 it is, the key says.
    which = "v21" if key.startswith("v21") else "v2" if key.startswith("v2") else "v01"
    binary, index = BINARY[which], INDEX[which]
    structure = bench.path(q["structure"])
    if not key.endswith("_metal"):
        return P.grep_query(binary, index, structure, q["residues"], extra)
    metals = P.metal_selectors(q)
    while metals:
        out = P.grep_query(binary, index, structure, q["residues"] + metals, extra, skip=metals)
        if "error" not in out:
            out["metals_used"] = len(metals)
            return out
        refused = [m for m in metals if f"residue {m} " in out["error"]]
        if not refused:
            return out
        metals = [m for m in metals if m not in refused]
    out = P.grep_query(binary, index, structure, q["residues"], extra)
    out["metals_used"] = 0
    return out


def step_index(data, args):
    out = data.setdefault("index", {})
    out["machine"] = idle_or_exit(args)
    out["structures"] = len(os.listdir(P.CORPUS))
    env = {"BLOOD_THREADS": str(P.THREADS)}
    t = str(P.THREADS)
    builds = {"v21": ([V21, "index", P.CORPUS, "--out", INDEX["v21"]], env),
              "v2": ([BINARY["v2"], "index", P.CORPUS, "--out", INDEX["v2"]], env),
              "v01": ([P.V01, "index", P.CORPUS, "--out", INDEX["v01"]], env),
              "folddisco": ([C.FOLDDISCO, "index", "-p", P.CORPUS, "-i", INDEX["folddisco"], "-t", t], None),
              "foldseek": ([C.FOLDSEEK, "createdb", P.CORPUS, INDEX["foldseek"], "--threads", t, "-v", "1"], None)}
    for tool in (args.only.split(",") if args.only else list(builds)):
        cmd, tool_env = builds[tool]
        target = INDEX[tool]
        single = tool in BINARY
        if single:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target):
                os.remove(target)
        else:
            shutil.rmtree(os.path.dirname(target), ignore_errors=True)
            os.makedirs(os.path.dirname(target))
        done = guard.run(cmd, tool_env, time_limit=3600)
        row = {"command": C.shown(cmd, tool_env), "code": done["code"], "wall_s": done["wall_s"],
               "peak_rss": done["peak_rss"], "stopped": done["stopped"]}
        if done["code"] == 0:
            row["bytes"] = os.path.getsize(target) if single else C.folder_bytes(os.path.dirname(target))
            row["summary"] = C.B.first_line(done["stdout"]) if single else ""
            P.log(f"  {tool}: {row['bytes'] / C.MIB:.1f} MiB in {row['wall_s']:.1f} s, peak {row['peak_rss'] / C.MIB:.0f} MiB  {row['summary'][:90]}")
        else:
            row["error"] = done["stopped"] or C.last_lines(done["stderr"] or done["stdout"], 2)
            P.log(f"  {tool}: FAILED after {row['wall_s']:.1f} s, peak {row['peak_rss'] / C.MIB:.0f} MiB: {row['error']}")
        out[tool] = row
        P.save(data)


# ── section 2.7: the same EC number in another fold, by whether the residues allow a match ──

def site_types(bench):
    """{structure: [amino acids of each catalytic site M-CSA annotates in it]}. A positive holds
    the amino acids of the entry's own site at every position, by how positives are chosen."""
    out = collections.defaultdict(list)
    for q in bench.queries:
        names = collections.Counter(q["names"])
        for pdb in [q["structure"]] + list(q["positives"]):
            out[pdb].append(names)
    return out


def shared(a, b):
    return sum((a & b).values())


def cross_strata(bench):
    """For every site with other-fold structures of its EC number: which of them hold an
    annotated site with three or more residues of the query's amino acids (2.7a), counting
    repeats (Asp, Asp, His against Asp, Asp, His, Ser is three), and which do not (2.7b)."""
    types = site_types(bench)
    out = {}
    for q in bench.queries:
        own = collections.Counter(q["names"])
        others = [p for p in q["ec4_other_fold"]["structures"] if p in bench.known]
        if others:
            a = {p for p in others if any(shared(own, t) >= 3 for t in types.get(p, []))}
            out[str(q["mcsa_id"])] = {"a": a, "b": set(others) - a}
    return out


def cross_table(data, bench, keys, split=None):
    strata = cross_strata(bench)
    queries = [q for q in bench.queries if str(q["mcsa_id"]) in strata and (split is None or q["split"] == split)]
    lines = ["| Method | 2.7a structures | hit | on the annotated site | sites with an on-site hit | 2.7b structures | hit | on the annotated site | sites with an on-site hit |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key in keys:
        cell = data["search"].get(key)
        if not cell:
            continue
        cells = []
        for part in ("a", "b"):
            total = hit = on = sites = 0
            for q in queries:
                r = cell.get(str(q["mcsa_id"]))
                members = strata[str(q["mcsa_id"])][part]
                if r is None or "cross" not in r or not members:
                    continue
                total += len(members)
                hit += len(set(r["cross"]["hit"]) & members)
                found = set(r["cross"]["on_site"]) & members
                on += len(found)
                sites += 1 if found else 0
            cells.append(f"{total} | {hit} | {on} | {sites}")
        lines.append(f"| {P.LABEL[key]} | " + " | ".join(cells) + " |")
    count = lambda part: sum(1 for q in queries if strata[str(q["mcsa_id"])][part])
    lines += ["", f"Sites with other-fold structures of their EC number: {len(queries)}; {count('a')} have a 2.7a structure, {count('b')} a 2.7b structure."]
    return "\n".join(lines)


# ── the report ──────────────────────────────────────────────────────────────────────────────

def calibration(data, bench):
    lines = []
    mirror = data.get("mirror", {})
    levels = P.E_LEVELS
    names = {"fixed": "default", "fast": "`--fast`", "einf": "`--max-evalue inf`",
             "strict_einf": "`--strict --max-evalue inf`", "wide": "`--max-evalue inf --max-rmsd 3.0`"}
    sizes = [("all sizes", lambda n: True), ("3 residues", lambda n: n == 3), ("4 residues", lambda n: n == 4),
             ("5 residues", lambda n: n == 5), ("6 or more", lambda n: n >= 6)]
    for split, title in (("dev", "development split (189)"), ("held_out", "held-out split (554)"), ("all", "all 743 sites")):
        queries = [q for q in bench.queries if P.in_stratum(q, split)]
        lines += [f"**Mean chance matches per mirror-image search, {title}** (predicted: the E-value itself)", "",
                  "| Search | Sites | Searches | " + " | ".join(f"E ≤ {x:g}" for x in levels) + " |",
                  "|---|---|---:|" + "---:|" * len(levels),
                  "| predicted | | | " + " | ".join(f"{x:g}" for x in levels) + " |"]
        for key, _ in MIRROR_ARMS:
            cell = mirror.get(key, {})
            for size, keep in sizes:
                found = [cell[str(q["mcsa_id"])] for q in queries if str(q["mcsa_id"]) in cell
                         and not cell[str(q["mcsa_id"])].get("error") and keep(len(q["residues"]))]
                if not found:
                    continue
                for what, per in (("e_structures", "structures"), ("e_unrelated", "unrelated structures")):
                    if what == "e_structures" and size != "all sizes":
                        continue
                    cells = [P.mean(sum(1 for e in s[what] if e <= x) for s in found) for x in levels]
                    lines.append(f"| {names[key]}, {per} | {size} | {len(found)} | " + " | ".join(f"{c:.3f}" for c in cells) + " |")
        lines.append("")
    return "\n".join(lines)


def timing_table(timed):
    lines = ["| Method | Sites searched | Median | p95 | Mean | Peak RSS (largest) |", "|---|---:|---:|---:|---:|---:|"]
    for key in TIMED:
        cell = timed.get("search", {}).get(key)
        if not cell:
            continue
        walls = sorted(r["wall_s"] for r in cell.values() if r.get("wall_s") is not None and not r.get("error"))
        rss = [r["peak_rss"] for r in cell.values() if r.get("peak_rss")]
        if walls:
            p95 = walls[min(len(walls) - 1, int(0.95 * len(walls)))]
            lines.append(f"| {P.LABEL[key]} | {len(walls)} | {statistics.median(walls) * 1000:.0f} ms | {p95 * 1000:.0f} ms | "
                         f"{P.mean(walls) * 1000:.0f} ms | {max(rss) / C.MIB:.0f} MiB |" if rss else
                         f"| {P.LABEL[key]} | {len(walls)} | {statistics.median(walls) * 1000:.0f} ms | {p95 * 1000:.0f} ms | {P.mean(walls) * 1000:.0f} ms | |")
    if "foldseek_run" in timed:
        f = timed["foldseek_run"]
        lines.append(f"| Foldseek, one run for {f['queries']} query structures | {f['queries']} | {f['wall_s']:.1f} s in all | | | {f['peak_rss'] / C.MIB:.0f} MiB |")
    return "\n".join(lines)


def step_report(data, bench):
    with open(V20) as handle:
        old = json.load(handle)
    # A tool searched only in the 12-thread timing pass (v2.0, v0.1, Folddisco, Foldseek) has its
    # counts there: the thread count changes no answer.
    borrowed = []
    if os.path.exists(TIMING):
        with open(TIMING) as handle:
            for key, cell in json.load(handle).get("search", {}).items():
                if key not in data["search"]:
                    data["search"][key] = cell
                    borrowed.append(key)
    if borrowed:
        print("Counts taken from the 12-thread timing pass on this laptop: " + ", ".join(sorted(borrowed)) + "\n")
    # The rows of the tools as run on delta for v2.0, under their own keys, beside this machine's.
    for key, cell in old["search"].items():
        data["search"].setdefault("delta_" + key, cell)
        P.LABEL.setdefault("delta_" + key, P.LABEL.get(key, key) + " [delta run]")
    P.LABEL.update({"delta_v2": "3dgrep v2.0, rigid (default: per-query mirror calibration, no E cut) [delta run]",
                    "delta_v2_flex": "3dgrep v2.0 `--flexible` (tethered + two-lobe) [delta run]",
                    "delta_v2_auto": "3dgrep v2.0 `--partial auto` [delta run]"})
    main = ["v21", "v21_sens", "v21_strict", "v21_flex", "v21_fast", "v21_fast_sens", "v2", "v2_auto", "v2_auto_fixed",
            "delta_v2", "delta_v2_auto", "delta_v2_flex", "v01", "v01_auto", "fd", "fd_by_rmsd", "fd_conf", "fs",
            "delta_fd", "delta_fd_conf", "delta_fs"]
    ablations = ["v21", "v21_einf", "v21_swap", "v21_rmsd", "v21_mirrorcal", "v21_strict", "v21_fast", "v21_flex"]
    if "index" in data:
        m = data["index"].get("machine")
        if m:
            print(f"Index builds: {m.get('threads', 12)} threads, started {m['date']}, load average "
                  + ", ".join(f"{x:.2f}" for x in m["load_average"]) + " (1, 5, 15 min).\n")
        print("| Index | Size | Build time | Peak RSS |\n|---|---:|---:|---:|")
        for tool in ("v21", "v2", "v01", "folddisco", "foldseek"):
            b = data["index"].get(tool)
            if b and "bytes" in b:
                print(f"| {tool} | {b['bytes'] / C.MIB:.1f} MiB | {b['wall_s']:.1f} s | {b['peak_rss'] / C.MIB:.0f} MiB |")
            elif b:
                print(f"| {tool} | not built: {b.get('error')} | {b['wall_s']:.1f} s | {b['peak_rss'] / C.MIB:.0f} MiB |")
        print()
    for stratum, title in [("dev", "Development split (189 sites)"), ("held_out", "Held-out split (554 sites)"),
                           ("all", "All 743 sites"), ("convergent", "(a) Multi-clan convergent EC numbers"),
                           ("hinge", "(b) Hinge-split enzymes"), ("metal", "(c) Metalloenzymes")]:
        print(P.stratum_table(data, bench, stratum, title, main + (["v21_metal"] if stratum == "metal" else [])))
        print()
    for stratum, title in [("dev", "Ablations of v2.1, development split"), ("held_out", "Ablations of v2.1, held-out split"),
                           ("all", "Ablations of v2.1, all sites")]:
        print(P.stratum_table(data, bench, stratum, title, ablations))
        print()
    print("**By the number of residues in the site (all sites)**\n")
    print(P.size_table(data, bench, ["v21", "v21_sens", "v21_strict", "v21_flex", "v21_fast", "v2", "v2_auto", "v01", "fd", "fd_conf", "fs"]))
    print()
    cross = ["v21", "v21_sens", "v21_flex", "v21_fast", "v21_einf", "v21_swap", "delta_v2", "delta_v2_flex", "delta_v2_auto",
             "delta_v2_group", "v01", "v01_auto", "fd", "fd_conf", "fs", "delta_v01", "delta_fd", "delta_fd_conf", "delta_fs"]
    print("**2.7 The same EC number in another fold, all sites**\n")
    print(P.cross_table(data, bench, cross))
    print()
    for split, title in ((None, "all sites"), ("dev", "development split"), ("held_out", "held-out split")):
        print(f"**2.7a (three or more residues of the query's amino acids in the annotated site) and 2.7b (fewer), {title}**\n")
        print(cross_table(data, bench, cross, split))
        print()
    print(calibration(data, bench))
    if os.path.exists(TIMING):
        with open(TIMING) as handle:
            timed = json.load(handle)
        machines = timed.get("search_machine", [])
        print(f"**Wall time of one query process, {machines[0].get('threads', '?') if machines else '?'} threads** (load average at the start of each pass: "
              + ", ".join(f"{m['load_average'][0]:.2f}" for m in machines) + ")\n")
        print(timing_table(timed))
        print()
        # The counts of the two passes must be the same: the thread count changes no answer.
        differ = []
        for key, cell in timed.get("search", {}).items():
            for site, r in cell.items():
                c = data["search"].get(key, {}).get(site)
                if c is not None and (c["tp"], c["fp"], c["hits"]) != (r["tp"], r["fp"], r["hits"]):
                    differ.append((key, site))
        print(f"Sites whose counts differ between the counting pass and the timing pass: {len(differ)}" +
              (f" ({differ[:8]})" if differ else ""))


def digest_with_rss(inner):
    def digest(bench, q, truth, result):
        out = inner(bench, q, truth, result)
        out["peak_rss"] = result.get("peak_rss")
        return out
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["index", "search", "mirror", "report"])
    parser.add_argument("--methods")
    parser.add_argument("--only")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--split", choices=["dev", "held_out"])
    parser.add_argument("--timing", action="store_true", help="the pass for wall times: 12 threads, idle machine")
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--busy-ok", action="store_true")
    args = parser.parse_args()
    guard.frozen_or_exit()
    threads = 12 if args.timing or args.step == "index" else int(os.environ.get("V21_THREADS", "6"))
    wire(threads, args.timing)
    if not args.timing:
        args.busy_ok = True if args.step != "index" else args.busy_ok
    P.digest = digest_with_rss(P.digest)
    data = P.load()
    if args.step == "index":
        step_index(data, args)
        return
    bench = P.Bench()
    if args.step == "search":
        if args.fresh:
            for key in (args.methods.split(",") if args.methods else list(data.get("search", {}))):
                data.get("search", {}).pop(key, None)
        P.step_search(data, bench, args)
    elif args.step == "mirror":
        P.INDEX = dict(INDEX, v2=INDEX["v21"])      # `step_mirror` searches INDEX["v2"] with P.V2
        if args.fresh:
            data.pop("mirror", None)
        P.step_mirror(data, bench, args)
    else:
        step_report(data, bench)
    if guard.KILLED:
        P.log(f"stopped by the watchdog: {guard.KILLED}")


if __name__ == "__main__":
    main()
