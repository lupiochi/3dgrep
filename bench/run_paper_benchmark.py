#!/usr/bin/env python3
"""The full M-CSA benchmark of bench/PAPER_BENCHMARK.md.

    python3 -I bench/run_paper_benchmark.py index      build the four indexes over the corpus
    python3 -I bench/run_paper_benchmark.py search     every method on every catalytic site
    python3 -I bench/run_paper_benchmark.py mirror     the mirror-image searches (E-value calibration)
    python3 -I bench/run_paper_benchmark.py report     the tables, as Markdown, on standard output

The corpus is the one bench/fetch_mcsa_full.py wrote (bench/mcsa_full_manifest.json,
bench/data_mcsa/structures). Results go to bench/paper_mcsa.json; `search` and `mirror` keep what
is already there, so an interrupted run goes on where it stopped (`--fresh` starts over).

What a hit is judged against, for the site of one M-CSA entry searched with its reference
structure:

    positive   a structure M-CSA's homologue table maps every site residue into, with the same
               amino acid at each (the reference structure itself is left out: finding the query
               in its own file says nothing). The mapped positions are the structure's site; a
               hit elsewhere in a positive structure is a false positive ("off-site").
    neutral    the reference structure; M-CSA homologues with a substituted or missing site
               residue; structures that share a CATH superfamily or a Pfam family with the
               reference; structures of other M-CSA entries with the same EC number to three
               levels, or to four levels in another fold. Right or wrong cannot be told for
               these from the annotations, so they are taken out of the ranking.
    negative   every other structure of the corpus.

So a hit on an unrelated enzyme that happens to hold the same arrangement of residues counts as
a false positive, for every tool alike. The structures of the same EC number (four levels) in
another fold are neutral in the ranking and counted apart, as the convergent-evolution recall.
"""

import argparse
import collections
import importlib.util
import json
import os
import re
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
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


C = sibling("run_folddisco_comparison")
scoring = C.scoring if hasattr(C, "scoring") else sibling("scoring")

MANIFEST = os.path.join(HERE, "mcsa_full_manifest.json")
CORPUS = os.path.join(HERE, "data_mcsa", "structures")
RAW = os.path.join(HERE, "paper_mcsa.json")
# GREP3D_V2 names another build of v2 to run in its place: how a constant is tried on the
# development split (with --out, so that the results stay apart) before it is changed.
V2 = os.environ.get("GREP3D_V2") or os.path.join(HERE, "bin", "3dgrep_v2")
V01 = os.path.join(HERE, "bin", "3dgrep_m10")
WORK = os.path.join(HERE, "index", "mcsa")
INDEX = {"v2": os.path.join(WORK, "v2.3dg"), "v01": os.path.join(WORK, "v01.3dg"),
         "folddisco": os.path.join(WORK, "folddisco", "index"),
         "foldseek": os.path.join(WORK, "foldseek", "db")}
THREADS = 12
E_LEVELS = [0.01, 0.1, 1.0, 10.0]
# A search still running after this many seconds is stopped and counts as having found nothing.
QUERY_LIMIT = 600.0

# (key, tool, what it is, extra arguments). The first v2 row is the method; the other v2 rows
# are ablations of it, each changing one thing.
METHODS = [
    ("v2", "v2", "3dgrep v2, rigid (default)", []),
    ("v2_flex", "v2", "3dgrep v2 `--flexible`", ["--flexible"]),
    ("v2_auto", "v2", "3dgrep v2 `--partial auto`", ["--partial", "auto"]),
    ("v2_flex_auto", "v2", "3dgrep v2 `--flexible --partial auto`", ["--flexible", "--partial", "auto"]),
    ("v2_group", "v2", "3dgrep v2 `--group`", ["--group"]),
    ("v2_rmsd", "v2", "3dgrep v2 `--sort rmsd --calibrate fixed`", ["--sort", "rmsd", "--calibrate", "fixed"]),
    ("v2_cacb", "v2", "3dgrep v2 `--atoms cacb`", ["--atoms", "cacb"]),
    ("v2_metal", "v2", "3dgrep v2, metal ions added to the query", []),
    ("v01", "v01", "3dgrep v0.1 (default)", []),
    ("v01_auto", "v01", "3dgrep v0.1 `--partial auto`", ["--partial", "auto"]),
    ("fd", "folddisco", "Folddisco, default", []),
    ("fd_conf", "folddisco", "Folddisco `--confident`", ["--confident"]),
    ("fs", "foldseek", "Foldseek, default (3Di+AA)", []),
]
LABEL = {key: label for key, _, label, _ in METHODS}
LABEL["fd_by_rmsd"] = "Folddisco, default, re-ranked by RMSD"
STRATA = [("all", "All sites"), ("convergent", "(a) Multi-clan convergent EC numbers"),
          ("hinge", "(b) Hinge-split enzymes"), ("metal", "(c) Metalloenzymes"),
          ("dev", "Development split"), ("held_out", "Held-out split")]

LABEL_OF_HIT = re.compile(r"^(.+?):(?:[A-Z][A-Z0-9]{1,2})?(-?\d+)[A-Za-z]?$")


def run_limited(cmd, env=None, cwd=ROOT):
    """`C.run` with a limit: the program is killed `QUERY_LIMIT` seconds in (exit status -9)."""
    full = dict(os.environ)
    full.update(env or {})
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        started = time.perf_counter()
        child = subprocess.Popen(cmd, cwd=cwd, env=full, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        timer = threading.Timer(QUERY_LIMIT, child.kill)
        timer.start()
        _, status, usage = os.wait4(child.pid, 0)
        timer.cancel()
        wall = time.perf_counter() - started
        out.seek(0)
        err.seek(0)
        code = os.waitstatus_to_exitcode(status)
        text = err.read().decode("utf-8", "replace")
        if code == -9 and wall >= QUERY_LIMIT:
            text = f"stopped after {QUERY_LIMIT:.0f} s\n" + text
        return {"code": code, "wall_s": wall, "peak_rss": usage.ru_maxrss * C.RSS_UNIT,
                "stdout": out.read().decode("utf-8", "replace"), "stderr": text}


RUN_TO_THE_END = C.run
C.run = run_limited


def plain(label):
    """`A:HIS57`, `A:57`, `A:ZN301`, `A:57A` -> `A:57`: chain and number, as the truth has them."""
    found = LABEL_OF_HIT.match(label)
    if found is None:
        raise ValueError("not a residue label: " + label)
    return f"{found.group(1)}:{found.group(2)}"


def log(text):
    print(text, file=sys.stderr, flush=True)


# ── corpus and truth ─────────────────────────────────────────────────────────────────────────

class Bench:
    def __init__(self):
        with open(MANIFEST) as handle:
            self.manifest = json.load(handle)
        self.known = {s["id"] for s in self.manifest["structures"]}
        self.queries = self.manifest["queries"]
        # Where the site of some M-CSA entry is in a structure, whichever entry it is.
        self.sites = collections.defaultdict(list)
        for q in self.queries:
            self.sites[q["structure"]].append(frozenset(plain(r) for r in q["residues"]))
            for pdb, positions in q["positives"].items():
                self.sites[pdb].append(site_of(positions))

    def path(self, pdb):
        return os.path.join(CORPUS, pdb + ".cif")

    def truth(self, q):
        own = q["structure"]
        positives = {p for p in q["positives"] if p != own and p in self.known}
        neutral = ({own} | set(q["unconserved"]) | set(q["fold"]) | set(q["ec3"])
                   | set(q["ec4_other_fold"]["structures"])) - positives
        return {"positives": positives, "controls": set(), "neutral": neutral,
                "sites": {p: [site_of(q["positives"][p])] for p in positives}}


def site_of(positions):
    """Every mapped position of every site residue, over all the chains that hold a copy."""
    out = set()
    for per_residue in positions:
        for position in ([per_residue] if isinstance(per_residue, str) else per_residue):
            out.add(plain(position))
    return frozenset(out)


# ── the tools ────────────────────────────────────────────────────────────────────────────────

def grep_query(binary, index, structure, residues, extra, skip=(), ligand=None):
    """One 3dgrep search (either version), by residues or by the pocket of `ligand`. `skip`:
    query residues that are left out of what a hit is judged on (a metal ion added to the query
    is no residue of the annotated site)."""
    cmd = [binary, "query", index, "--structure", structure]
    cmd += ["--ligand", ligand] if ligand else ["--residues", ",".join(residues)]
    cmd += list(extra) + ["--max-hits", "1000000", "--json"]
    env = {"BLOOD_THREADS": str(THREADS)}
    done = C.run(cmd, env)
    out = {"command": C.shown(cmd, env), "code": done["code"], "wall_s": done["wall_s"],
           "peak_rss": done["peak_rss"], "matches": []}
    if done["code"] not in (0, 1):
        out["error"] = C.B.first_line(done["stderr"]) or f"exit status {done['code']}"
        return out
    report = json.loads(done["stdout"])
    out["elapsed_ms"] = report["elapsed_ms"]
    out["query_residues"] = report["residues"]
    out["sigma0"] = report.get("sigma0")
    out["decoys"] = report.get("decoys")
    out["truncated"] = bool(report.get("truncated", False))
    # The report names the query residues in the order they were asked for. (An ion's label
    # cannot be read back into a number: `ZN228` is as much `ZN2` 28 as `ZN` 228.)
    left_out = {label for asked, label in zip(residues, report["residues"]) if asked in skip} if skip else set()
    for hit in report["hits"]:
        residues_hit = [plain(pair["hit"]) for pair in hit["pairs"] if pair["query"] not in left_out]
        out["matches"].append({"id": C.B.structure_of(hit), "model": C.B.structure_of(hit),
                               "residues": residues_hit, "rmsd": hit["rmsd"],
                               "matched": hit["matched"], "evalue": hit.get("evalue"),
                               "mode": hit.get("match_mode", "rigid"),
                               "hinge_shift": hit.get("hinge_shift_A"), "hinge_deg": hit.get("hinge_deg")})
    return out


def metal_selectors(q):
    return [f"{m['chain']}:{m['number']}" for m in q["metals"]]


def run_grep(bench, q, method):
    key, tool, _, extra = method
    binary, index = (V2, INDEX["v2"]) if tool == "v2" else (V01, INDEX["v01"])
    structure = bench.path(q["structure"])
    if key != "v2_metal":
        return grep_query(binary, index, structure, q["residues"], extra)
    # The ions the site holds, as further query residues. One the parser does not take for a
    # bound catalytic metal (fewer than two His/Cys/Asp/Glu side chains on it) is left out.
    metals = metal_selectors(q)
    while metals:
        out = grep_query(binary, index, structure, q["residues"] + metals, extra, skip=metals)
        if "error" not in out:
            out["metals_used"] = len(metals)
            return out
        refused = [m for m in metals if f"residue {m} " in out["error"]]
        if not refused:
            return out
        metals = [m for m in metals if m not in refused]
    out = grep_query(binary, index, structure, q["residues"], extra)
    out["metals_used"] = 0
    return out


def run_folddisco(bench, q, method):
    return C.folddisco_query(INDEX["folddisco"], bench.path(q["structure"]),
                             C.folddisco_residues(q["residues"]), method[3], threads=THREADS)


def foldseek_all(bench, queries):
    """One Foldseek run for every reference structure: {structure id: rows in bit-score order}."""
    os.makedirs(os.path.join(HERE, "tmp"), exist_ok=True)
    scratch = tempfile.mkdtemp(prefix="foldseek_mcsa_", dir=os.path.join(HERE, "tmp"))
    folder = os.path.join(scratch, "queries")
    os.makedirs(folder)
    for pdb in sorted({q["structure"] for q in queries}):
        os.symlink(bench.path(pdb), os.path.join(folder, pdb + ".cif"))
    table = os.path.join(scratch, "out.m8")
    cmd = [C.FOLDSEEK, "easy-search", folder, INDEX["foldseek"], table, os.path.join(scratch, "tmp"),
           "--threads", str(THREADS), "-v", "1"]
    done = RUN_TO_THE_END(cmd)  # one run for every site: the limit of one search does not apply
    rows = collections.defaultdict(list)
    if done["code"] == 0 and os.path.exists(table):
        with open(table, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                cells = line.rstrip("\n").split("\t")
                if len(cells) >= 12:
                    rows[C.id_of(cells[0])].append((cells[0].partition("_")[2], cells[1], float(cells[11]),
                                                    float(cells[10])))
    shutil.rmtree(scratch, ignore_errors=True)
    return {"command": C.shown(cmd).replace(os.path.relpath(scratch, ROOT), "bench/tmp/foldseek_mcsa"),
            "code": done["code"], "wall_s": done["wall_s"], "peak_rss": done["peak_rss"],
            "error": None if done["code"] == 0 else C.last_lines(done["stderr"] or done["stdout"], 1),
            "rows": rows}


def foldseek_result(run, q):
    chains = {r.split(":")[0] for r in q["residues"]}
    rows = [row for row in run["rows"].get(q["structure"], []) if not row[0] or row[0] in chains]
    rows.sort(key=lambda row: -row[2])
    out = {"command": run["command"], "code": run["code"], "wall_s": None, "matches":
           [{"id": C.id_of(target), "residues": None, "bits": bits, "evalue": evalue}
            for _, target, bits, evalue in rows]}
    if run["error"]:
        out["error"] = run["error"]
    return out


# ── scoring one run ──────────────────────────────────────────────────────────────────────────

def digest(bench, q, truth, result):
    """What is kept of one run: the ranking's metrics, the E-values of what it found, and what
    it found of the structures with the same EC number in another fold."""
    out = {"wall_s": result.get("wall_s"), "elapsed_ms": result.get("elapsed_ms"),
           "error": result.get("error"), "sigma0": result.get("sigma0"), "decoys": result.get("decoys"),
           "metals_used": result.get("metals_used"), "hits": len(result["matches"])}
    matches = C.as_matches(result, bench.known)
    m = scoring.structure_level(matches, truth)
    first = {}
    for match in result["matches"]:
        first.setdefault(match["id"], match)
    out.update({k: m[k] for k in ("positives", "tp", "fp", "roc1", "average_precision", "recall",
                                  "tp_before_first_fp")})
    out["found"] = m["found"]
    if m["first_fp"] is not None:
        hit = first[m["first_fp"]["id"]]
        out["first_fp"] = dict(m["first_fp"], rmsd=hit.get("rmsd"), evalue=hit.get("evalue"))
    out["tp_e"] = sorted(first[sid]["evalue"] for sid in m["found"] if first[sid].get("evalue") is not None)
    out["fp_e"] = sorted(first[w["id"]]["evalue"] for w in m["wrong"] if first[w["id"]].get("evalue") is not None)
    out["fp_kinds"] = dict(collections.Counter(w["kind"] for w in m["wrong"]))
    modes = collections.Counter()
    for sid in m["found"]:
        modes["tp " + first[sid].get("mode", "rigid")] += 1
    for w in m["wrong"]:
        modes["fp " + first[w["id"]].get("mode", "rigid")] += 1
    out["modes"] = dict(modes)
    # Convergent evolution: structures of the same EC number in another fold. "On site": the hit
    # lies within the catalytic site M-CSA annotates in that structure (two residues or more).
    others = [p for p in q["ec4_other_fold"]["structures"] if p in bench.known]
    if others:
        hit_any, hit_site = [], []
        for sid, residues in scoring.per_structure(matches):
            if sid in others:
                hit_any.append(sid)
                if residues is not None and scoring.on_site(residues, bench.sites.get(sid, [])):
                    hit_site.append(sid)
        out["cross"] = {"structures": len(others), "hit": hit_any, "on_site": hit_site}
    return out


def by_rmsd(result):
    out = dict(result)
    out["matches"] = sorted(result["matches"], key=lambda m: m["rmsd"])
    return out


# ── steps ────────────────────────────────────────────────────────────────────────────────────

def load():
    if os.path.exists(RAW):
        with open(RAW) as handle:
            return json.load(handle)
    return {}


def save(data):
    os.makedirs(os.path.dirname(RAW), exist_ok=True)
    with open(RAW + ".part", "w") as out:
        json.dump(data, out)
        out.write("\n")
    os.replace(RAW + ".part", RAW)


def idle_or_exit(args):
    """Wall times are only worth recording on a machine that is doing nothing else."""
    load = os.getloadavg()
    if load[0] > 1.5 and not args.busy_ok:
        sys.exit(f"the machine is busy (load average {load[0]:.2f}); wait, or pass --busy-ok to run anyway")
    return {"load_average": [round(x, 2) for x in load], "cpus": os.cpu_count(),
            "date": time.strftime("%Y-%m-%d %H:%M:%S")}


def step_index(data, args):
    out = {"machine": idle_or_exit(args), "structures": len(os.listdir(CORPUS))}
    builds = [("v2", [V2, "index", CORPUS, "--out", INDEX["v2"]], {"BLOOD_THREADS": str(THREADS)}),
              ("v01", [V01, "index", CORPUS, "--out", INDEX["v01"]], {"BLOOD_THREADS": str(THREADS)}),
              ("folddisco", [C.FOLDDISCO, "index", "-p", CORPUS, "-i", INDEX["folddisco"], "-t", str(THREADS)], None),
              ("foldseek", [C.FOLDSEEK, "createdb", CORPUS, INDEX["foldseek"], "--threads", str(THREADS), "-v", "1"], None)]
    for tool, cmd, env in builds:
        target = INDEX[tool]
        if tool in ("v2", "v01"):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target):
                os.remove(target)
        else:
            shutil.rmtree(os.path.dirname(target), ignore_errors=True)
            os.makedirs(os.path.dirname(target))
        done = RUN_TO_THE_END(cmd, env)
        if done["code"] != 0:
            sys.exit(f"{tool} index failed: {C.shown(cmd, env)}\n{done['stdout'][-2000:]}{done['stderr'][-2000:]}")
        size = os.path.getsize(target) if tool in ("v2", "v01") else C.folder_bytes(os.path.dirname(target))
        out[tool] = {"command": C.shown(cmd, env), "wall_s": done["wall_s"], "peak_rss": done["peak_rss"],
                     "bytes": size, "summary": C.B.first_line(done["stdout"]) if tool in ("v2", "v01") else ""}
        log(f"  {tool}: {size / C.MIB:.1f} MiB in {done['wall_s']:.1f} s, peak {done['peak_rss'] / C.MIB:.0f} MiB"
            f"  {out[tool]['summary']}")
    data["index"] = out
    save(data)


def wanted(args, bench):
    queries = bench.queries
    if args.split:
        queries = [q for q in queries if q["split"] == args.split]
    if args.only:
        keep = {int(x) for x in args.only.split(",")}
        queries = [q for q in queries if q["mcsa_id"] in keep]
    if args.limit:
        queries = queries[:args.limit]
    return queries


def step_search(data, bench, args):
    runs = data.setdefault("search", {})
    data.setdefault("search_machine", []).append(idle_or_exit(args))
    methods = [m for m in METHODS if not args.methods or m[0] in args.methods.split(",")]
    queries = wanted(args, bench)
    started = time.time()
    for method in methods:
        key, tool = method[0], method[1]
        cell = runs.setdefault(key, {})
        todo = [q for q in queries if str(q["mcsa_id"]) not in cell
                and (key != "v2_metal" or q["metals"])]
        if not todo:
            continue
        log(f"{key}: {len(todo)} sites")
        foldseek = foldseek_all(bench, todo) if tool == "foldseek" else None
        if foldseek is not None:
            data.setdefault("foldseek_run", {}).update({k: foldseek[k] for k in ("command", "wall_s", "peak_rss", "error")})
            data["foldseek_run"]["queries"] = len({q["structure"] for q in todo})
        for at, q in enumerate(todo, start=1):
            truth = bench.truth(q)
            if tool in ("v2", "v01"):
                result = run_grep(bench, q, method)
            elif tool == "folddisco":
                result = run_folddisco(bench, q, method)
            else:
                result = foldseek_result(foldseek, q)
            cell[str(q["mcsa_id"])] = digest(bench, q, truth, result)
            if key == "fd" and "error" not in result:
                runs.setdefault("fd_by_rmsd", {})[str(q["mcsa_id"])] = digest(bench, q, truth, by_rmsd(result))
            if at % 100 == 0:
                log(f"  {at}/{len(todo)}, {time.time() - started:.0f} s")
                save(data)
        save(data)


MIRROR_ARMS = [("fixed", ["--mirror", "--calibrate", "fixed"]),
               ("even", ["--mirror", "--calibrate", "even"]),
               ("odd", ["--mirror", "--calibrate", "odd"]),
               ("fixed_wide", ["--mirror", "--calibrate", "fixed", "--max-rmsd", "3.0"]),
               ("even_wide", ["--mirror", "--calibrate", "even", "--max-rmsd", "3.0"]),
               ("odd_wide", ["--mirror", "--calibrate", "odd", "--max-rmsd", "3.0"])]


def step_mirror(data, bench, args):
    """The mirror image of every site, searched like the site. No structure holds the mirror
    image of a site of L-amino acids as such, so a hit is a chance match, and the E-value
    printed beside it can be checked: hits with E <= x should come about x times a search.
    One exception is kept apart: a site that is close to its own mirror image (three residues
    nearly in a plane, a site on a symmetry axis) is found again in its homologues, and that
    is no chance. So the matches are also counted without the structures the site is related
    to (its positives, and all that the benchmark sets aside as neither right nor wrong)."""
    runs = data.setdefault("mirror", {})
    queries = wanted(args, bench)
    for key, extra in MIRROR_ARMS:
        cell = runs.setdefault(key, {})
        todo = [q for q in queries if str(q["mcsa_id"]) not in cell]
        if todo:
            log(f"mirror {key}: {len(todo)} sites")
        for q in todo:
            result = grep_query(V2, INDEX["v2"], bench.path(q["structure"]), q["residues"], extra)
            first = {}
            for match in result["matches"]:
                first.setdefault(match["id"], match)
            truth = bench.truth(q)
            related = truth["positives"] | truth["neutral"]
            cell[str(q["mcsa_id"])] = {
                "error": result.get("error"), "sigma0": result.get("sigma0"), "decoys": result.get("decoys"),
                "wall_s": result["wall_s"], "residues": len(q["residues"]),
                # Every match, the best one of each structure, and of each unrelated structure.
                "e": sorted(m["evalue"] for m in result["matches"]),
                "e_structures": sorted(m["evalue"] for m in first.values()),
                "e_unrelated": sorted(m["evalue"] for sid, m in first.items() if sid not in related),
                "best": [(m["id"], m["id"] in related, round(m["rmsd"], 3), m["evalue"], m.get("matched"))
                         for m in list(first.values())[:8]],
                "rmsd": sorted(m["rmsd"] for m in result["matches"])[:5]}
        save(data)


# ── the report ───────────────────────────────────────────────────────────────────────────────

def in_stratum(q, stratum):
    return stratum == "all" or stratum in q["strata"] or q["split"] == stratum


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


def summary(cell, queries):
    """Over the sites that have a positive: mean sensitivity to the first false positive, mean
    average precision, pooled counts. A site the tool failed on counts as nothing found."""
    rows = []
    failed = 0
    for q in queries:
        r = cell.get(str(q["mcsa_id"]))
        if r is None:
            continue
        if r.get("error"):
            failed += 1
        rows.append(r)
    scored = [r for r in rows if r["positives"] > 0]
    positives = sum(r["positives"] for r in scored)
    walls = [r["wall_s"] for r in rows if r.get("wall_s") is not None]
    return {"sites": len(rows), "scored": len(scored), "failed": failed, "positives": positives,
            "roc1": mean(r["roc1"] for r in scored), "ap": mean(r["average_precision"] for r in scored),
            "recall": mean(r["recall"] for r in scored),
            "tp": sum(r["tp"] for r in scored),
            "before_fp": sum(r["tp_before_first_fp"] for r in scored),
            "fp": sum(r["fp"] for r in rows), "fp_sites": sum(1 for r in rows if r["fp"] > 0),
            "all_before_fp": sum(1 for r in scored if r["tp_before_first_fp"] == r["positives"]),
            "median_wall_ms": statistics.median(walls) * 1000 if walls else None}


def pct(x):
    return "–" if x != x else f"{100 * x:.1f}%"


def stratum_table(data, bench, stratum, title, keys):
    queries = [q for q in bench.queries if in_stratum(q, stratum)]
    lines = [f"**{title}**", "",
             "| Method | Sites scored | Positives | Sensitivity to 1st FP (mean) | PR-AUC (mean AP) | Recall (mean) | Positives ahead of 1st FP (pooled) | Found (pooled) | False positives | Sites with a FP |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key in keys:
        cell = data["search"].get(key)
        if not cell:
            continue
        s = summary(cell, queries)
        if s["sites"] == 0:
            continue
        note = f" ({s['failed']} failed)" if s["failed"] else ""
        lines.append(f"| {LABEL[key]} | {s['scored']}{note} | {s['positives']} | {pct(s['roc1'])} | {pct(s['ap'])} | "
                     f"{pct(s['recall'])} | {s['before_fp']} ({pct(s['before_fp'] / s['positives'] if s['positives'] else float('nan'))}) | "
                     f"{s['tp']} ({pct(s['tp'] / s['positives'] if s['positives'] else float('nan'))}) | {s['fp']} | {s['fp_sites']} of {s['sites']} |")
    return "\n".join(lines)


def size_table(data, bench, keys):
    """The same figures by the number of residues in the site: where the false positives are."""
    sizes = [("3", lambda n: n == 3), ("4", lambda n: n == 4), ("5", lambda n: n == 5), ("6 or more", lambda n: n >= 6)]
    lines = ["| Method | " + " | ".join(f"{name} residues: sens. to 1st FP | found | FP" for name, _ in sizes) + " |",
             "|---|" + "---:|" * (3 * len(sizes))]
    for key in keys:
        cell = data["search"].get(key)
        if not cell:
            continue
        cells = []
        for _, keep in sizes:
            s = summary(cell, [q for q in bench.queries if keep(len(q["residues"]))])
            cells.append(f"{pct(s['roc1'])} | {s['tp']} of {s['positives']} | {s['fp']}")
        lines.append(f"| {LABEL[key]} | " + " | ".join(cells) + " |")
    counts = [sum(1 for q in bench.queries if keep(len(q["residues"]))) for _, keep in sizes]
    lines.append("")
    lines.append("Sites: " + ", ".join(f"{n} of {name} residues" for (name, _), n in zip(sizes, counts)) + ".")
    return "\n".join(lines)


def reach_table(data, bench, keys):
    """The same figures on the sites v0.1 can search and on those it cannot (its index needs three
    query residues within its CA-CA window): how much of a difference from v0.1 is reach."""
    v01 = data["search"].get("v01") or {}
    can = [q for q in bench.queries if str(q["mcsa_id"]) in v01 and not v01[str(q["mcsa_id"])].get("error")]
    cannot = [q for q in bench.queries if str(q["mcsa_id"]) in v01 and v01[str(q["mcsa_id"])].get("error")]
    parts = [(f"{len(can)} sites v0.1 can search", can), (f"{len(cannot)} sites v0.1 cannot search", cannot)]
    lines = ["| Method | " + " | ".join(f"{name}: sens. to 1st FP | found | FP" for name, _ in parts) + " |",
             "|---|" + "---:|" * (3 * len(parts))]
    for key in keys:
        cell = data["search"].get(key)
        if not cell:
            continue
        cells = []
        for _, queries in parts:
            s = summary(cell, queries)
            cells.append(f"{pct(s['roc1'])} | {s['tp']} of {s['positives']} | {s['fp']}")
        lines.append(f"| {LABEL[key]} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def cross_table(data, bench, keys):
    lines = ["| Method | Sites | Other-fold structures of the same EC number | Hit | Hit on the annotated site | Sites with an on-site hit |",
             "|---|---:|---:|---:|---:|---:|"]
    for key in keys:
        cell = data["search"].get(key)
        if not cell:
            continue
        rows = [cell[str(q["mcsa_id"])]["cross"] for q in bench.queries
                if str(q["mcsa_id"]) in cell and "cross" in cell[str(q["mcsa_id"])]]
        if not rows:
            continue
        total = sum(r["structures"] for r in rows)
        lines.append(f"| {LABEL[key]} | {len(rows)} | {total} | {sum(len(r['hit']) for r in rows)} | "
                     f"{sum(len(r['on_site']) for r in rows)} | {sum(1 for r in rows if r['on_site'])} |")
    return "\n".join(lines)


def mode_table(data, bench):
    lines = ["| Stratum | Method | TP rigid | TP tethered | TP two-lobe | FP rigid | FP tethered | FP two-lobe |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for stratum, title in STRATA[:3]:
        for key in ("v2", "v2_flex"):
            cell = data["search"].get(key, {})
            modes = collections.Counter()
            for q in bench.queries:
                r = cell.get(str(q["mcsa_id"]))
                if r and in_stratum(q, stratum):
                    modes.update(r["modes"])
            lines.append(f"| {title} | {LABEL[key]} | " + " | ".join(
                str(modes.get(f"{kind} {mode}", 0)) for kind in ("tp", "fp") for mode in ("rigid", "tethered", "two_lobe")) + " |")
    return "\n".join(lines)


def calibration_table(data, bench):
    lines = []
    mirror = data.get("mirror", {})
    header = "| Search | Sites | " + " | ".join(f"E ≤ {x:g}" for x in E_LEVELS) + " |"
    rule = "|---|---:|" + "---:|" * len(E_LEVELS)
    for split, title in (("all", "all sites"), ("dev", "development split"), ("held_out", "held-out split")):
        queries = [q for q in bench.queries if in_stratum(q, split)]
        lines += [f"**Mean chance matches per search, {title}** (predicted: the E-value itself)", "", header, rule]
        lines.append("| predicted | | " + " | ".join(f"{x:g}" for x in E_LEVELS) + " |")
        arms = [("fixed", ["fixed"], "mirror image, fixed σ0"),
                ("halves", ["even", "odd"], "mirror image, σ0 fitted on the other half of the index"),
                ("fixed_wide", ["fixed_wide"], "mirror image, fixed σ0, `--max-rmsd 3.0`"),
                ("halves_wide", ["even_wide", "odd_wide"], "mirror image, σ0 fitted on the other half, `--max-rmsd 3.0`")]
        for _, keys, label in arms:
            found = [mirror[k][str(q["mcsa_id"])] for k in keys if k in mirror for q in queries
                     if str(q["mcsa_id"]) in mirror[k] and not mirror[k][str(q["mcsa_id"])].get("error")]
            sizes = [("", lambda n: True), (", sites of 3 residues", lambda n: n == 3),
                     (", sites of 4 residues", lambda n: n == 4), (", sites of 5 residues or more", lambda n: n >= 5)]
            for what, per in (("e", "matches"), ("e_structures", "structures"), ("e_unrelated", "unrelated structures")):
                for size, keep in (sizes if what == "e_unrelated" else sizes[:1]):
                    searches = [s for s in found if what in s and keep(s.get("residues", 0))]
                    if not searches:
                        continue
                    cells = [mean(sum(1 for e in s[what] if e <= x) for s in searches) for x in E_LEVELS]
                    lines.append(f"| {label}, {per}{size} | {len(searches)} | " + " | ".join(f"{c:.3f}" for c in cells) + " |")
        cell = data["search"].get("v2", {})
        real = [cell[str(q["mcsa_id"])] for q in queries if str(q["mcsa_id"]) in cell and not cell[str(q["mcsa_id"])].get("error")]
        if real:
            cells = [mean(sum(1 for e in r["fp_e"] if e <= x) for r in real) for x in E_LEVELS]
            lines.append(f"| the site itself (default): structures judged false positives | {len(real)} | " + " | ".join(f"{c:.3f}" for c in cells) + " |")
            cells = [mean(sum(1 for e in r["tp_e"] if e <= x) for r in real) for x in E_LEVELS]
            lines.append(f"| the site itself (default): positives found | {len(real)} | " + " | ".join(f"{c:.3f}" for c in cells) + " |")
        lines.append("")
    return "\n".join(lines)


def step_report(data, bench, timing=None):
    counts = bench.manifest["counts"]
    print(f"Corpus: {counts['structures']} structures, {counts['queries']} sites "
          f"({counts.get('with_positives', 0)} with a positive in the corpus); "
          f"dev {counts.get('dev', 0)}, held out {counts.get('held_out', 0)}; "
          + ", ".join(f"{k[8:]} {v}" for k, v in sorted(counts.items()) if k.startswith("stratum_")))
    print()
    if "index" in data:
        print("| Index | Size | Build time | Peak RSS |\n|---|---:|---:|---:|")
        for tool in ("v2", "v01", "folddisco", "foldseek"):
            b = data["index"].get(tool)
            if b:
                print(f"| {tool} | {b['bytes'] / C.MIB:.1f} MiB | {b['wall_s']:.1f} s | {b['peak_rss'] / C.MIB:.0f} MiB |")
        print()
    main_keys = ["v2", "v2_flex", "v2_auto", "v01", "v01_auto", "fd", "fd_by_rmsd", "fd_conf", "fs"]
    ablation_keys = ["v2", "v2_flex", "v2_auto", "v2_flex_auto", "v2_group", "v2_rmsd", "v2_cacb"]
    for stratum, title in STRATA:
        keys = main_keys + (["v2_metal"] if stratum == "metal" else [])
        print(stratum_table(data, bench, stratum, title, keys))
        print()
    print("**Ablations of v2 (all sites)**\n")
    print(stratum_table(data, bench, "all", "v2 arms", ablation_keys))
    print()
    print(stratum_table(data, bench, "dev", "v2 arms, development split", ablation_keys))
    print()
    print(stratum_table(data, bench, "hinge", "v2 arms, hinge-split enzymes", ablation_keys))
    print()
    print("**Sites v0.1 can and cannot search (all sites)**\n")
    print(reach_table(data, bench, ["v2", "v2_auto", "v01", "v01_auto", "fd", "fd_conf"]))
    print()
    print("**By the number of residues in the site (all sites)**\n")
    print(size_table(data, bench, ["v2", "v2_flex", "v2_auto", "v2_flex_auto", "v01", "v01_auto", "fd", "fd_conf", "fs"]))
    print()
    print("**Convergent evolution: the same EC number in another fold**\n")
    print(cross_table(data, bench, main_keys + ["v2_group"]))
    print()
    print("**How the hits were fitted**\n")
    print(mode_table(data, bench))
    print()
    print(calibration_table(data, bench))
    # The counts above do not depend on what else the machine is doing; the wall times do. So
    # they are read from a pass of their own, made while the machine was idle, when there is one.
    timed = timing if timing is not None else data
    machines = timed.get("search_machine", [])
    loads = ", ".join(f"{m['load_average'][0]:.2f}" for m in machines)
    print("**Median wall time of one query process**"
          + (f" (a separate pass; load average at its start: {loads})" if timing is not None else "") + "\n")
    print("| Method | Sites searched | Median | Mean |\n|---|---:|---:|---:|")
    for key in [m[0] for m in METHODS]:
        cell = timed.get("search", {}).get(key)
        if cell:
            # A query the tool refused returns at once: it is not a search and is not timed.
            walls = [r["wall_s"] for r in cell.values() if r.get("wall_s") is not None and not r.get("error")]
            if walls:
                print(f"| {LABEL[key]} | {len(walls)} | {statistics.median(walls) * 1000:.0f} ms "
                      f"| {mean(walls) * 1000:.0f} ms |")
    if "foldseek_run" in timed:
        f = timed["foldseek_run"]
        print(f"| Foldseek, one run for {f['queries']} query structures | {f['queries']} | {f['wall_s']:.1f} s in all | |")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["index", "search", "mirror", "report"])
    parser.add_argument("--methods", help="only these method keys, comma-separated")
    parser.add_argument("--only", help="only these M-CSA ids, comma-separated")
    parser.add_argument("--limit", type=int, help="only the first N sites")
    parser.add_argument("--split", choices=["dev", "held_out"], help="only the sites of one split")
    parser.add_argument("--out", help="keep the results in this file instead of bench/paper_mcsa.json")
    parser.add_argument("--also", action="append", default=[],
                        help="for the report: add the searches and mirror searches kept in this file (may be repeated)")
    parser.add_argument("--timing", help="for the report: take the wall times from this results file (a pass made on an idle machine)")
    parser.add_argument("--fresh", action="store_true", help="forget the stored results of this step")
    parser.add_argument("--busy-ok", action="store_true", help="run even when the machine is busy (timings are then not to be used)")
    args = parser.parse_args()
    if args.out:
        global RAW
        RAW = os.path.abspath(args.out)
    data = load()
    if args.step == "index":
        step_index(data, args)
        return
    bench = Bench()
    if args.fresh and args.step in ("search", "mirror"):
        if args.methods and args.step == "search":
            for key in args.methods.split(","):
                data.get("search", {}).pop(key, None)
        else:
            data.pop(args.step, None)
    if args.step == "search":
        step_search(data, bench, args)
    elif args.step == "mirror":
        step_mirror(data, bench, args)
    else:
        for path in args.also:
            with open(path) as handle:
                other = json.load(handle)
            for step in ("search", "mirror"):
                for key, cell in other.get(step, {}).items():
                    data.setdefault(step, {}).setdefault(key, {}).update(cell)
        timing = None
        if args.timing:
            with open(args.timing) as handle:
                timing = json.load(handle)
        step_report(data, bench, timing)


if __name__ == "__main__":
    main()
