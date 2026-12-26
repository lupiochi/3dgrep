#!/usr/bin/env python3
"""Head-to-head of 3dgrep (Blood), Folddisco (Rust) and Foldseek (C++) on the corpus of
bench/mcsa_manifest.json. Writes bench/FOLDDISCO_COMPARISON.md.

    python3 -I bench/fetch_tier2.py                    # once: the 1,000-structure corpus
    python3 -I bench/run_folddisco_comparison.py       # everything
    python3 -I bench/run_folddisco_comparison.py --only exp2,report

Four experiments, after Kim et al., "Folddisco" (the figure each one follows is named in the
report):

    exp1   a three-residue catalytic triad and a four- and three-residue zinc finger, on the
           256-structure corpus (Tier 1) and the 1,000-structure one (Tier 2)
    exp2   twelve catalytic sites from M-CSA, each searched in Tier 2
    exp3   the DFG-out and DFG-in kinase switch motifs, and a ligand pocket of a family the
           pocket defaults were never tuned on
    exp4   index time, memory and size, query latency, binary size and source size
    ablation   3dgrep alone: its two hit orders (`--sort rmsd`, `--sort score`) with and
           without partial matches, on the twelve families split into a development half
           and a held-out half, and on the queries of exp1

The tools are the binaries in bench/bin/ (Folddisco, Foldseek) and ./3dgrep. Every method is
judged by bench/scoring.py from the tool's own output order. Raw results go to
bench/comparison.json (not tracked); the blocks of the report between `hand` comment lines are
written by hand and carried over.

Only the Python standard library is used, and this script makes no network request.
"""

import argparse
import hashlib
import importlib.util
import math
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
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def sibling(name):
    """bench/<name>.py as a module (`python3 -I` keeps this folder off the import path)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


B = sibling("run_benchmark")
scoring = sibling("scoring")

MANIFEST = os.path.join(HERE, "mcsa_manifest.json")
REPORT = os.path.join(HERE, "FOLDDISCO_COMPARISON.md")
RAW = os.path.join(HERE, "comparison.json")
WORK = os.path.join(HERE, "index")
SOURCES = os.path.join(HERE, "tmp", "src")
GREP3D = os.path.join(ROOT, "3dgrep")
FOLDDISCO = os.path.join(HERE, "bin", "folddisco", "bin", "folddisco")
FOLDSEEK = os.path.join(HERE, "bin", "foldseek", "bin", "foldseek")

THREADS = 12
THREAD_SETTINGS = [1, 12]
INDEX_REPEATS = 3
WARM_RUNS = 5
RSS_UNIT = 1 if sys.platform == "darwin" else 1024
MIB = 1024.0 * 1024.0

# (key, tool, what it is, extra arguments). `{n}` is the number of query residues.
METHODS = [
    ("g15", "3dgrep", "3dgrep, default (`--max-rmsd 1.5`)", []),
    ("g10", "3dgrep", "3dgrep `--max-rmsd 1.0`", ["--max-rmsd", "1.0"]),
    ("fd", "folddisco", "Folddisco, default", []),
    ("fd_paper", "folddisco", "Folddisco `-d 0.5 -a 5`", ["-d", "0.5", "-a", "5"]),
    ("fd_conf", "folddisco", "Folddisco `--confident`", ["--confident"]),
    ("fd_sens", "folddisco", "Folddisco `--sensitive --max-node N`", ["--sensitive", "--max-node", "{n}"]),
    ("fs", "foldseek", "Foldseek, default (3Di+AA)", []),
    ("fs_ex", "foldseek", "Foldseek `--exhaustive-search 1`", ["--exhaustive-search", "1"]),
]
# Folddisco's default output put in RMSD order here, to see what its own ordering is worth.
DERIVED = [("fd_by_rmsd", "Folddisco, default, re-ranked by RMSD", "fd")]
LABEL = {key: label for key, _, label, _ in METHODS}
LABEL.update({key: label for key, label, _ in DERIVED})


# ── running programs ─────────────────────────────────────────────────────────────────────────

def run(cmd, env=None, cwd=ROOT):
    """Runs `cmd` to its end: exit status, wall time around the process, `ru_maxrss` of that
    one child, and what it printed."""
    full = dict(os.environ)
    full.update(env or {})
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        started = time.perf_counter()
        child = subprocess.Popen(cmd, cwd=cwd, env=full, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        _, status, usage = os.wait4(child.pid, 0)
        wall = time.perf_counter() - started
        assert isinstance(usage, resource.struct_rusage)
        out.seek(0)
        err.seek(0)
        return {"code": os.waitstatus_to_exitcode(status), "wall_s": wall,
                "peak_rss": usage.ru_maxrss * RSS_UNIT,
                "stdout": out.read().decode("utf-8", "replace"),
                "stderr": err.read().decode("utf-8", "replace")}


def shown(cmd, env=None):
    """A command line as it is printed in the report: paths relative to the package root."""
    words = []
    for word in cmd:
        if os.path.isabs(word):
            word = os.path.relpath(word, ROOT)
        words.append(word)
    prefix = "".join(f"{key}={value} " for key, value in (env or {}).items())
    return prefix + " ".join(words)


def last_lines(text, count=3):
    return " | ".join(text.strip().splitlines()[-count:])


# ── the corpus ───────────────────────────────────────────────────────────────────────────────

class Corpus:
    def __init__(self, manifest):
        self.manifest = manifest
        self.entries = {e["id"]: e for e in manifest["structures"]}
        self.path = {sid: os.path.join(HERE, e["path"]) for sid, e in self.entries.items()}
        self.tier_ids = {1: {sid for sid, e in self.entries.items() if e["tier"] == 1},
                         2: set(self.entries)}
        self.families = {f["name"]: f for f in manifest["families"]}

    def members(self, family, tier=2):
        return {sid for sid in self.tier_ids[tier] if family in self.entries[sid]["families"]}

    def in_set(self, name, tier=2):
        return {sid for sid in self.tier_ids[tier] if self.entries[sid]["set"] == name}

    def kinases(self, state):
        return {sid for sid, e in self.entries.items()
                if e["set"] in ("kinase", "kinase_dfg_out") and
                (e.get("dfg") == state if state in ("in", "out") else e.get("dfg") not in ("in", "out"))}

    def flat(self, tier):
        """A flat folder of hard links to the tier's files: one folder all three tools read."""
        folder = os.path.join(WORK, f"flat_t{tier}")
        wanted = {sid + ".cif" for sid in self.tier_ids[tier]}
        if os.path.isdir(folder) and set(os.listdir(folder)) == wanted:
            return folder
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        for sid in sorted(self.tier_ids[tier]):
            os.link(self.path[sid], os.path.join(folder, sid + ".cif"))
        return folder


def id_of(name):
    """The corpus id in a file name or a Foldseek target name (`1TRN_B`, `.../1SGT.cif`)."""
    return os.path.basename(name).split(".")[0].split("_")[0].upper()


# ── indexes ──────────────────────────────────────────────────────────────────────────────────

def index_paths(tier, threads=THREADS):
    base = os.path.join(WORK, f"t{tier}_{threads}")
    return {"3dgrep": os.path.join(base, "grep3d.3dg"),
            "3dgrep_groups": os.path.join(base, "grep3d_groups.3dg"),
            "folddisco": os.path.join(base, "folddisco", "index"),
            "foldseek": os.path.join(base, "foldseek", "db")}


def folder_bytes(folder):
    return sum(os.path.getsize(os.path.join(folder, name)) for name in os.listdir(folder))


def build(tool, flat, out, threads):
    """Builds one index from scratch and measures it."""
    if tool in ("3dgrep", "3dgrep_groups"):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if os.path.exists(out):
            os.remove(out)
        env = {"BLOOD_THREADS": str(threads)}
        cmd = [GREP3D, "index", flat, "--out", out] + (["--groups"] if tool == "3dgrep_groups" else [])
        done = run(cmd, env)
        size = os.path.getsize(out) if os.path.exists(out) else 0
    else:
        env = None
        folder = os.path.dirname(out)
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        if tool == "folddisco":
            cmd = [FOLDDISCO, "index", "-p", flat, "-i", out, "-t", str(threads)]
        else:
            cmd = [FOLDSEEK, "createdb", flat, out, "--threads", str(threads), "-v", "1"]
        done = run(cmd, env)
        size = folder_bytes(folder)
    if done["code"] != 0:
        sys.exit(f"{tool} index failed: {shown(cmd, env)}\n{done['stdout'][-2000:]}{done['stderr'][-2000:]}")
    return {"command": shown(cmd, env), "wall_s": done["wall_s"], "peak_rss": done["peak_rss"], "bytes": size,
            "summary": B.first_line(done["stdout"]) if tool.startswith("3dgrep") else ""}


def ensure_indexes(corpus, tier, log, groups=False):
    """The 12-thread indexes every accuracy run uses; built when they are not there."""
    flat = corpus.flat(tier)
    paths = index_paths(tier)
    tools = ["3dgrep", "folddisco", "foldseek"] + (["3dgrep_groups"] if groups else [])
    for tool in tools:
        if not os.path.exists(paths[tool]):
            done = build(tool, flat, paths[tool], THREADS)
            log(f"  built the {tool} index of tier {tier}: {done['wall_s']:.1f} s, {done['bytes'] / MIB:.1f} MiB")
    return paths


# ── one query, three tools ───────────────────────────────────────────────────────────────────

SELECTOR = re.compile(r"^(.+?):(?:[A-Z]{3})?(-?\d+[A-Za-z]?)$")
FD_RESIDUE = re.compile(r"^(.+?)_?(-?\d+)$")


def selector_parts(selector):
    """`A:57` or `A:HIS57` -> (chain, number)."""
    found = SELECTOR.match(selector)
    if found is None:
        raise ValueError("not a residue selector: " + selector)
    return found.group(1), found.group(2)


def folddisco_residues(selectors):
    """`A:57` -> `A57`; a chain name that ends in a digit needs Folddisco's `CHAIN_NUMBER`."""
    out = []
    for selector in selectors:
        chain, number = selector_parts(selector)
        out.append(f"{chain}_{number}" if chain[-1].isdigit() else chain + number)
    return ",".join(out)


def from_folddisco(token):
    """`A57` or `1_11` -> `A:57`; `_` (no residue matched there) -> None."""
    found = FD_RESIDUE.match(token)
    if not found or token == "_":
        return None
    number = int(found.group(2))
    if number >= 2 ** 63:  # Folddisco prints a negative author number as an unsigned 64-bit one
        number -= 2 ** 64
    return f"{found.group(1)}:{number}"


def grep3d_query(index, structure, residues=None, ligand=None, extra=(), threads=THREADS):
    cmd = [GREP3D, "query", index, "--structure", structure]
    cmd += ["--ligand", ligand] if ligand else ["--residues", residues]
    cmd += list(extra) + ["--max-hits", "1000000", "--json"]
    env = {"BLOOD_THREADS": str(threads)}
    done = run(cmd, env)
    out = {"command": shown(cmd, env), "code": done["code"], "wall_s": done["wall_s"], "matches": []}
    if done["code"] not in (0, 1):
        out["error"] = B.first_line(done["stderr"])
        return out
    report = json.loads(done["stdout"])
    out["elapsed_ms"] = report["elapsed_ms"]
    out["query_residues"] = report["residues"]
    position = {label: i for i, label in enumerate(report["residues"])}
    for hit in report["hits"]:
        residues_hit = [None] * len(report["residues"])
        for pair in hit["pairs"]:
            chain, number = selector_parts(pair["hit"])
            residues_hit[position[pair["query"]]] = f"{chain}:{number}"
        out["matches"].append({"id": B.structure_of(hit), "residues": residues_hit, "rmsd": hit["rmsd"],
                               "matched": hit["matched"], "idf": hit["idf"], "score": hit["score"],
                               "target_residues": hit["target_residues"]})
    return out


def folddisco_query(index, structure, residues, extra=(), threads=THREADS, per_structure=True):
    """`residues` in Folddisco's form. A `--per-structure` line lists every match of the structure;
    the one with the most residues matched, then the lowest RMSD, stands for the structure (this
    is the order `--per-match` prints them in: a match may leave query residues out, shown `_`)."""
    cmd = [FOLDDISCO, "query", "-p", structure, "-q", residues, "-i", index, "-t", str(threads)]
    cmd += list(extra) + (["--per-structure"] if per_structure else []) + ["--header"]
    done = run(cmd)
    out = {"command": shown(cmd), "code": done["code"], "wall_s": done["wall_s"], "matches": []}
    if done["code"] != 0:
        out["error"] = last_lines(done["stderr"], 1)
        return out
    lines = [line for line in done["stdout"].splitlines() if line.strip()]
    if not lines:
        return out
    header = lines[0].split("\t")
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t")))
        if per_structure:
            best = None
            for match in row["matching_residues"].split(";"):
                names, _, rmsd = match.rpartition(":")
                if not names:
                    continue
                residues = [from_folddisco(t) for t in names.split(",")]
                key = (-sum(1 for r in residues if r), float(rmsd))
                if best is None or key < best[0]:
                    best = (key, residues)
            if best is None:
                continue
            out["matches"].append({"id": id_of(row["tid"]), "residues": best[1],
                                   "rmsd": best[0][1], "min_rmsd": float(row["min_rmsd"]),
                                   "idf": float(row["idf"]), "matched": -best[0][0],
                                   "sites": row["matching_residues"].count(";") + 1})
        else:
            out["matches"].append({"id": id_of(row["tid"]),
                                   "residues": [from_folddisco(t) for t in row["matching_residues"].split(",")],
                                   "rmsd": float(row["rmsd"]), "idf": float(row["idf"]),
                                   "matched": int(row["node_count"])})
    return out


def foldseek_query(db, structure, extra=(), threads=THREADS, chains=None):
    """Whole-structure search. Foldseek searches with every chain of the query file and names its
    rows `ID_CHAIN`; only the rows of `chains` (the chains that hold the motif) are kept, so that
    a bound inhibitor or a second protein in the file is not searched for. Rows are put in
    bit-score order and stand for the entry of their target chain."""
    scratch = tempfile.mkdtemp(prefix="foldseek_", dir=os.path.join(HERE, "tmp"))
    table = os.path.join(scratch, "out.m8")
    cmd = [FOLDSEEK, "easy-search", structure, db, table, os.path.join(scratch, "tmp"),
           "--threads", str(threads), "-v", "1"] + list(extra)
    done = run(cmd)
    out = {"command": shown(cmd).replace(os.path.relpath(scratch, ROOT), "bench/tmp/foldseek_run"),
           "code": done["code"], "wall_s": done["wall_s"], "matches": []}
    if done["code"] != 0 or not os.path.exists(table):
        out["error"] = last_lines(done["stderr"] or done["stdout"], 1)
    else:
        rows = []
        with open(table, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                cells = line.rstrip("\n").split("\t")
                if len(cells) < 12:
                    continue
                query_chain = cells[0].partition("_")[2]
                if chains and query_chain and query_chain not in chains:
                    continue
                rows.append((float(cells[11]), cells))
        rows.sort(key=lambda row: -row[0])
        for bits, cells in rows:
            out["matches"].append({"id": id_of(cells[1]), "residues": None, "bits": bits,
                                   "evalue": float(cells[10]), "target": cells[1]})
    shutil.rmtree(scratch, ignore_errors=True)
    return out


def run_method(method, paths, structure, selectors, per_structure=True):
    """One method of METHODS on one residue query."""
    key, tool, _, extra = method
    extra = [word.replace("{n}", str(len(selectors))) for word in extra]
    if tool == "3dgrep":
        return grep3d_query(paths["3dgrep"], structure, residues=",".join(selectors), extra=extra)
    if tool == "folddisco":
        return folddisco_query(paths["folddisco"], structure, folddisco_residues(selectors), extra,
                               per_structure=per_structure)
    return foldseek_query(paths["foldseek"], structure, extra,
                          chains={selector.split(":")[0] for selector in selectors})


# ── scoring ──────────────────────────────────────────────────────────────────────────────────

def as_matches(result, known):
    """[(id, frozenset of residues or None)] in rank order, for the structures of the tier."""
    out = []
    for match in result["matches"]:
        if match["id"] not in known:
            continue
        residues = match["residues"]
        out.append((match["id"], None if residues is None else frozenset(r for r in residues if r)))
    return out


def score(result, truth, known, groups=None, with_matches=False):
    """Structure-level metrics of one run, the recall per group of positives, and (for tools
    that print one line per match) the match-level counts."""
    matches = as_matches(result, known)
    out = scoring.structure_level(matches, truth)
    first = {}
    for match in result["matches"]:
        first.setdefault(match["id"], match)
    out["found_scores"] = {sid: first[sid].get("rmsd", first[sid].get("bits")) for sid in out["found"]}
    if out["first_fp"] is not None:
        hit = first[out["first_fp"]["id"]]
        out["first_fp"]["score"] = hit.get("rmsd", hit.get("bits"))
        out["first_fp"]["unit"] = unit_of(hit)
        out["first_fp"]["residues"] = hit.get("residues")
    for wrong in out["wrong"]:
        hit = first[wrong["id"]]
        wrong["score"] = hit.get("rmsd", hit.get("bits"))
        wrong["unit"] = unit_of(hit)
        wrong["residues"] = hit.get("residues")
    if groups:
        out["groups"] = {name: [len(set(out["found"]) & members), len(members)] for name, members in groups.items()}
    if with_matches:
        out["match_level"] = scoring.match_level(matches, truth)
    out["error"] = result.get("error")
    out["command"] = result["command"]
    out["wall_s"] = result["wall_s"]
    return out


def unit_of(match):
    """What a match's score is: an RMSD in Å (3dgrep, Folddisco) or a bit score (Foldseek)."""
    return "Å" if "rmsd" in match else "bits"


def by_rmsd(result):
    """The same matches, lowest RMSD first (stable)."""
    out = dict(result)
    out["matches"] = sorted(result["matches"], key=lambda m: m["rmsd"])
    return out


def sequence_order(residues):
    """How the matched residues lie along the chain, the query's being in rising order: 'same',
    'reversed', 'permuted', or 'chains' when they are not all in one chain."""
    present = [r for r in residues if r]
    chains = {r.split(":")[0] for r in present}
    if len(chains) != 1:
        return "chains"
    numbers = [int(re.sub(r"[A-Za-z]$", "", r.split(":")[1])) for r in present]
    if numbers == sorted(numbers):
        return "same"
    if numbers == sorted(numbers, reverse=True):
        return "reversed"
    return "permuted"


def order_counts(result, truth, known):
    """Matches by sequence order and by verdict."""
    out = {}
    for match in result["matches"]:
        if match["id"] not in known or match["residues"] is None:
            continue
        verdict = scoring.judge(match["id"], frozenset(r for r in match["residues"] if r), truth)
        kind = "tp" if verdict == "tp" else "neutral" if verdict == "neutral" else "fp"
        cell = out.setdefault(sequence_order(match["residues"]), {"tp": 0, "fp": 0, "neutral": 0, "structures": []})
        cell[kind] += 1
        if kind == "tp" and match["id"] not in cell["structures"]:
            cell["structures"].append(match["id"])
    return out


def triad_sites(corpus, ids):
    """Where the hydrogen-bonded Ser-His-acid triad of each structure is (bench/run_benchmark.py
    finds it from side-chain atoms; no search tool is involved)."""
    out = {}
    for sid in sorted(ids):
        triads = B.catalytic_triads(B.read_atoms(corpus.path[sid]))
        sites = [frozenset(f"{k[0]}:{k[1]}" for k in (t["his"], t["acid"], t["ser"])) for t in triads.values()]
        if sites:
            out[sid] = sites
    return out


# ── experiment 1 ─────────────────────────────────────────────────────────────────────────────

EXP1_QUERIES = [
    {"name": "serine_triad", "structure": "1SGT", "residues": "A:57,A:102,A:195",
     "what": "Ser-His-Asp triad of Streptomyces griseus trypsin"},
    {"name": "zinc_finger_4", "structure": "1G2F", "residues": "F:207,F:212,F:225,F:229",
     "what": "Cys2His2 zinc finger, all four ligands"},
    {"name": "zinc_finger_3", "structure": "1G2F", "residues": "F:207,F:225,F:229",
     "what": "Cys2His2 zinc finger, three of the four ligands"},
]


def exp1_sites(corpus):
    """The known triads of the serine peptidases and of the α/β-hydrolase controls."""
    return triad_sites(corpus, corpus.members("trypsin") | corpus.members("subtilisin") | corpus.in_set("hydrolase_sc"))


def exp1_truth(corpus, tier, query, sites):
    """(truth, groups of positives) of one query of EXP1_QUERIES on one tier."""
    known = corpus.tier_ids[tier]
    if query["name"] == "serine_triad":
        groups = {"PA clan": corpus.members("trypsin", tier), "SB clan": corpus.members("subtilisin", tier)}
        return {"positives": groups["PA clan"] | groups["SB clan"], "controls": corpus.in_set("hydrolase_sc") & known,
                "neutral": set(), "sites": sites}, groups
    groups = {"zinc fingers": corpus.in_set("zinc_finger", tier)}
    return {"positives": groups["zinc fingers"], "controls": set(), "neutral": set(), "sites": {}}, groups


def exp1(corpus, log):
    out = {}
    sites = exp1_sites(corpus)
    for tier in (1, 2):
        paths = ensure_indexes(corpus, tier, log)
        known = corpus.tier_ids[tier]
        for query in EXP1_QUERIES:
            selectors = query["residues"].split(",")
            truth, groups = exp1_truth(corpus, tier, query, sites)
            cell = {"query": query, "positives": len(truth["positives"]), "methods": {}, "orders": {},
                    "sites_known": sorted(sid for sid in truth["positives"] if sid in truth["sites"]),
                    "controls": sorted(truth["controls"])}
            raw = {}
            for method in METHODS:
                key, tool = method[0], method[1]
                result = run_method(method, paths, corpus.path[query["structure"]], selectors)
                raw[key] = result
                scored = score(result, truth, known, groups, with_matches=(tool == "3dgrep"))
                if tool == "folddisco":
                    lines = run_method(method, paths, corpus.path[query["structure"]], selectors, per_structure=False)
                    scored["match_level"] = scoring.match_level(as_matches(lines, known), truth)
                    cell["orders"][key] = order_counts(lines, truth, known)
                elif tool == "3dgrep":
                    cell["orders"][key] = order_counts(result, truth, known)
                scored["control_hits"] = control_hits(result, truth)
                cell["methods"][key] = scored
                log(f"  tier {tier} {query['name']} [{key}]: {scored['tp']}/{scored['positives']} positives, "
                    f"{scored['fp']} false, ROC1 {scored['roc1']:.2f}" + (f"  ERROR {scored['error']}" if scored["error"] else ""))
            for key, _, source in DERIVED:
                cell["methods"][key] = score(by_rmsd(raw[source]), truth, known, groups)
            cell["same_output"] = same_output(raw["fd"], raw["fd_paper"])
            out[f"t{tier}:{query['name']}"] = cell
    return out


def control_hits(result, truth):
    """Every match on a control structure, with the verdict."""
    out = []
    for match in result["matches"]:
        if match["id"] in truth["controls"]:
            residues = None if match["residues"] is None else frozenset(r for r in match["residues"] if r)
            out.append({"id": match["id"], "residues": match["residues"],
                        "score": match.get("rmsd", match.get("bits")), "unit": unit_of(match),
                        "verdict": scoring.judge(match["id"], residues, truth)})
    return out


def same_output(a, b):
    return [(m["id"], m["residues"], m["rmsd"]) for m in a["matches"]] == \
           [(m["id"], m["residues"], m["rmsd"]) for m in b["matches"]]


# ── experiment 2 ─────────────────────────────────────────────────────────────────────────────

def family_truth(corpus, family):
    positives = corpus.members(family["name"])
    neutral = set()
    for other in family["neutral_families"]:
        neutral |= corpus.members(other)
    return {"positives": positives, "controls": set(), "neutral": neutral - positives, "sites": {}}


def exp2(corpus, log):
    out = {}
    paths = ensure_indexes(corpus, 2, log)
    known = corpus.tier_ids[2]
    for family in corpus.manifest["families"]:
        selectors = family["query"].split(",")
        truth = family_truth(corpus, family)
        positives = truth["positives"]
        cell = {"family": family["name"], "title": family["title"], "reference": family["reference"],
                "query": family["query"], "residues": [r["name"].upper() + str(r["number"]) for r in family["mcsa"]["residues"]],
                "positives": len(positives), "methods": {}}
        raw = {}
        for method in METHODS:
            result = run_method(method, paths, corpus.path[family["reference"]], selectors)
            raw[method[0]] = result
            cell["methods"][method[0]] = score(result, truth, known)
        for key, _, source in DERIVED:
            cell["methods"][key] = score(by_rmsd(raw[source]), truth, known)
        cell["same_output"] = same_output(raw["fd"], raw["fd_paper"])
        out[family["name"]] = cell
        log("  " + family["name"] + ": " + ", ".join(
            f"{key} {m['tp']}/{m['positives']}+{m['fp']} roc1 {m['roc1']:.2f}" + (" ERR" if m["error"] else "")
            for key, m in cell["methods"].items()))
    return out


# ── experiment 3 ─────────────────────────────────────────────────────────────────────────────

EXP3_METHODS = [
    ("g15", "3dgrep", "3dgrep, default (`--max-rmsd 1.5`)", []),
    ("g10", "3dgrep", "3dgrep `--max-rmsd 1.0`", ["--max-rmsd", "1.0"]),
    ("g30", "3dgrep", "3dgrep `--max-rmsd 3.0` (every candidate, to see the RMSD of both states)", ["--max-rmsd", "3.0"]),
    ("g_c75", "3dgrep", "3dgrep `--coverage 0.75` (one of the five residues may be left out)", ["--coverage", "0.75"]),
    ("fd", "folddisco", "Folddisco, default", []),
    ("fd_conf", "folddisco", "Folddisco `--confident`", ["--confident"]),
    ("fd_sens", "folddisco", "Folddisco `--sensitive --max-node N`", ["--sensitive", "--max-node", "{n}"]),
    ("fs", "foldseek", "Foldseek, default (3Di+AA)", []),
]
LABEL.update({key: label for key, _, label, _ in EXP3_METHODS})
LABEL.update({
    "g_pocket": "3dgrep `--ligand`, default (exact types, coverage 0.3)",
    "g_pocket_group": "3dgrep `--ligand --group` (coverage 0.3)",
    "fd_pocket": "Folddisco, default, the same residues",
    "fd_pocket_conf": "Folddisco `--confident`, the same residues",
    "fs_pocket": "Foldseek, default (whole structure)",
})


def auroc(target_scores, other_scores):
    """The chance that a structure of the target state is ranked ahead of one of the other
    state; ties count one half. Scores: larger is better."""
    if not target_scores or not other_scores:
        return None
    wins = sum(1.0 if a > b else 0.5 if a == b else 0.0 for a in target_scores for b in other_scores)
    return wins / (len(target_scores) * len(other_scores))


def exp3(corpus, log):
    out = {"dfg": {}, "pocket": {}}
    paths = ensure_indexes(corpus, 2, log, groups=True)
    known = corpus.tier_ids[2]
    states = {"in": corpus.kinases("in"), "out": corpus.kinases("out"), "other": corpus.kinases("other")}
    out["states"] = {name: sorted(ids) for name, ids in states.items()}
    for query in corpus.manifest["kinase_states"]["queries"]:
        selectors = query["residues"].split(",")
        target = states[query["state"]]
        other = states["in" if query["state"] == "out" else "out"]
        truth = {"positives": target, "controls": set(), "neutral": states["other"], "sites": {}}
        cell = {"query": query, "positives": len(target), "other_state": len(other), "methods": {}}
        for method in EXP3_METHODS:
            result = run_method(method, paths, corpus.path[query["structure"]], selectors)
            scored = score(result, truth, known)
            first, rank = {}, {}
            for position, match in enumerate(result["matches"], start=1):
                if match["id"] not in first:
                    first[match["id"]] = match
                    rank[match["id"]] = position
            worst = len(result["matches"]) + 1
            scored["state"] = {
                "target_found": sorted(set(first) & target), "other_found": sorted(set(first) & other),
                "unlabelled_found": sorted(set(first) & states["other"]),
                "non_kinase_found": sorted(set(first) - target - other - states["other"]),
                "target_rmsd": sorted(first[sid]["rmsd"] for sid in set(first) & target if "rmsd" in first[sid]),
                "other_rmsd": sorted(first[sid]["rmsd"] for sid in set(first) & other if "rmsd" in first[sid]),
                "auroc": auroc([-rank.get(sid, worst) for sid in target], [-rank.get(sid, worst) for sid in other]),
                "per_kinase": {sid: {"rank": rank[sid], "rmsd": first[sid].get("rmsd"), "bits": first[sid].get("bits"),
                                     "matched": first[sid].get("matched")}
                               for sid in sorted(set(first) & (target | other | states["other"]))},
            }
            cell["methods"][method[0]] = scored
            s = scored["state"]
            log(f"  {query['name']} [{method[0]}]: target state {len(s['target_found'])}/{len(target)}, other state "
                f"{len(s['other_found'])}/{len(other)}, non-kinases {len(s['non_kinase_found'])}"
                + (f"  ERROR {scored['error']}" if scored["error"] else ""))
        out["dfg"][query["name"]] = cell

    holdout = corpus.manifest["pocket_holdout"]
    positives = corpus.members(holdout["family"])
    truth = {"positives": positives, "controls": set(), "neutral": set(), "sites": {}}
    structure = corpus.path[holdout["structure"]]
    cell = {"holdout": holdout, "positives": len(positives), "methods": {}}
    runs = [("g_pocket", paths["3dgrep"], []), ("g_pocket_group", paths["3dgrep_groups"], ["--group"])]
    pocket = None
    for key, index, extra in runs:
        result = grep3d_query(index, structure, ligand=holdout["ligand"], extra=extra)
        if pocket is None and "query_residues" in result:
            pocket = result["query_residues"]
        cell["methods"][key] = score(result, truth, known)
        cell["methods"][key]["matched"] = matched_summary(result, positives)
        cell["methods"][key]["elapsed_ms"] = result.get("elapsed_ms")
    cell["pocket"] = pocket or []
    if pocket:
        n = len(pocket)
        for key, extra in (("fd_pocket", []), ("fd_pocket_conf", ["--confident"])):
            result = folddisco_query(paths["folddisco"], structure, folddisco_residues(pocket), extra)
            cell["methods"][key] = score(result, truth, known)
            cell["methods"][key]["matched"] = matched_summary(result, positives)
        cell["pocket_size"] = n
    result = foldseek_query(paths["foldseek"], structure)
    cell["methods"]["fs_pocket"] = score(result, truth, known)
    for key, m in cell["methods"].items():
        log(f"  pocket [{key}]: {m['tp']}/{m['positives']} positives, {m['fp']} false, ROC1 {m['roc1']:.2f}"
            + (f"  ERROR {m['error']}" if m["error"] else ""))
    out["pocket"] = cell
    return out


def matched_summary(result, positives):
    """Residues matched by the first match of each structure: positives and the rest."""
    first = {}
    for match in result["matches"]:
        first.setdefault(match["id"], match)
    good = sorted((m["matched"] for sid, m in first.items() if sid in positives), reverse=True)
    rest = sorted((m["matched"] for sid, m in first.items() if sid not in positives), reverse=True)
    return {"positives": good, "others_max": rest[0] if rest else 0, "others": len(rest)}


# ── ablation: the specificity score and partial matches ──────────────────────────────────────

# (key, what it is, extra arguments, coverage as the report names it)
ABLATION_ARMS = [
    ("full_rmsd", "every residue, RMSD order (the default)", [], "1.0"),
    ("full_score", "every residue, `--sort score`", ["--sort", "score"], "1.0"),
    ("c75_rmsd", "`--coverage 0.75`, RMSD order", ["--coverage", "0.75"], "0.75"),
    ("c75_score", "`--coverage 0.75 --sort score`", ["--coverage", "0.75", "--sort", "score"], "0.75"),
    ("c60_rmsd", "`--coverage 0.6`, RMSD order", ["--coverage", "0.6"], "0.6"),
    ("c60_score", "`--coverage 0.6 --sort score`", ["--coverage", "0.6", "--sort", "score"], "0.6"),
]
# The score and what is left of it when a term is taken out, each as an order of the hits of the
# RMSD-ordered run (computed here from the `idf`, `target_residues` and `rmsd` of every hit).
SCORE_PARTS = [
    ("A", "idf / (√L · (1 + rmsd)): the score", lambda m: -m["idf"] / (math.sqrt(max(m["target_residues"], 1)) * (1.0 + m["rmsd"]))),
    ("B", "idf / (1 + rmsd): no length term", lambda m: -m["idf"] / (1.0 + m["rmsd"])),
    ("C", "idf / √L: no RMSD term", lambda m: -m["idf"] / math.sqrt(max(m["target_residues"], 1))),
    ("D", "idf alone", lambda m: -m["idf"]),
]
ABLATION_EXP1 = [
    ("g15_rmsd", "`--max-rmsd 1.5`, RMSD order (the default)", []),
    ("g15_score", "`--max-rmsd 1.5 --sort score`", ["--sort", "score"]),
    ("g10_rmsd", "`--max-rmsd 1.0`, RMSD order", ["--max-rmsd", "1.0"]),
    ("g10_score", "`--max-rmsd 1.0 --sort score`", ["--max-rmsd", "1.0", "--sort", "score"]),
]


def development_families(names):
    """The half of the families on which settings may be looked at: the six whose names have the
    smallest SHA-256. The other six are held out. The rule knows nothing about any result."""
    ordered = sorted(names, key=lambda name: hashlib.sha256(name.encode("utf-8")).hexdigest())
    return set(ordered[:len(ordered) // 2])


def slim(scored):
    """What the ablation tables need of one scored run."""
    keep = ("tp", "fp", "fn", "positives", "precision", "recall", "f1", "roc1", "average_precision",
            "tp_before_first_fp", "first_fp", "command", "error", "groups")
    return {key: scored[key] for key in keep if key in scored}


def ablation_family(corpus, family, index, known):
    """Every arm of ABLATION_ARMS on one family's query, and the parts of the score as orders."""
    truth = family_truth(corpus, family)
    cell = {"family": family["name"], "title": family["title"], "positives": len(truth["positives"]),
            "residues": len(family["query"].split(",")), "arms": {}, "parts": {}}
    structure = corpus.path[family["reference"]]
    for key, _, extra, coverage in ABLATION_ARMS:
        result = grep3d_query(index, structure, residues=family["query"], extra=extra)
        cell["arms"][key] = slim(score(result, truth, known))
        if "--sort" in extra:
            continue
        parts = {}
        for name, _, order in SCORE_PARTS:
            ordered = dict(result)
            ordered["matches"] = sorted(result["matches"], key=order)
            parts[name] = slim(score(ordered, truth, known))
        cell["parts"][coverage] = parts
    return cell


def ablation(corpus, log):
    families = corpus.manifest["families"]
    development = development_families([f["name"] for f in families])
    out = {"development": sorted(development),
           "held_out": sorted(f["name"] for f in families if f["name"] not in development),
           "families": {}, "exp1": {}}
    paths = ensure_indexes(corpus, 2, log)
    known = corpus.tier_ids[2]
    for family in families:
        cell = ablation_family(corpus, family, paths["3dgrep"], known)
        cell["split"] = "development" if family["name"] in development else "held out"
        out["families"][family["name"]] = cell
        log(f"  {family['name']} ({cell['split']}): " + ", ".join(
            f"{key} {m['tp']}/{m['positives']}+{m['fp']} roc1 {m['roc1']:.2f}" for key, m in cell["arms"].items()))
    sites = exp1_sites(corpus)
    for tier in (1, 2):
        index = ensure_indexes(corpus, tier, log)["3dgrep"]
        for query in EXP1_QUERIES:
            truth, groups = exp1_truth(corpus, tier, query, sites)
            cell = {"query": query, "positives": len(truth["positives"]), "arms": {}}
            for key, _, extra in ABLATION_EXP1:
                result = grep3d_query(index, corpus.path[query["structure"]], residues=query["residues"], extra=extra)
                cell["arms"][key] = slim(score(result, truth, corpus.tier_ids[tier], groups))
            out["exp1"][f"t{tier}:{query['name']}"] = cell
            log(f"  tier {tier} {query['name']}: " + ", ".join(
                f"{key} {m['tp']}/{m['positives']}+{m['fp']} roc1 {m['roc1']:.2f}" for key, m in cell["arms"].items()))
    return out


# ── experiment 4 ─────────────────────────────────────────────────────────────────────────────

def spread(values):
    return {"p50": statistics.median(values), "p95": B.percentile(values, 0.95), "min": min(values),
            "max": max(values), "mean": statistics.fmean(values)}


def exp4(corpus, log):
    out = {"index": [], "latency": [], "threads": THREAD_SETTINGS, "repeats": INDEX_REPEATS, "warm": WARM_RUNS}
    for tier in (1, 2):
        flat = corpus.flat(tier)
        count = len(corpus.tier_ids[tier])
        for threads in THREAD_SETTINGS:
            paths = index_paths(tier, threads)
            for tool in ("3dgrep", "folddisco", "foldseek"):
                runs = [build(tool, flat, paths[tool], threads) for _ in range(INDEX_REPEATS)]
                row = {"tier": tier, "structures": count, "threads": threads, "tool": tool,
                       "command": runs[0]["command"], "wall_s": statistics.median(r["wall_s"] for r in runs),
                       "wall_all": [r["wall_s"] for r in runs], "peak_rss": max(r["peak_rss"] for r in runs),
                       "bytes": runs[-1]["bytes"], "summary": runs[-1]["summary"]}
                out["index"].append(row)
                log(f"  index tier {tier}, {threads} thread(s), {tool}: {row['wall_s']:.2f} s, "
                    f"{row['peak_rss'] / MIB:.0f} MiB RSS, {row['bytes'] / MIB:.1f} MiB on disk")
    families = corpus.manifest["families"]
    for tier in (1, 2):
        for threads in THREAD_SETTINGS:
            paths = index_paths(tier, threads)
            for tool in ("3dgrep", "folddisco", "foldseek"):
                per_query, inner, example = [], [], ""
                for family in families:
                    structure = corpus.path[family["reference"]]
                    selectors = family["query"].split(",")
                    walls, timers = [], []
                    for attempt in range(WARM_RUNS + 1):
                        if tool == "3dgrep":
                            result = grep3d_query(paths["3dgrep"], structure, residues=",".join(selectors), threads=threads)
                        elif tool == "folddisco":
                            result = folddisco_query(paths["folddisco"], structure, folddisco_residues(selectors),
                                                     threads=threads)
                        else:
                            result = foldseek_query(paths["foldseek"], structure, threads=threads)
                        example = example or result["command"]
                        if attempt == 0:
                            continue  # the first run brings the index into the file cache
                        walls.append(result["wall_s"] * 1000.0)
                        if "elapsed_ms" in result:
                            timers.append(result["elapsed_ms"])
                    per_query.append(statistics.median(walls))
                    if timers:
                        inner.append(statistics.median(timers))
                row = {"tier": tier, "threads": threads, "tool": tool, "example": example,
                       "process_ms": spread(per_query), "per_query_ms": per_query}
                if inner:
                    row["search_ms"] = spread(inner)
                out["latency"].append(row)
                log(f"  latency tier {tier}, {threads} thread(s), {tool}: p50 {row['process_ms']['p50']:.1f} ms, "
                    f"p95 {row['process_ms']['p95']:.1f} ms")
    out["footprint"] = footprint()
    return out


def count_lines(folder, suffixes, skip=()):
    files = lines = 0
    for base, folders, names in os.walk(folder):
        folders[:] = [f for f in folders if f not in skip]
        for name in names:
            if name.endswith(suffixes):
                files += 1
                with open(os.path.join(base, name), "rb") as handle:
                    lines += sum(1 for _ in handle)
    return {"files": files, "lines": lines}


def arm64_bytes(path):
    """Size of the arm64 slice of a universal binary (`lipo -detailed_info`), or the file size."""
    try:
        done = subprocess.run(["lipo", "-detailed_info", path], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"architecture arm64\b.*?\bsize (\d+)", done.stdout, re.S)
    return int(found.group(1)) if found else None


def linked_libraries(path):
    try:
        done = subprocess.run(["otool", "-arch", "arm64", "-L", path], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.split()[0] for line in done.stdout.splitlines()[1:] if line.strip()]


def footprint():
    out = {"binaries": {}, "source": {}}
    for name, path in (("3dgrep", GREP3D), ("folddisco", FOLDDISCO), ("foldseek", FOLDSEEK)):
        out["binaries"][name] = {"bytes": os.path.getsize(path), "arm64_bytes": arm64_bytes(path),
                                 "libraries": linked_libraries(path)}
    blood = os.path.join(ROOT, "src")
    code = count_lines(blood, (".blood",))
    tests = {"files": 0, "lines": 0}
    for base, _, names in os.walk(blood):
        for name in names:
            if name.endswith("_tests.blood"):
                tests["files"] += 1
                with open(os.path.join(base, name), "rb") as handle:
                    tests["lines"] += sum(1 for _ in handle)
    out["source"]["3dgrep"] = {"language": "Blood", "files": code["files"] - tests["files"],
                               "lines": code["lines"] - tests["lines"], "test_files": tests["files"],
                               "test_lines": tests["lines"], "dependencies": "none outside the Blood standard library"}
    for name in ("folddisco", "foldseek"):
        folder = os.path.join(SOURCES, name)
        if not os.path.isdir(folder):
            continue
        tops = [os.path.join(folder, d) for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d))]
        if len(tops) != 1:
            continue
        top = tops[0]
        if name == "folddisco":
            entry = {"language": "Rust", **count_lines(os.path.join(top, "src"), (".rs",))}
            entry["all_rust"] = count_lines(top, (".rs",), skip=("target",))
            lock = os.path.join(top, "Cargo.lock")
            if os.path.exists(lock):
                with open(lock, "r", encoding="utf-8") as handle:
                    entry["crates_in_lock"] = handle.read().count("[[package]]") - 1
            toml = os.path.join(top, "Cargo.toml")
            if os.path.exists(toml):
                with open(toml, "r", encoding="utf-8") as handle:
                    text = handle.read()
                found = re.search(r"^\[dependencies\]\n(.*?)(?:^\[|\Z)", text, re.S | re.M)
                if found:
                    entry["direct_dependencies"] = [line.split("=")[0].strip() for line in found.group(1).splitlines()
                                                    if "=" in line and not line.strip().startswith("#")]
        else:
            suffixes = (".cpp", ".h", ".c", ".hpp", ".cc")
            entry = {"language": "C++", **count_lines(os.path.join(top, "src"), suffixes)}
            entry["vendored"] = count_lines(os.path.join(top, "lib"), suffixes)
        out["source"][name] = entry
    return out


# ── the report ───────────────────────────────────────────────────────────────────────────────

table, pct, ms = B.table, B.pct, B.ms

HAND = {name: (f"<!-- hand:{name}:begin (written by hand; run_folddisco_comparison.py keeps this block) -->",
               f"<!-- hand:{name}:end -->") for name in ("summary", "analysis")}


def kept(name):
    begin, end = HAND[name]
    try:
        with open(REPORT, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        text = ""
    start, stop = text.find(begin), text.find(end)
    if start < 0 or stop < start:
        return begin + "\n\n_Not written yet._\n\n" + end
    return text[start:stop + len(end)]


def score_text(value, unit="Å"):
    if value is None:
        return "-"
    return f"{value:.0f} bits" if unit == "bits" else f"{value:.3f} Å"


def roc1_cell(m):
    if m.get("error"):
        return "refused"
    return f"{m['roc1']:.2f}"


def first_fp_text(m):
    first = m["first_fp"]
    if m.get("error"):
        return "query refused: " + m["error"]
    if first is None:
        return "none"
    return (f"{first['id']} ({first['kind'].replace('fp ', '')}, rank {first['rank']}, "
            f"{score_text(first.get('score'), first.get('unit', 'Å'))})")


def triad_tables(cell, tier):
    rows = []
    for key in [m[0] for m in METHODS] + [d[0] for d in DERIVED]:
        m = cell["methods"][key]
        pa, sb = m["groups"]["PA clan"], m["groups"]["SB clan"]
        rows.append([LABEL[key], f"{pa[0]}/{pa[1]}", f"{sb[0]}/{sb[1]}", f"{m['tp']}/{m['positives']}", m["fp"],
                     pct(m["precision"]), pct(m["recall"]), f"{m['f1']:.2f}", f"{m['precision_at_k']:.2f}",
                     f"{m['roc1']:.2f} ({m['tp_before_first_fp']}/{m['positives']})", first_fp_text(m)])
    out = table(["method", "PA clan (homologous)", "SB clan (convergent)", "positives found", "false positives",
                 "precision", "recall", "F1", f"precision@{cell['positives']}",
                 "sensitivity up to the 1st FP", "first false positive"], rows)
    out += ["", "Match level (one row per reported match; Foldseek reports chains, not motif matches):", ""]
    rows = []
    for key, tool, _, _ in METHODS:
        if tool == "foldseek":
            continue
        ml = cell["methods"][key]["match_level"]
        rows.append([LABEL[key], ml["matches"], ml["tp"], ml["tp_repeats"], ml["fp off-site"], ml["fp control"],
                     ml["fp other"], ml["neutral"], pct(ml["precision"])])
    out += table(["method", "matches", "on the site of a positive", "of those, further matches of a structure "
                  "already found", "false: beside the known triad of a positive", "false: on a control structure",
                  "false: on another structure", "neutral", "precision over matches"], rows)
    out += ["", "What each method reports on the eight α/β-hydrolase controls:", ""]
    rows = []
    for key, _, _, _ in METHODS:
        hits = cell["methods"][key]["control_hits"]
        if not hits:
            rows.append([LABEL[key], "no match on a control", "-"])
            continue
        text = "; ".join(f"{h['id']} {' '.join(r or '_' for r in h['residues']) if h['residues'] else '(whole chain)'} "
                         f"{score_text(h['score'], h.get('unit', 'Å'))}" for h in hits)
        verdicts = sorted({h["verdict"] for h in hits})
        rows.append([LABEL[key], text, ", ".join(v.replace("fp control", "false positive") for v in verdicts)])
    out += table(["method", "matches on control structures", "counted as"], rows)
    return out


def finger_tables(cell):
    rows = []
    for key in [m[0] for m in METHODS] + [d[0] for d in DERIVED]:
        m = cell["methods"][key]
        rows.append([LABEL[key], f"{m['tp']}/{m['positives']}", m["fp"], pct(m["precision"]), pct(m["recall"]),
                     f"{m['f1']:.2f}", f"{m['roc1']:.2f} ({m['tp_before_first_fp']}/{m['positives']})", first_fp_text(m)])
    return table(["method", "zinc-finger structures found", "false positives", "precision", "recall", "F1",
                  "sensitivity up to the 1st FP", "first false positive"], rows)


def order_table(cell):
    rows = []
    for key, tool, _, _ in METHODS:
        if key not in cell["orders"]:
            continue
        orders = cell["orders"][key]
        cells = [LABEL[key]]
        for kind in ("same", "reversed", "permuted", "chains"):
            o = orders.get(kind)
            cells.append("0" if o is None else f"{o['tp']} true in {len(o['structures'])} structures, {o['fp']} false")
        rows.append(cells)
    return table(["method", "same order as the query", "reversed order", "another order", "across chains"], rows)


def exp2_tables(data):
    keys = [m[0] for m in METHODS if m[0] != "fd_paper"] + [d[0] for d in DERIVED]
    families = list(data.values())
    out = ["Sensitivity up to the first false positive, per query (structure level):", ""]
    rows = []
    for cell in families:
        rows.append([f"{cell['title']} ({cell['reference']}: {' '.join(cell['residues'])})", cell["positives"]] +
                    [roc1_cell(cell["methods"][key]) for key in keys])
    rows.append(["**mean of the 12**", ""] + [f"**{statistics.fmean(c['methods'][k]['roc1'] for c in families):.2f}**"
                                              for k in keys])
    rows.append(["queries with all members ahead of the first FP", ""] +
                [sum(1 for c in families if c["methods"][k]["roc1"] == 1.0) for k in keys])
    out += table(["family (query structure: residues)", "members"] + [LABEL[k] for k in keys], rows)
    out += ["", "F1 (structure level), precision and recall under each method's own cut-off:", ""]
    rows = []
    for cell in families:
        rows.append([cell["title"]] + [("refused" if cell["methods"][k].get("error") else
                                        f"{cell['methods'][k]['f1']:.2f} ({cell['methods'][k]['tp']}/{cell['positives']}, "
                                        f"+{cell['methods'][k]['fp']})") for k in keys if k != "fd_by_rmsd"])
    shown_keys = [k for k in keys if k != "fd_by_rmsd"]
    rows.append(["**mean F1**"] + [f"**{statistics.fmean(c['methods'][k]['f1'] for c in families):.2f}**" for k in shown_keys])
    rows.append(["mean precision"] + [pct(statistics.fmean(c["methods"][k]["precision"] for c in families)) for k in shown_keys])
    rows.append(["mean recall"] + [pct(statistics.fmean(c["methods"][k]["recall"] for c in families)) for k in shown_keys])
    out += table(["family: F1 (members found / members, + false positives)"] + [LABEL[k] for k in shown_keys], rows)
    out += ["", "First false positive of each query:", ""]
    rows = []
    for cell in families:
        rows.append([cell["title"]] + [first_fp_text(cell["methods"][k]) for k in ("g15", "fd", "fd_conf", "fs")])
    out += table(["family"] + [LABEL[k] for k in ("g15", "fd", "fd_conf", "fs")], rows)
    return out


def median_text(values):
    if not values:
        return "-"
    return f"{statistics.median(values):.2f} ({min(values):.2f}-{max(values):.2f})"


def exp3_tables(data):
    out = []
    for name, cell in data["dfg"].items():
        query = cell["query"]
        other = "DFG-in" if query["state"] == "out" else "DFG-out"
        out += [f"### `{name}`: `{query['structure']}` `{query['residues']}` ({' '.join(query['expect'])}), "
                f"DFG-{query['state']}", "",
                f"Positives: the {cell['positives']} kinases KLIFS calls DFG-{query['state']}. The {cell['other_state']} "
                f"{other} kinases are the wrong state, and a hit on one is a false positive, as is a hit on a "
                "non-kinase. Kinases without a KLIFS state are neutral.", ""]
        rows = []
        for key, _, label, _ in EXP3_METHODS:
            m = cell["methods"][key]
            s = m["state"]
            rows.append([label, f"{len(s['target_found'])}/{cell['positives']}", f"{len(s['other_found'])}/{cell['other_state']}",
                         len(s["non_kinase_found"]), pct(m["precision"]), pct(m["recall"]), f"{m['f1']:.2f}",
                         f"{m['roc1']:.2f}", "-" if s["auroc"] is None else f"{s['auroc']:.2f}",
                         median_text(s["target_rmsd"]), median_text(s["other_rmsd"])])
        out += table(["method", f"DFG-{query['state']} found", f"{other} found (wrong state)", "non-kinases",
                      "precision", "recall", "F1", "sensitivity up to the 1st FP",
                      "AUROC, right state ahead of wrong state", f"RMSD Å of DFG-{query['state']} hits: median (range)",
                      f"RMSD Å of {other} hits: median (range)"], rows)
        out.append("")
    cell = data["pocket"]
    holdout = cell["holdout"]
    out += [f"### Holdout pocket: `{holdout['structure']}` `--ligand {holdout['ligand']}`", "",
            f"The pocket 3dgrep derives ({cell.get('pocket_size', 0)} residues within 5 Å of the ligand): "
            + " ".join(cell["pocket"]) + f". Positives: the {cell['positives']} structures of the family.", ""]
    rows = []
    for key, m in cell["methods"].items():
        matched = m.get("matched")
        rows.append([LABEL[key], f"{m['tp']}/{m['positives']}", m["fp"], pct(m["precision"]), pct(m["recall"]),
                     f"{m['f1']:.2f}", f"{m['precision_at_k']:.2f}", f"{m['roc1']:.2f}", first_fp_text(m),
                     "-" if not matched else (f"{min(matched['positives'])}-{max(matched['positives'])}"
                                              if matched["positives"] else "-"),
                     "-" if not matched else matched["others_max"]])
    out += table(["method", "family members found", "false positives", "precision", "recall", "F1",
                  f"precision@{cell['positives']}", "sensitivity up to the 1st FP", "first false positive",
                  "residues matched in members", "most residues matched in a non-member"], rows)
    return out


def exp4_tables(data):
    out = [f"Index build. Median wall time of {data['repeats']} builds, largest peak RSS of the three "
           "(`ru_maxrss` of the one process).", ""]
    rows = []
    for row in data["index"]:
        rows.append([row["structures"], row["threads"], row["tool"], f"{row['wall_s']:.2f}",
                     f"{row['peak_rss'] / MIB:.0f}", f"{row['bytes'] / MIB:.1f}",
                     f"{row['bytes'] / 1024.0 / row['structures']:.0f}"])
    out += table(["structures", "threads", "tool", "wall s", "peak RSS MiB", "on disk MiB", "KiB / structure"], rows)
    out += ["", f"Query latency over the 12 M-CSA queries: each query is run once unmeasured and then {data['warm']} "
            "times; the median of those is the query's time; the table gives the median (p50) and the 95th "
            "percentile (nearest rank: the second slowest of 12 is not reached, so it is the slowest query) "
            "over the 12 queries. *Process* is the whole command from outside, the same for the three tools; "
            "*search* is 3dgrep's own timer.", ""]
    rows = []
    size_of = {row["tier"]: row["structures"] for row in data["index"]}
    for row in data["latency"]:
        p, s = row["process_ms"], row.get("search_ms")
        rows.append([size_of[row["tier"]], row["threads"], row["tool"], ms(p["p50"]), ms(p["p95"]), ms(p["min"]), ms(p["max"]),
                     ms(s["p50"]) if s else "-", ms(s["p95"]) if s else "-"])
    out += table(["structures", "threads", "tool", "process p50 ms", "process p95 ms", "fastest query", "slowest query",
                  "search p50 ms", "search p95 ms"], rows)
    foot = data["footprint"]
    out += ["", "Binaries and source:", ""]
    rows = []
    for name in ("3dgrep", "folddisco", "foldseek"):
        b = foot["binaries"][name]
        s = foot["source"].get(name, {})
        size = f"{b['bytes'] / MIB:.2f} MiB"
        if b.get("arm64_bytes"):
            size += f" universal, arm64 slice {b['arm64_bytes'] / MIB:.2f} MiB"
        if name == "3dgrep":
            source = (f"{s['lines']:,} lines of Blood in {s['files']} files, plus {s['test_lines']:,} lines of tests "
                      f"in {s['test_files']} files")
            deps = s["dependencies"]
        elif name == "folddisco" and s:
            source = f"{s['lines']:,} lines of Rust in {s['files']} files under `src/` ({s['all_rust']['lines']:,} in the repository)"
            deps = (f"{len(s.get('direct_dependencies', []))} direct crates, {s.get('crates_in_lock', '?')} in `Cargo.lock`")
        elif name == "foldseek" and s:
            source = (f"{s['lines']:,} lines of C/C++ in {s['files']} files under `src/`, plus "
                      f"{s['vendored']['lines']:,} lines in {s['vendored']['files']} files of bundled libraries under `lib/`")
            deps = "bundled (MMseqs2 and others under `lib/`)"
        else:
            source, deps = "source not downloaded (`fetch_tier2.py --sources`)", "-"
        rows.append([name, size, len(b["libraries"]), source, deps])
    out += table(["tool", "binary", "dynamic libraries linked (arm64)", "source", "dependencies"], rows)
    return out


def mean_of(cells, pick):
    return statistics.fmean(pick(cell) for cell in cells) if cells else 0.0


def ablation_tables(data, exp2_data):
    out = []
    families = list(data["families"].values())
    splits = [("development", [c for c in families if c["split"] == "development"]),
              ("held out", [c for c in families if c["split"] == "held out"]),
              ("all twelve", families)]
    arms = [(key, label) for key, label, _, _ in ABLATION_ARMS]
    out += ["Sensitivity up to the first false positive per family, with (members found / members, + false "
            "positives). The two Folddisco columns are those of experiment 2, for comparison.", ""]
    rows = []
    for cell in families:
        fd = exp2_data[cell["family"]]["methods"]
        rows.append([cell["title"], cell["split"], cell["residues"]] +
                    [f"{cell['arms'][k]['roc1']:.2f} ({cell['arms'][k]['tp']}/{cell['positives']}, +{cell['arms'][k]['fp']})"
                     for k, _ in arms] +
                    [f"{fd[k]['roc1']:.2f} ({fd[k]['tp']}/{cell['positives']}, +{fd[k]['fp']})" for k in ("fd", "fd_conf")])
    for name, cells in splits:
        rows.append([f"**mean, {name}**", "", ""] +
                    [f"**{mean_of(cells, lambda c: c['arms'][k]['roc1']):.3f}**" for k, _ in arms] +
                    [f"**{mean_of(cells, lambda c: exp2_data[c['family']]['methods'][k]['roc1']):.3f}**"
                     for k in ("fd", "fd_conf")])
    out += table(["family", "split", "query residues"] + ["3dgrep " + label for _, label in arms] +
                 [LABEL["fd"], LABEL["fd_conf"]], rows)
    out += ["", "The same runs by split: mean sensitivity up to the 1st FP, mean average precision and mean F1 "
            "over the families of the split, and members found and false positives summed over them.", ""]
    rows = []
    for key, label in arms:
        cells_out = ["3dgrep " + label]
        for _, cells in splits[:2]:
            cells_out += [f"{mean_of(cells, lambda c: c['arms'][key]['roc1']):.3f}",
                          f"{mean_of(cells, lambda c: c['arms'][key]['average_precision']):.3f}",
                          f"{mean_of(cells, lambda c: c['arms'][key]['f1']):.3f}",
                          f"{sum(c['arms'][key]['tp'] for c in cells)}/{sum(c['positives'] for c in cells)}",
                          sum(c["arms"][key]["fp"] for c in cells)]
        rows.append(cells_out)
    for key in ("fd", "fd_conf"):
        cells_out = [LABEL[key]]
        for _, cells in splits[:2]:
            methods = [exp2_data[c["family"]]["methods"][key] for c in cells]
            cells_out += [f"{statistics.fmean(m['roc1'] for m in methods):.3f}",
                          f"{statistics.fmean(m['average_precision'] for m in methods):.3f}",
                          f"{statistics.fmean(m['f1'] for m in methods):.3f}",
                          f"{sum(m['tp'] for m in methods)}/{sum(m['positives'] for m in methods)}",
                          sum(m["fp"] for m in methods)]
        rows.append(cells_out)
    head = []
    for name, _ in splits[:2]:
        head += [f"{name}: sensitivity up to the 1st FP", f"{name}: average precision", f"{name}: F1",
                 f"{name}: members found", f"{name}: false positives"]
    out += table(["setting"] + head, rows)
    out += ["", "What each term of the score does. The hits of the RMSD-ordered run at each coverage, put in "
            "the order of the score (A) and of the score with a term taken out (B, C, D): mean sensitivity up "
            "to the 1st FP / mean average precision.", ""]
    rows = []
    for coverage, base in (("1.0", "full_rmsd"), ("0.75", "c75_rmsd"), ("0.6", "c60_rmsd")):
        orders = [("residues matched, then RMSD (the default order)", lambda c: c["arms"][base])]
        orders += [(f"{name}: {label}", (lambda c, name=name: c["parts"][coverage][name])) for name, label, _ in SCORE_PARTS]
        for label, pick in orders:
            rows.append([coverage, label] +
                        [f"{mean_of(cells, lambda c: pick(c)['roc1']):.3f} / "
                         f"{mean_of(cells, lambda c: pick(c)['average_precision']):.3f}" for _, cells in splits])
    out += table(["`--coverage`", "order of the hits"] + [name for name, _ in splits], rows)
    out += ["", "The queries of experiment 1 in both orders (structure level). These queries are not part of "
            "the split: the triad on Tier 2 is the case that prompted the score.", ""]
    rows = []
    for name, cell in data["exp1"].items():
        tier, query = name.split(":")
        for key, label, _ in ABLATION_EXP1:
            m = cell["arms"][key]
            groups = m.get("groups", {})
            clans = "-"
            if "PA clan" in groups:
                clans = f"{groups['PA clan'][0]}/{groups['PA clan'][1]}, {groups['SB clan'][0]}/{groups['SB clan'][1]}"
            rows.append([f"Tier {tier[1:]}", query, label, f"{m['tp']}/{m['positives']}", m["fp"], clans,
                         f"{m['roc1']:.2f} ({m['tp_before_first_fp']}/{m['positives']})",
                         f"{m['average_precision']:.3f}", first_fp_text(m)])
    out += table(["corpus", "query", "3dgrep setting", "positives found", "false positives",
                  "PA clan, SB clan found", "sensitivity up to the 1st FP", "average precision",
                  "first false positive"], rows)
    return out


def command_table(data):
    rows = []
    cell = data["exp1"]["t2:serine_triad"]
    for key, _, label, _ in METHODS:
        rows.append([label, "`" + cell["methods"][key]["command"] + "`"])
    return table(["method", "command line of the triad query on Tier 2"], rows)


def write_report(data, corpus):
    env = data["environment"]
    m = corpus.manifest
    lines = ["# 3dgrep against Folddisco and Foldseek", "",
             "Tables written by `python3 -I bench/run_folddisco_comparison.py`; the summary and the analysis are "
             "written by hand and kept by the script. Raw numbers: `bench/comparison.json` (not tracked).", "",
             kept("summary"), "",
             "## 1. What was run", "",
             f"- date {env['date']}; {env['machine']}, {env['cpus']} logical CPUs; Python {env['python']}",
             f"- **3dgrep** {env['versions']['3dgrep']} (Blood, release build of this repository; {env['versions']['blood']})",
             f"- **Folddisco** `{env['versions']['folddisco']}` (official macOS universal binary, `bench/bin/folddisco/`)",
             f"- **Foldseek** `{env['versions']['foldseek']}` (official macOS universal binary, `bench/bin/foldseek/`)",
             f"- **Tier 1**: the {m['tiers']['1']} structures of `bench/manifest.json`. **Tier 2**: those plus "
             f"{m['tiers']['2'] - m['tiers']['1']} more, {m['tiers']['2']} in all, pinned by SHA-256 in "
             "`bench/mcsa_manifest.json`: " + ", ".join(f"{k} {v}" for k, v in m["sets"].items()) + ".",
             "- All three tools read the same flat folder of mmCIF files (hard links, `bench/index/flat_t1/`, "
             f"`flat_t2/`). Accuracy runs use {THREADS} threads.",
             "", "Index commands (Tier 2, 12 threads):", ""]
    for row in data["exp4"]["index"]:
        if row["tier"] == 2 and row["threads"] == 12:
            lines.append(f"    {row['command']}")
    lines += ["", "Query commands:", ""]
    lines += command_table(data)
    lines += ["", "3dgrep is always given `--max-hits 1000000` so that its default cap of 50 printed hits does not "
              "cut a list; nothing else is changed from its defaults except where a row says so. "
              "`Folddisco -d 0.5 -a 5` is the setting of the Folddisco paper's benchmark; in this build those are "
              "also the defaults, and the two rows gave "
              + ("the same matches in the same order for every query of experiments 1 and 2."
                 if all(c["same_output"] for c in list(data["exp1"].values()) + list(data["exp2"].values()))
                 else "different output for at least one query (both are shown).") +
              " Foldseek searches with the whole query structure, since it has no notion of a motif; a hit list is "
              "put in bit-score order and the chains of one entry are merged.",
              "", "### How a result is judged", "",
              "- **Truth is annotation.** Family membership is the Pfam accession RCSB gives a structure (CATH for "
              "the two serine-protease clans of Tier 1); the catalytic residues of each family's query come from "
              "M-CSA; kinase states come from KLIFS. No search tool had a say, and the families, the reference "
              "structures and the query residues were fixed before any of the three tools was run on them.",
              "- **Structure level** (all tables unless they say otherwise): the first match of a structure in "
              "the tool's own order stands for the structure. That is `folddisco query --per-structure`, 3dgrep's "
              "hit list with later hits of the same file dropped, and Foldseek's list with chains merged.",
              "- A structure outside the positives with a match is a **false positive**. That includes the "
              "α/β-hydrolase controls: a match on a control is a false positive unless it is exactly on that "
              "structure's own hydrogen-bonded catalytic triad (then it is neutral; this never happens here). "
              "Where the triad of a positive structure is known, a match beside it is a false positive too.",
              "- **Sensitivity up to the 1st FP** (ROC1): the share of the positives ranked ahead of the first "
              "false positive. A method that reports no false positive at all gets its recall.",
              "- 3dgrep orders hits by residues matched and then by CA+CB RMSD (`--sort rmsd`, the default: with "
              "every residue matched, as in all runs outside section 6, that is RMSD order); Folddisco by its `structure_score` (matched residues squared, "
              "times the square root of the length-penalised IDF, over 1 + RMSD); Foldseek by bit score.",
              "- Each query's own structure is in the corpus and counts as one of its positives, for every tool.",
              ""]
    lines += ["## 2. Experiment 1: discrete and partial motifs (Folddisco Fig. 1d)", ""]
    for tier in (1, 2):
        cell = data["exp1"][f"t{tier}:serine_triad"]
        q = cell["query"]
        lines += [f"### Serine peptidase triad, Tier {tier} ({len(corpus.tier_ids[tier])} structures)", "",
                  f"`{q['structure']}` `{q['residues']}`. Positives: {cell['positives']} structures of the PA clan "
                  "(trypsin fold, homologous to the query) and the SB clan (subtilisin fold: the same triad "
                  f"arrived at independently). Controls: {len(cell['controls'])} α/β hydrolases.", ""]
        lines += triad_tables(cell, tier)
        lines.append("")
    for name, title in (("zinc_finger_4", "Cys2His2 zinc finger, four residues"),
                        ("zinc_finger_3", "Cys2His2 zinc finger, three of the four residues (partial motif)")):
        for tier in (1, 2):
            cell = data["exp1"][f"t{tier}:{name}"]
            q = cell["query"]
            lines += [f"### {title}, Tier {tier}", "",
                      f"`{q['structure']}` `{q['residues']}`. Positives: {cell['positives']} zinc-finger structures.", ""]
            lines += finger_tables(cell)
            lines += ["", "Matches by the order of the matched residues along the chain (the query's residues are "
                      "in rising order):", ""]
            lines += order_table(cell)
            lines.append("")
    lines += ["## 3. Experiment 2: twelve M-CSA catalytic sites (Folddisco Fig. 1g)", "",
              f"Tier 2 ({len(corpus.tier_ids[2])} structures). Each query is the catalytic site of the M-CSA "
              "reference structure of one family; the positives are the structures carrying that family's Pfam "
              "accession. For the trypsin and subtilisin queries the other clan is neutral (the same triad in "
              "another fold is neither asked for nor wrong).", ""]
    lines += exp2_tables(data["exp2"])
    lines += ["", "## 4. Experiment 3: conformational states and a held-out pocket (Folddisco Fig. 2b)", ""]
    states = data["exp3"]["states"]
    lines += [f"Kinases in Tier 2 by KLIFS state: {len(states['in'])} DFG-in ({', '.join(states['in'])}), "
              f"{len(states['out'])} DFG-out ({', '.join(states['out'])}), {len(states['other'])} without a state "
              f"({', '.join(states['other'])}). The motif is the β3 lysine, the αC glutamate and Asp-Phe-Gly.", ""]
    lines += exp3_tables(data["exp3"])
    lines += ["", "## 5. Experiment 4: systems and scaling (Folddisco Fig. 1h)", ""]
    lines += exp4_tables(data["exp4"])
    ab = data["ablation"]
    lines += ["", "## 6. Ablation: the specificity score and partial matches (3dgrep only)", "",
              "Every 3dgrep hit carries a `score`, and `--sort score` orders the hits by it instead of by "
              "residues matched and then RMSD:", "",
              "    idf(hit)   = sum over the query triplets the hit matched of ln((N + 1) / (df + 1))",
              "    score(hit) = idf(hit) / (sqrt(L) * (1 + rmsd))", "",
              "N is the number of structures in the index, df the number of structures in which the index "
              "holds a triplet of the same residue types and distances as that query triplet, L the number of "
              "residues the hit's structure has in the index, rmsd the CA+CB RMSD of the hit. The score never "
              "decides which alignments are reported, only their order. `--coverage F` reports alignments that "
              "leave out query residues (at least F of them matched, never fewer than three).", "",
              "The twelve families were split in two by a rule that knows no result (the six names with the "
              "smallest SHA-256 are the development half): **development** " + ", ".join(ab["development"]) +
              "; **held out** " + ", ".join(ab["held_out"]) + ". Settings were looked at on the development "
              "half only; the held-out half was run with the settings below once they were fixed.", ""]
    lines += ablation_tables(ab, data["exp2"])
    lines += ["", kept("analysis"), "",
              "## Reproducing this", "",
              "    python3 -I bench/fetch_benchmark.py           # Tier 1",
              "    python3 -I bench/fetch_tier2.py               # Tier 2, from bench/mcsa_manifest.json",
              "    python3 -I bench/fetch_tier2.py --sources     # Folddisco and Foldseek source, for the line counts",
              "    blood build --release -o 3dgrep",
              "    python3 -I bench/run_folddisco_comparison.py",
              "",
              "Folddisco and Foldseek are the official macOS builds, unpacked under `bench/bin/` (not tracked):",
              "`https://mmseqs.com/folddisco/folddisco-macos-universal.tar.gz` and "
              "`https://mmseqs.com/foldseek/foldseek-osx-universal.tar.gz`.", ""]
    with open(REPORT, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


# ── main ─────────────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="exp1,exp2,exp3,exp4,ablation,report",
                        help="comma-separated: exp1, exp2, exp3, exp4, ablation, report (default: all)")
    args = parser.parse_args()
    wanted = set(args.only.split(","))

    def log(message):
        print(message, flush=True)

    for path in (GREP3D, FOLDDISCO, FOLDSEEK, MANIFEST):
        if not os.path.exists(path):
            sys.exit("missing: " + os.path.relpath(path, ROOT))
    with open(MANIFEST, "r", encoding="utf-8") as handle:
        corpus = Corpus(json.load(handle))
    missing = [sid for sid, path in corpus.path.items() if not os.path.exists(path)]
    if missing:
        sys.exit(f"{len(missing)} structure files are missing: run `python3 -I bench/fetch_tier2.py` first")
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(os.path.join(HERE, "tmp"), exist_ok=True)
    data = {}
    if os.path.exists(RAW):
        with open(RAW, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    blood = B.find_blood()
    data["environment"] = {
        "date": time.strftime("%Y-%m-%d"), "machine": B.machine_text(), "cpus": os.cpu_count(),
        "python": platform.python_version(),
        "versions": {"3dgrep": B.tool_version([GREP3D, "--version"]),
                     "blood": B.tool_version([blood, "--version"]) if blood else "blood version not read",
                     "folddisco": B.tool_version([FOLDDISCO, "version"]),
                     "foldseek": B.tool_version([FOLDSEEK, "version"])},
    }
    for name, function in (("exp1", exp1), ("exp2", exp2), ("exp3", exp3), ("exp4", exp4), ("ablation", ablation)):
        if name in wanted:
            log(f"{name} ...")
            started = time.time()
            data[name] = function(corpus, log)
            log(f"{name} done in {time.time() - started:.0f} s")
            with open(RAW + ".part", "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=1, default=sorted)
            os.replace(RAW + ".part", RAW)
    if "report" in wanted:
        absent = [name for name in ("exp1", "exp2", "exp3", "exp4", "ablation") if name not in data]
        if absent:
            sys.exit("no results yet for: " + ", ".join(absent))
        write_report(data, corpus)
        log(f"wrote {os.path.relpath(REPORT, ROOT)}")


if __name__ == "__main__":
    main()
