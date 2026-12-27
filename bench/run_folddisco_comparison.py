#!/usr/bin/env python3
"""Head-to-head of 3dgrep (Blood), Folddisco (Rust) and Foldseek (C++) on the corpus of
bench/mcsa_manifest.json. Writes bench/FOLDDISCO_COMPARISON.md.

    python3 -I bench/fetch_tier2.py                    # once: the 1,000-structure corpus
    python3 -I bench/run_folddisco_comparison.py       # everything
    python3 -I bench/run_folddisco_comparison.py --only exp2,report

Four experiments, after Kim et al., "Folddisco" (the figure each one follows is named in the
report):

    tune   3dgrep's tip weight and miss penalty, tried on development data only (Tier 1 and
           the six development families); run before anything else, and the values it led to
           are the defaults compiled into ./3dgrep
    exp1   a three-residue catalytic triad and a four- and three-residue zinc finger, on the
           256-structure corpus (Tier 1) and the 1,000-structure one (Tier 2)
    probe  Folddisco's distance and angle tolerances on the triad query of exp1 (Tier 1), and
           the hash features of the triad in both clans
    exp2   twelve catalytic sites from M-CSA, each searched in Tier 2
    exp3   the DFG-out and DFG-in kinase switch motifs, and a ligand pocket of a family the
           pocket defaults were never tuned on
    exp4   index time, memory and size, query latency, binary size and source size
    ablation   3dgrep alone: CA+CB against CA+CB+tip, and every residue against calibrated and
           fixed partial matches, on the twelve families split into a development half and a
           held-out half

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
# The release binary of the previous milestone (index format 3DGIDX03), kept to time the old
# index and search beside the new ones in the same session. Optional.
GREP3D_M8 = os.path.join(HERE, "bin", "3dgrep_m8")
FOLDDISCO = os.path.join(HERE, "bin", "folddisco", "bin", "folddisco")
FOLDSEEK = os.path.join(HERE, "bin", "foldseek", "bin", "foldseek")

THREADS = 12
THREAD_SETTINGS = [1, 12]
INDEX_REPEATS = 3
WARM_RUNS = 5
RSS_UNIT = 1 if sys.platform == "darwin" else 1024
MIB = 1024.0 * 1024.0

# (key, tool, what it is, extra arguments). `{n}` is the number of query residues.
CACB = ["--atoms", "cacb", "--partial", "strict"]
FUNC = ["--atoms", "func", "--partial", "strict"]
AUTO = ["--atoms", "func", "--partial", "auto"]
METHODS = [
    ("g_cacb", "3dgrep", "3dgrep `--atoms cacb`, every residue (the previous method)", CACB),
    ("g_func", "3dgrep", "3dgrep `--atoms func`, every residue (the default)", FUNC),
    ("g_auto", "3dgrep", "3dgrep `--atoms func --partial auto`", AUTO),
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
            "3dgrep_m8": os.path.join(WORK, "m8", f"t{tier}_{threads}.3dg"),
            "3dgrep_m8_groups": os.path.join(WORK, "m8", f"t{tier}_{threads}_groups.3dg"),
            "3dgrep_groups": os.path.join(base, "grep3d_groups.3dg"),
            "folddisco": os.path.join(base, "folddisco", "index"),
            "foldseek": os.path.join(base, "foldseek", "db")}


def folder_bytes(folder):
    return sum(os.path.getsize(os.path.join(folder, name)) for name in os.listdir(folder))


def build(tool, flat, out, threads):
    """Builds one index from scratch and measures it."""
    if tool.startswith("3dgrep"):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if os.path.exists(out):
            os.remove(out)
        env = {"BLOOD_THREADS": str(threads)}
        binary = GREP3D_M8 if tool.startswith("3dgrep_m8") else GREP3D
        cmd = [binary, "index", flat, "--out", out] + (["--groups"] if tool.endswith("_groups") else [])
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
            "summary": B.first_line(done["stdout"]) if tool.startswith("3dgrep") else "",
            "parts": index_parts(done["stdout"]) if tool.startswith("3dgrep") else {}}


INDEX_PARTS = [
    ("keys", re.compile(r"(\d+) distinct keys")), ("postings", re.compile(r"(\d+) postings")),
    ("triplets", re.compile(r"(\d+) triplets")), ("residues", re.compile(r"(\d+) residues")),
    ("residue_table_mib", re.compile(r"residue table ([\d.]+) MiB")),
    ("directory_mib", re.compile(r"key directory ([\d.]+) MiB")),
    ("postings_mib", re.compile(r"postings ([\d.]+) MiB")),
    ("hash_ms", re.compile(r"parse and hash ([\d.]+) ms")), ("shard_ms", re.compile(r"encode shards ([\d.]+) ms")),
    ("write_ms", re.compile(r"write ([\d.]+) ms")),
]


def index_parts(text):
    """What `3dgrep index` says about what it wrote: counts, section sizes, time per phase."""
    out = {}
    for name, pattern in INDEX_PARTS:
        found = pattern.search(text)
        if found:
            out[name] = float(found.group(1))
    return out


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


def grep3d_query(index, structure, residues=None, ligand=None, extra=(), threads=THREADS, binary=GREP3D):
    cmd = [binary, "query", index, "--structure", structure]
    cmd += ["--ligand", ligand] if ligand else ["--residues", residues]
    cmd += list(extra) + ["--max-hits", "1000000", "--json"]
    env = {"BLOOD_THREADS": str(threads)}
    done = run(cmd, env)
    out = {"command": shown(cmd, env), "code": done["code"], "wall_s": done["wall_s"],
           "peak_rss": done["peak_rss"], "matches": []}
    if done["code"] not in (0, 1):
        out["error"] = B.first_line(done["stderr"])
        return out
    report = json.loads(done["stdout"])
    out["elapsed_ms"] = report["elapsed_ms"]
    out["truncated"] = bool(report.get("truncated", False))
    out["query_residues"] = report["residues"]
    position = {label: i for i, label in enumerate(report["residues"])}
    for hit in report["hits"]:
        residues_hit = [None] * len(report["residues"])
        for pair in hit["pairs"]:
            chain, number = selector_parts(pair["hit"])
            residues_hit[position[pair["query"]]] = f"{chain}:{number}"
        out["matches"].append({"id": B.structure_of(hit), "residues": residues_hit, "rmsd": hit["rmsd"],
                               "cacb_rmsd": hit.get("cacb_rmsd", hit["rmsd"]),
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
    out = {"command": shown(cmd), "code": done["code"], "wall_s": done["wall_s"],
           "peak_rss": done["peak_rss"], "matches": []}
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
           "code": done["code"], "wall_s": done["wall_s"], "peak_rss": done["peak_rss"], "matches": []}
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


# ── Folddisco's tolerances on the triad query ────────────────────────────────────────────────

# (key, what it is, extra arguments). `-d` and `-a` widen how far a distance or an angle of a
# residue pair may be from the query's; `--expand-radius` is how many of a pair's features may
# sit in a neighbouring bin at once (1 by default).
PROBE_SETTINGS = [
    ("default", "default (`-d 0.5 -a 5`)", []),
    ("d15", "`-d 1.5 -a 5` (wide distance)", ["-d", "1.5", "-a", "5"]),
    ("d15_r7", "`-d 1.5 -a 5 --expand-radius 7` (wide distance, every feature may move at once)",
     ["-d", "1.5", "-a", "5", "--expand-radius", "7"]),
    ("a180", "`-d 0.5 -a 180` (angles unconstrained)", ["-d", "0.5", "-a", "180"]),
    ("d15_a180", "`-d 1.5 -a 180` (wide distance, angles unconstrained)", ["-d", "1.5", "-a", "180"]),
    ("d15_a180_r2", "`-d 1.5 -a 180 --expand-radius 2`", ["-d", "1.5", "-a", "180", "--expand-radius", "2"]),
    ("a180_r5", "`-d 0.5 -a 180 --expand-radius 5`", ["-d", "0.5", "-a", "180", "--expand-radius", "5"]),
    ("d15_a180_r7", "`-d 1.5 -a 180 --expand-radius 7`", ["-d", "1.5", "-a", "180", "--expand-radius", "7"]),
]
PROBE_REFERENCE = [("g_cacb", CACB), ("g_func", FUNC)]
# The five geometric features of Folddisco's default hash of a residue pair (1, 2), as its source
# computes them (`get_pdb_tr_feature`), and the three pairs of a triad.
FD_FEATURES = ["CA-CA distance", "CB-CB distance", "angle between CA1→CB1 and CA2→CB2",
               "torsion N1-CA1-CB1-CB2", "torsion CB1-CB2-CA2-N2"]
FD_PAIRS = [("his", "acid"), ("his", "ser"), ("acid", "ser")]


def unit(v):
    size = math.sqrt(B.dot(v, v))
    return [x / size for x in v]


def torsion(a, b, c, d):
    """Folddisco's `calc_torsion_radian`."""
    v1, v2, v3 = B.minus(b, a), B.minus(c, b), B.minus(d, c)
    r, s = unit(B.cross(v1, v2)), unit(B.cross(v2, v3))
    t = unit(B.cross(r, unit(v2)))
    return -math.atan2(B.dot(s, t), B.dot(r, s))


def fd_features(a, b):
    """The values of FD_FEATURES for residues `a` and `b` ({atom name: xyz}); angles in radians."""
    u, v = unit(B.minus(a["CB"], a["CA"])), unit(B.minus(b["CB"], b["CA"]))
    return [B.distance(a["CA"], b["CA"]), B.distance(a["CB"], b["CB"]),
            math.acos(max(-1.0, min(1.0, B.dot(u, v)))),
            torsion(a["N"], a["CA"], a["CB"], b["CB"]), torsion(a["CB"], b["CB"], b["CA"], b["N"])]


def fd_bins(features):
    """The bins Folddisco's default hash puts those values in: a distance in the nearest of 16
    steps of 1.2 Å from 2 Å, an angle as its sine and its cosine, each in the nearest of 4 steps
    of 2/3 from -1."""
    def step(value):
        return max(0, int((value - 2.0) / (18.0 / 15.0) + 0.5))

    def part(value):
        return max(0, int((value + 1.0) / (2.0 / 3.0) + 0.5))

    return [step(features[0]), step(features[1])] + [(part(math.sin(t)), part(math.cos(t))) for t in features[2:]]


def typical(values, angle):
    """The median of distances; the circular mean of angles, in degrees."""
    if not angle:
        return statistics.median(values)
    return math.degrees(math.atan2(statistics.fmean(math.sin(v) for v in values),
                                   statistics.fmean(math.cos(v) for v in values)))


def probe_features(corpus, query, groups):
    """Folddisco's pair features of the catalytic triad of the query and of every triad
    bench/run_benchmark.py finds in the two clans, and how often each lands in the query's bin."""
    def triad_features(residues):
        if not all(name in atoms for atoms in residues.values() for name in ("N", "CA", "CB")):
            return None
        return [fd_features(residues[first], residues[second]) for first, second in FD_PAIRS]

    atoms = B.read_atoms(corpus.path[query["structure"]])
    place = {(key[0], key[1]): value for key, value in atoms.items()}
    his, acid, ser = [place[tuple(selector.split(":"))] for selector in query["residues"].split(",")]
    wanted = triad_features({"his": his, "acid": acid, "ser": ser})
    wanted_bins = [fd_bins(features) for features in wanted]
    out = {"pairs": [f"{a}-{b}" for a, b in FD_PAIRS], "features": FD_FEATURES,
           "query": {"values": wanted, "bins": wanted_bins}, "clans": {}}
    for clan, members in groups.items():
        triads = []
        for sid in sorted(members):
            residues = B.read_atoms(corpus.path[sid])
            for triad in B.catalytic_triads(residues).values():
                features = triad_features({name: residues[triad[name]] for name in ("his", "acid", "ser")})
                if features is not None:
                    triads.append((sid, features))
        cell = {"triads": len(triads), "structures": len({sid for sid, _ in triads}), "typical": [], "same_bin": [],
                "same_hash": [], "pairs_same": []}
        for pair in range(len(FD_PAIRS)):
            bins = [fd_bins(features[pair]) for _, features in triads]
            cell["typical"].append([typical([features[pair][f] for _, features in triads], f >= 2)
                                    for f in range(len(FD_FEATURES))])
            cell["same_bin"].append([sum(1 for b in bins if b[f] == wanted_bins[pair][f]) for f in range(len(FD_FEATURES))])
            cell["same_hash"].append(sum(1 for b in bins if b == wanted_bins[pair]))
        for _, features in triads:
            cell["pairs_same"].append(sum(1 for pair in range(len(FD_PAIRS)) if fd_bins(features[pair]) == wanted_bins[pair]))
        out["clans"][clan] = cell
    return out


def probe(corpus, log):
    """The triad query of experiment 1 on Tier 1 under Folddisco's tolerance options: does a
    wider distance tolerance, or an unconstrained angle tolerance, bring back the subtilisin
    clan, and what does it cost."""
    paths = ensure_indexes(corpus, 1, log)
    known = corpus.tier_ids[1]
    query = EXP1_QUERIES[0]
    selectors = query["residues"].split(",")
    truth, groups = exp1_truth(corpus, 1, query, exp1_sites(corpus))
    structure = corpus.path[query["structure"]]
    out = {"query": query, "positives": len(truth["positives"]), "warm": WARM_RUNS, "settings": {}, "reference": {}}

    def measured(call):
        results = [call() for _ in range(WARM_RUNS + 1)]
        scored = score(results[-1], truth, known, groups)
        cell = slim(scored)
        seen = {match["id"] for match in results[-1]["matches"]}
        cell.update({"rows": len(seen & known), "wall_ms": statistics.median(r["wall_s"] for r in results[1:]) * 1000.0,
                     "sb_found": sorted(set(scored["found"]) & groups["SB clan"]),
                     "sb_reported": sorted(seen & groups["SB clan"]),
                     "has_1cse": "1CSE" in scored["found"]})
        if "elapsed_ms" in results[-1]:
            cell["search_ms"] = statistics.median(r["elapsed_ms"] for r in results[1:])
        return cell

    for key, _, extra in PROBE_SETTINGS:
        cell = measured(lambda: folddisco_query(paths["folddisco"], structure, folddisco_residues(selectors), extra))
        out["settings"][key] = cell
        log(f"  folddisco [{key}]: PA {cell['groups']['PA clan'][0]}/{cell['groups']['PA clan'][1]}, SB "
            f"{cell['groups']['SB clan'][0]}/{cell['groups']['SB clan'][1]}, 1CSE {'yes' if cell['has_1cse'] else 'no'}, "
            f"{cell['fp']} false, ROC1 {cell['roc1']:.2f}, {cell['rows']} structures, {cell['wall_ms']:.0f} ms"
            + (f"  ERROR {cell['error']}" if cell["error"] else ""))
    for key, extra in PROBE_REFERENCE:
        cell = measured(lambda: grep3d_query(paths["3dgrep"], structure, residues=query["residues"], extra=extra))
        out["reference"][key] = cell
        log(f"  3dgrep [{key}]: SB {cell['groups']['SB clan'][0]}/{cell['groups']['SB clan'][1]}, {cell['fp']} false, "
            f"{cell['wall_ms']:.0f} ms")
    out["features"] = probe_features(corpus, query, groups)
    for clan, cell in out["features"]["clans"].items():
        log(f"  features, {clan}: {cell['triads']} triads; pairs with the query's whole hash, per pair: {cell['same_hash']}")
    return out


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

EXP3_METHODS = METHODS[:3] + [
    ("g30_cacb", "3dgrep", "3dgrep `--atoms cacb --max-rmsd 3.0` (every candidate, to see the RMSD of both states)",
     CACB + ["--max-rmsd", "3.0"]),
    ("g30", "3dgrep", "3dgrep `--atoms func --max-rmsd 3.0` (the same, with tips)", FUNC + ["--max-rmsd", "3.0"]),
    ("g_c75", "3dgrep", "3dgrep `--atoms func --coverage 0.75` (one of the five residues may be left out)",
     ["--atoms", "func", "--coverage", "0.75"]),
    ("fd", "folddisco", "Folddisco, default", []),
    ("fd_conf", "folddisco", "Folddisco `--confident`", ["--confident"]),
    ("fd_sens", "folddisco", "Folddisco `--sensitive --max-node N`", ["--sensitive", "--max-node", "{n}"]),
    ("fs", "foldseek", "Foldseek, default (3Di+AA)", []),
]
LABEL.update({key: label for key, _, label, _ in EXP3_METHODS})
LABEL.update({
    "g_pocket_cacb": "3dgrep `--ligand --atoms cacb` (exact types, coverage 0.3)",
    "g_pocket": "3dgrep `--ligand`, default (`--atoms func`, exact types, coverage 0.3)",
    "g_pocket_group_cacb": "3dgrep `--ligand --group --atoms cacb` (coverage 0.3)",
    "g_pocket_group": "3dgrep `--ligand --group` (`--atoms func`, coverage 0.3)",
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
    runs = [("g_pocket_cacb", paths["3dgrep"], ["--atoms", "cacb"]), ("g_pocket", paths["3dgrep"], []),
            ("g_pocket_group_cacb", paths["3dgrep_groups"], ["--group", "--atoms", "cacb"]),
            ("g_pocket_group", paths["3dgrep_groups"], ["--group"])]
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


# ── ablation: functional tips and partial matches ────────────────────────────────────────────

# (key, what it is, extra arguments)
ABLATION_ARMS = [
    ("cacb_strict", "`--atoms cacb`, every residue (the previous method)", CACB),
    ("func_strict", "`--atoms func`, every residue (the default)", FUNC),
    ("cacb_auto", "`--atoms cacb --partial auto`", ["--atoms", "cacb", "--partial", "auto"]),
    ("func_auto", "`--atoms func --partial auto` (the full method)", AUTO),
    ("cacb_c75", "`--atoms cacb --coverage 0.75`", ["--atoms", "cacb", "--coverage", "0.75"]),
    ("func_c75", "`--atoms func --coverage 0.75`", ["--atoms", "func", "--coverage", "0.75"]),
    ("func_auto_score", "`--atoms func --partial auto --sort score`", AUTO + ["--sort", "score"]),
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


def partial_counts(result, scored, n):
    """How many of the structures found, and of the false positives, are there through a match
    that leaves a query residue out."""
    first = {}
    for match in result["matches"]:
        first.setdefault(match["id"], match)
    return {"found": sum(1 for sid in scored["found"] if first[sid]["matched"] < n),
            "false": sum(1 for wrong in scored["wrong"] if first[wrong["id"]]["matched"] < n)}


def ablation(corpus, log):
    """Every arm of ABLATION_ARMS on the twelve family queries against Tier 2."""
    families = corpus.manifest["families"]
    development = development_families([f["name"] for f in families])
    out = {"development": sorted(development),
           "held_out": sorted(f["name"] for f in families if f["name"] not in development),
           "families": {}}
    paths = ensure_indexes(corpus, 2, log)
    known = corpus.tier_ids[2]
    for family in families:
        truth = family_truth(corpus, family)
        n = len(family["query"].split(","))
        cell = {"family": family["name"], "title": family["title"], "positives": len(truth["positives"]),
                "residues": n, "split": "development" if family["name"] in development else "held out", "arms": {}}
        for key, _, extra in ABLATION_ARMS:
            result = grep3d_query(paths["3dgrep"], corpus.path[family["reference"]], residues=family["query"], extra=extra)
            scored = score(result, truth, known)
            cell["arms"][key] = slim(scored)
            cell["arms"][key]["partial"] = partial_counts(result, scored, n)
        out["families"][family["name"]] = cell
        log(f"  {family['name']} ({cell['split']}): " + ", ".join(
            f"{key} {m['tp']}/{m['positives']}+{m['fp']} roc1 {m['roc1']:.2f}" for key, m in cell["arms"].items()))
    return out


# ── parameter selection, on development data only ────────────────────────────────────────────

# The tip's share of a residue pair's weight (`--tip-weight`; 0 is CA+CB alone) and the cost of
# a missing residue in Å (`--miss-penalty`), as they are tried.
TIP_WEIGHTS = ["0", "0.2", "0.3333", "0.5", "0.6667"]
MISS_PENALTIES = ["0.25", "0.35", "0.5"]


def tune_arms():
    """(key, tip weight, matching, extra arguments) of every setting tried."""
    arms = []
    for weight in TIP_WEIGHTS:
        atoms = ["--atoms", "cacb"] if weight == "0" else ["--atoms", "func", "--tip-weight", weight]
        arms.append((f"w{weight}:strict", weight, "strict", atoms + ["--partial", "strict"]))
        for cost in MISS_PENALTIES:
            arms.append((f"w{weight}:auto{cost}", weight, f"auto, miss penalty {cost} Å",
                         atoms + ["--partial", "auto", "--miss-penalty", cost]))
        arms.append((f"w{weight}:c75", weight, "`--coverage 0.75`", atoms + ["--coverage", "0.75"]))
    return arms


def tune(corpus, log):
    """Every setting of `tune_arms` on the data the settings may be chosen on, and on nothing
    else: the three queries of experiment 1 against Tier 1, and the queries of the six
    development families against Tier 1 plus the members of those six families (no structure
    of a held-out family that is not in Tier 1, no Tier-2 decoy, no DFG-out kinase)."""
    families = corpus.manifest["families"]
    development = development_families([f["name"] for f in families])
    dev_ids = set(corpus.tier_ids[1])
    for name in development:
        dev_ids |= corpus.members(name)
    corpus.tier_ids["dev"] = dev_ids
    out = {"development": sorted(development), "structures": len(dev_ids), "tip_weights": TIP_WEIGHTS,
           "miss_penalties": MISS_PENALTIES, "arms": {}}
    indexes = {}
    for tier in (1, "dev"):
        path = index_paths(tier)["3dgrep"]
        if not os.path.exists(path):
            build("3dgrep", corpus.flat(tier), path, THREADS)
        indexes[tier] = path
    sites = exp1_sites(corpus)
    for key, weight, matching, extra in tune_arms():
        arm = {"tip_weight": weight, "matching": matching, "extra": extra, "families": {}, "exp1": {}}
        for family in families:
            if family["name"] not in development:
                continue
            result = grep3d_query(indexes["dev"], corpus.path[family["reference"]], residues=family["query"], extra=extra)
            arm["families"][family["name"]] = slim(score(result, family_truth(corpus, family), dev_ids))
        for query in EXP1_QUERIES:
            truth, groups = exp1_truth(corpus, 1, query, sites)
            result = grep3d_query(indexes[1], corpus.path[query["structure"]], residues=query["residues"], extra=extra)
            arm["exp1"][query["name"]] = slim(score(result, truth, corpus.tier_ids[1], groups))
        out["arms"][key] = arm
        cells = list(arm["families"].values()) + list(arm["exp1"].values())
        log(f"  {key}: families roc1 {statistics.fmean(c['roc1'] for c in arm['families'].values()):.3f}, "
            f"all nine roc1 {statistics.fmean(c['roc1'] for c in cells):.3f} ap "
            f"{statistics.fmean(c['average_precision'] for c in cells):.3f}, found {sum(c['tp'] for c in cells)}"
            f"/{sum(c['positives'] for c in cells)}, false {sum(c['fp'] for c in cells)}")
    del corpus.tier_ids["dev"]
    return out


# ── experiment 4 ─────────────────────────────────────────────────────────────────────────────

def spread(values):
    return {"p50": statistics.median(values), "p95": B.percentile(values, 0.95), "min": min(values),
            "max": max(values), "mean": statistics.fmean(values)}


def power_state():
    """What the machine runs on while the timings are taken (macOS `pmset`)."""
    out = {"source": "not read", "charge": None, "low_power_mode": None}
    try:
        battery = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=30).stdout
        settings = subprocess.run(["pmset", "-g"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return out
    found = re.search(r"Now drawing from '([^']+)'", battery)
    if found:
        out["source"] = found.group(1)
    found = re.search(r"(\d+)%", battery)
    if found:
        out["charge"] = int(found.group(1))
    found = re.search(r"^\s*(?:powermode|lowpowermode)\s+(\d+)", settings, re.M)
    if found:
        out["low_power_mode"] = found.group(1) == "1"
    return out


INDEX_TOOLS = {"3dgrep": "3dgrep (`3DGIDX04`)", "3dgrep_m8": "3dgrep of the previous milestone (`3DGIDX03`)",
               "folddisco": "Folddisco", "foldseek": "Foldseek (`createdb`)"}
# (key, what it is, the index it reads, extra arguments)
LATENCY_TOOLS = [
    ("3dgrep", "3dgrep, default (`--atoms func`, every residue)", "3dgrep", []),
    ("3dgrep_cacb", "3dgrep `--atoms cacb`", "3dgrep", ["--atoms", "cacb"]),
    ("3dgrep_auto", "3dgrep `--partial auto`", "3dgrep", ["--partial", "auto"]),
    ("3dgrep_m8", "3dgrep of the previous milestone", "3dgrep_m8", []),
    ("folddisco", "Folddisco, default", "folddisco", []),
    ("folddisco_conf", "Folddisco `--confident`", "folddisco", ["--confident"]),
    ("foldseek", "Foldseek, default", "foldseek", []),
]
# (key, what it is, binary, index, extra arguments) of the pocket query
POCKET_TOOLS = [
    ("exact", "3dgrep `--ligand`, default", "new", "3dgrep", []),
    ("exact_cacb", "3dgrep `--ligand --atoms cacb`", "new", "3dgrep", ["--atoms", "cacb"]),
    ("exact_m8", "3dgrep of the previous milestone, `--ligand`", "old", "3dgrep_m8", []),
    ("group", "3dgrep `--ligand --group`, default", "new", "3dgrep_groups", ["--group"]),
    ("group_cacb", "3dgrep `--ligand --group --atoms cacb`", "new", "3dgrep_groups", ["--group", "--atoms", "cacb"]),
    ("group_m8", "3dgrep of the previous milestone, `--ligand --group`", "old", "3dgrep_m8_groups", ["--group"]),
]


def exp4(corpus, log):
    old = os.path.exists(GREP3D_M8)
    out = {"index": [], "latency": [], "pocket": [], "threads": THREAD_SETTINGS, "repeats": INDEX_REPEATS,
           "warm": WARM_RUNS, "power": power_state(), "previous": old}
    log(f"  power: {out['power']}")
    tools = [tool for tool in INDEX_TOOLS if old or tool != "3dgrep_m8"]
    for tier in (1, 2):
        flat = corpus.flat(tier)
        count = len(corpus.tier_ids[tier])
        for threads in THREAD_SETTINGS:
            paths = index_paths(tier, threads)
            for tool in tools:
                runs = [build(tool, flat, paths[tool], threads) for _ in range(INDEX_REPEATS)]
                parts = dict(runs[-1]["parts"])
                for name in ("hash_ms", "shard_ms", "write_ms"):
                    if name in parts:
                        parts[name] = statistics.median(r["parts"][name] for r in runs)
                row = {"tier": tier, "structures": count, "threads": threads, "tool": tool,
                       "command": runs[0]["command"], "wall_s": statistics.median(r["wall_s"] for r in runs),
                       "wall_all": [r["wall_s"] for r in runs], "peak_rss": max(r["peak_rss"] for r in runs),
                       "bytes": runs[-1]["bytes"], "summary": runs[-1]["summary"], "parts": parts}
                out["index"].append(row)
                log(f"  index tier {tier}, {threads} thread(s), {tool}: {row['wall_s']:.2f} s, "
                    f"{row['peak_rss'] / MIB:.0f} MiB RSS, {row['bytes'] / MIB:.1f} MiB on disk")
    families = corpus.manifest["families"]
    for tier in (1, 2):
        for threads in THREAD_SETTINGS:
            paths = index_paths(tier, threads)
            for key, label, index, extra in LATENCY_TOOLS:
                if index == "3dgrep_m8" and not old:
                    continue
                per_query, inner, memory, example = [], [], [], ""
                for family in families:
                    structure = corpus.path[family["reference"]]
                    selectors = family["query"].split(",")
                    walls, timers = [], []
                    for attempt in range(WARM_RUNS + 1):
                        if index.startswith("3dgrep"):
                            result = grep3d_query(paths[index], structure, residues=",".join(selectors), extra=extra,
                                                  threads=threads, binary=GREP3D_M8 if index == "3dgrep_m8" else GREP3D)
                        elif index == "folddisco":
                            result = folddisco_query(paths["folddisco"], structure, folddisco_residues(selectors),
                                                     extra, threads=threads)
                        else:
                            result = foldseek_query(paths["foldseek"], structure, threads=threads)
                        example = example or result["command"]
                        if attempt == 0:
                            continue  # the first run brings the index into the file cache
                        walls.append(result["wall_s"] * 1000.0)
                        memory.append(result["peak_rss"])
                        if "elapsed_ms" in result:
                            timers.append(result["elapsed_ms"])
                    per_query.append(statistics.median(walls))
                    if timers:
                        inner.append(statistics.median(timers))
                row = {"tier": tier, "threads": threads, "tool": key, "example": example,
                       "process_ms": spread(per_query), "per_query_ms": per_query, "peak_rss": max(memory)}
                if inner:
                    row["search_ms"] = spread(inner)
                out["latency"].append(row)
                log(f"  latency tier {tier}, {threads} thread(s), {key}: p50 {row['process_ms']['p50']:.1f} ms, "
                    f"p95 {row['process_ms']['p95']:.1f} ms")
    holdout = corpus.manifest["pocket_holdout"]
    paths = index_paths(2)
    flat = corpus.flat(2)
    for key, label, binary, index, extra in POCKET_TOOLS:
        if binary == "old" and not old:
            continue
        if not os.path.exists(paths[index]):
            build(index, flat, paths[index], THREADS)
        results = [grep3d_query(paths[index], corpus.path[holdout["structure"]], ligand=holdout["ligand"], extra=extra,
                                binary=GREP3D_M8 if binary == "old" else GREP3D) for _ in range(WARM_RUNS + 1)]
        last = results[-1]
        row = {"tool": key, "command": last["command"], "error": last.get("error"),
               "pocket": len(last.get("query_residues", [])), "hits": len(last["matches"]),
               "structures": len({match["id"] for match in last["matches"]}),
               "process_ms": statistics.median(r["wall_s"] for r in results[1:]) * 1000.0,
               "peak_rss": max(r["peak_rss"] for r in results[1:])}
        if "elapsed_ms" in last:
            row["search_ms"] = statistics.median(r["elapsed_ms"] for r in results[1:])
        out["pocket"].append(row)
        log(f"  pocket [{key}]: {row['process_ms']:.1f} ms, {row['hits']} hits"
            + (f"  ERROR {row['error']}" if row["error"] else ""))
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


FIRST_FP_KEYS = ("g_cacb", "g_func", "g_auto", "fd", "fd_conf", "fs")


def exp2_tables(data):
    keys = [m[0] for m in METHODS if m[0] != "fd_paper"] + [d[0] for d in DERIVED]
    families = list(data.values())
    out = ["Sensitivity up to the first false positive, per query (structure level):", ""]
    rows = []
    for cell in families:
        rows.append([f"{cell['title']} ({cell['reference']}: {' '.join(cell['residues'])})", cell["positives"]] +
                    [roc1_cell(cell["methods"][key]) for key in keys])
    development = development_families([c["family"] for c in families])
    for name, cells in (("the 12", families),
                        ("the 6 development families", [c for c in families if c["family"] in development]),
                        ("the 6 held-out families", [c for c in families if c["family"] not in development])):
        rows.append([f"**mean of {name}**", ""] +
                    [f"**{statistics.fmean(c['methods'][k]['roc1'] for c in cells):.2f}**" for k in keys])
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
        rows.append([cell["title"]] + [first_fp_text(cell["methods"][k]) for k in FIRST_FP_KEYS])
    out += table(["family"] + [LABEL[k] for k in FIRST_FP_KEYS], rows)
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


def power_text(power):
    text = f"drawing from {power['source']}"
    if power.get("charge") is not None:
        text += f" ({power['charge']} % charge)"
    if power.get("low_power_mode") is not None:
        text += ", Low Power Mode " + ("on" if power["low_power_mode"] else "off")
    return text


def exp4_tables(data):
    on_mains = data["power"].get("source") == "AC Power" and not data["power"].get("low_power_mode")
    out = [f"Power while these were timed: {power_text(data['power'])}. Every row of this section was measured in "
           "the same session, the previous milestone's binary included, so rows compare with each other"
           + ("." if on_mains else "; absolute times on mains power would be shorter."), "",
           f"Index build. Median wall time of {data['repeats']} builds, largest peak RSS of the three "
           "(`ru_maxrss` of the one process). *Speed-up* is the 1-thread time over this row's time.", ""]
    single = {(row["tier"], row["tool"]): row["wall_s"] for row in data["index"] if row["threads"] == 1}
    rows = []
    for row in data["index"]:
        base = single.get((row["tier"], row["tool"]))
        rows.append([row["structures"], row["threads"], INDEX_TOOLS[row["tool"]], f"{row['wall_s']:.2f}",
                     "-" if row["threads"] == 1 or not base else f"{base / row['wall_s']:.1f}x",
                     f"{row['peak_rss'] / MIB:.0f}", f"{row['bytes'] / MIB:.1f}",
                     f"{row['bytes'] / 1024.0 / row['structures']:.0f}"])
    out += table(["structures", "threads", "tool", "wall s", "speed-up", "peak RSS MiB", "on disk MiB",
                  "KiB / structure"], rows)
    out += ["", "Where 3dgrep's build time goes (its own timers, median of the builds): files are parsed and "
            "hashed in parallel, the 256 shards are sorted and encoded in parallel, and the file is written by "
            "one thread.", ""]
    rows = []
    for row in data["index"]:
        parts = row.get("parts", {})
        if row["tool"] != "3dgrep" or "hash_ms" not in parts:
            continue
        rows.append([row["structures"], row["threads"], ms(parts["hash_ms"]), ms(parts["shard_ms"]), ms(parts["write_ms"])])
    out += table(["structures", "threads", "parse and hash ms", "sort and encode shards ms", "write ms"], rows)
    out += ["", "What is in a `.3dg` file (12-thread builds; the 1-thread files are byte-for-byte the same size):", ""]
    rows = []
    previous = {row["tier"]: row["bytes"] for row in data["index"] if row["tool"] == "3dgrep_m8" and row["threads"] == 12}
    for row in data["index"]:
        parts = row.get("parts", {})
        if row["tool"] != "3dgrep" or row["threads"] != 12 or "keys" not in parts:
            continue
        total = row["bytes"] / MIB
        before = previous.get(row["tier"])
        rows.append([row["structures"], f"{parts['residues']:,.0f}", f"{parts['triplets']:,.0f}",
                     f"{parts['residue_table_mib']:.1f} ({parts['residue_table_mib'] * MIB / parts['residues']:.0f} B / residue)",
                     f"{parts['directory_mib']:.1f} ({parts['keys']:,.0f} keys, 8 B each)",
                     f"{parts['postings_mib']:.1f} ({parts['postings']:,.0f} postings, "
                     f"{parts['postings_mib'] * MIB / parts['postings']:.2f} B each)",
                     f"{total:.1f}", f"{total / row['structures']:.3f}",
                     "-" if not before else f"{before / MIB:.1f} ({before / row['bytes']:.1f}x larger)"])
    out += table(["structures", "residues", "triangles hashed", "residue table MiB", "key directory MiB",
                  "postings MiB", "file MiB", "MiB / structure", "previous format MiB"], rows)
    out += ["", f"Query latency over the 12 M-CSA queries: each query is run once unmeasured and then {data['warm']} "
            "times; the median of those is the query's time; the table gives the median (p50) and the 95th "
            "percentile (nearest rank, which with 12 queries is the slowest query) "
            "over the 12 queries. *Process* is the whole command from outside, the same for the three tools; "
            "*search* is 3dgrep's own timer; *peak RSS* is the largest of all the runs.", ""]
    rows = []
    size_of = {row["tier"]: row["structures"] for row in data["index"]}
    label = {key: text for key, text, _, _ in LATENCY_TOOLS}
    for row in data["latency"]:
        p, inner = row["process_ms"], row.get("search_ms")
        rows.append([size_of[row["tier"]], row["threads"], label[row["tool"]], ms(p["p50"]), ms(p["p95"]), ms(p["min"]),
                     ms(p["max"]), ms(inner["p50"]) if inner else "-", ms(inner["p95"]) if inner else "-",
                     f"{row['peak_rss'] / MIB:.0f}"])
    out += table(["structures", "threads", "tool", "process p50 ms", "process p95 ms", "fastest query", "slowest query",
                  "search p50 ms", "search p95 ms", "peak RSS MiB"], rows)
    if data.get("pocket"):
        out += ["", f"The ligand-pocket query of experiment 3 on the 1,000 structures (12 threads, median of {data['warm']} "
                "runs after one unmeasured):", ""]
        label = {key: text for key, text, _, _, _ in POCKET_TOOLS}
        rows = []
        for row in data["pocket"]:
            rows.append([label[row["tool"]], row["pocket"], row["hits"], row["structures"], ms(row["process_ms"]),
                         ms(row["search_ms"]) if "search_ms" in row else "-", f"{row['peak_rss'] / MIB:.0f}"])
        out += table(["query", "pocket residues", "hits", "structures hit", "process ms", "search ms", "peak RSS MiB"], rows)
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
    arms = [(key, label) for key, label, _ in ABLATION_ARMS]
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
            "over the families of the split; members found and false positives summed over them, with the "
            "pooled precision (members found over structures reported); and how many of each came from a match "
            "that leaves a query residue out.", ""]
    for name, cells in splits:
        rows = []
        for key, label in arms:
            found = sum(c["arms"][key]["tp"] for c in cells)
            false = sum(c["arms"][key]["fp"] for c in cells)
            rows.append(["3dgrep " + label,
                         f"{mean_of(cells, lambda c: c['arms'][key]['roc1']):.3f}",
                         f"{mean_of(cells, lambda c: c['arms'][key]['average_precision']):.3f}",
                         f"{mean_of(cells, lambda c: c['arms'][key]['f1']):.3f}",
                         f"{found}/{sum(c['positives'] for c in cells)}", false,
                         pct(found / (found + false)) if found + false else "-",
                         sum(c["arms"][key]["partial"]["found"] for c in cells),
                         sum(c["arms"][key]["partial"]["false"] for c in cells)])
        for key in ("fd", "fd_conf"):
            methods = [exp2_data[c["family"]]["methods"][key] for c in cells]
            found, false = sum(m["tp"] for m in methods), sum(m["fp"] for m in methods)
            rows.append([LABEL[key], f"{statistics.fmean(m['roc1'] for m in methods):.3f}",
                         f"{statistics.fmean(m['average_precision'] for m in methods):.3f}",
                         f"{statistics.fmean(m['f1'] for m in methods):.3f}",
                         f"{found}/{sum(m['positives'] for m in methods)}", false,
                         pct(found / (found + false)) if found + false else "-", "-", "-"])
        out += [f"**{name[0].upper() + name[1:]}** ({len(cells)} families):", ""]
        out += table(["setting", "sensitivity up to the 1st FP", "average precision", "F1", "members found",
                      "false positives", "pooled precision", "members found through a partial match",
                      "false positives through a partial match"], rows)
        out.append("")
    return out[:-1]


def tune_tables(data):
    def cells_of(arm):
        return list(arm["families"].values()), list(arm["families"].values()) + list(arm["exp1"].values())

    out = [f"Every setting tried, on the development data and nothing else: the six development family queries "
           f"against the {data['structures']} structures that are Tier 1 plus the members of those six families, "
           "and the three queries of experiment 1 against Tier 1. Means of the sensitivity up to the 1st FP over "
           "the six family queries and over all nine queries, mean average precision over the nine, and members "
           "found and false positives summed over the nine. The rows in bold are the compiled defaults "
           "(every residue) and the `--partial auto` mode.", ""]
    rows = []
    for key, arm in data["arms"].items():
        six, nine = cells_of(arm)
        weight = "0 (`--atoms cacb`)" if arm["tip_weight"] == "0" else arm["tip_weight"]
        row = [weight, arm["matching"].replace("strict", "every residue"),
               f"{statistics.fmean(c['roc1'] for c in six):.3f}", f"{statistics.fmean(c['roc1'] for c in nine):.3f}",
               f"{statistics.fmean(c['average_precision'] for c in nine):.3f}",
               f"{sum(c['tp'] for c in nine)}/{sum(c['positives'] for c in nine)}", str(sum(c["fp"] for c in nine))]
        if key in TUNE_CHOSEN:
            row = [f"**{cell}**" for cell in row]
        rows.append(row)
    out += table(["tip weight", "matching", "six families: sensitivity up to the 1st FP",
                  "nine queries: sensitivity up to the 1st FP", "nine queries: average precision",
                  "members found", "false positives"], rows)
    shown_arms = [("w0:strict", "CA+CB, every residue"), (TUNE_CHOSEN[0], "tip weight 0.2, every residue"),
                  (TUNE_CHOSEN[1], "tip weight 0.2, `--partial auto`")]
    out += ["", "The nine development queries under the previous method and the two chosen settings: sensitivity "
            "up to the 1st FP (members found / members, + false positives), then the first false positive.", ""]
    rows = []
    first = data["arms"][shown_arms[0][0]]
    for group, title in (("families", "family, on Tier 1 + development members"), ("exp1", "experiment 1, on Tier 1")):
        for name in first[group]:
            row = [name, title.split(",")[0]]
            for key, _ in shown_arms:
                m = data["arms"][key][group][name]
                row.append(f"{m['roc1']:.2f} ({m['tp']}/{m['positives']}, +{m['fp']}); {first_fp_text(m)}")
            rows.append(row)
    out += table(["query", "kind"] + [label for _, label in shown_arms], rows)
    return out


TUNE_CHOSEN = ("w0.2:strict", "w0.2:auto0.35")


def degrees_text(value, angle):
    return f"{value:.0f}°" if angle else f"{value:.1f} Å"


def probe_tables(data):
    query = data["query"]
    out = [f"`{query['structure']}` `{query['residues']}` against the Tier-1 Folddisco index, 12 threads. Structure "
           "level, judged as in the triad table above; *structures reported* counts every structure with a match; "
           f"the time is the whole command, median of {data['warm']} runs after one unmeasured.", ""]
    rows = []
    for key, label, _ in PROBE_SETTINGS:
        m = data["settings"][key]
        pa, sb = m["groups"]["PA clan"], m["groups"]["SB clan"]
        rows.append(["Folddisco " + label, "refused" if m.get("error") else m["rows"], f"{pa[0]}/{pa[1]}",
                     f"{sb[0]}/{sb[1]}", "yes" if m["has_1cse"] else "no", m["fp"], pct(m["precision"]),
                     f"{m['roc1']:.2f} ({m['tp_before_first_fp']}/{m['positives']})", first_fp_text(m), ms(m["wall_ms"])])
    for key, _ in PROBE_REFERENCE:
        m = data["reference"][key]
        pa, sb = m["groups"]["PA clan"], m["groups"]["SB clan"]
        rows.append([LABEL[key], m["rows"], f"{pa[0]}/{pa[1]}", f"{sb[0]}/{sb[1]}", "yes" if m["has_1cse"] else "no",
                     m["fp"], pct(m["precision"]), f"{m['roc1']:.2f} ({m['tp_before_first_fp']}/{m['positives']})",
                     first_fp_text(m), ms(m["wall_ms"])])
    out += table(["setting", "structures reported", "PA clan found", "SB clan found", "1CSE found", "false positives",
                  "precision", "sensitivity up to the 1st FP", "first false positive", "process ms"], rows)
    features = data["features"]
    clans = features["clans"]
    out += ["", "Why: the five geometric features Folddisco's default hash stores for a residue pair "
            "(`get_pdb_tr_feature` and `pdb_tr.rs` of its source: both distances in steps of 1.2 Å, each angle "
            "as a sine and a cosine in four steps), computed here from the mmCIF atoms for the catalytic triad "
            "of the query and of every triad `bench/run_benchmark.py` finds in the two clans ("
            + ", ".join(f"{name}: {cell['triads']} triads in {cell['structures']} structures" for name, cell in clans.items())
            + "). Per pair of the triad and per feature: the query's value, then for each clan the typical value "
            "(median distance, circular mean angle) and how many triads fall in the query's bin. A pair is found "
            "by an exact probe only when all five features are in the query's bins.", ""]
    rows = []
    for p, pair in enumerate(features["pairs"]):
        for f, name in enumerate(features["features"]):
            angle = f >= 2
            wanted = features["query"]["values"][p][f]
            row = [pair if f == 0 else "", name, degrees_text(math.degrees(wanted) if angle else wanted, angle)]
            for cell in clans.values():
                row += [degrees_text(cell["typical"][p][f], angle), f"{cell['same_bin'][p][f]}/{cell['triads']}"]
            rows.append(row)
        row = ["", "**all five features**", ""]
        for cell in clans.values():
            row += ["", f"**{cell['same_hash'][p]}/{cell['triads']}**"]
        rows.append(row)
    head = ["pair", "feature", "query"]
    for name in clans:
        head += [f"{name}: typical", f"{name}: in the query's bin"]
    out += table(head, rows)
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
             f"- date {env['date']}; {env['machine']}, {env['cpus']} logical CPUs; Python {env['python']}; "
             f"{power_text(data['exp4']['power'])} while the timings of section 6 were taken",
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
              "cut a list. Its three rows spell out `--atoms` and `--partial`: `--atoms func --partial strict` is "
              "what the binary does with neither flag (the default), `--atoms cacb` is the alignment of the "
              "previous milestone on the new index, and `--partial auto` adds calibrated partial matches. "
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
              "- 3dgrep orders hits by RMSD when every residue is matched. Under `--atoms func` that is the "
              "weighted RMSD over CA, CB and the functional tip of each residue pair (the tip takes "
              f"{TUNE_CHOSEN[0].split(':')[0][1:]} of the pair's weight, CA and CB share the rest; a pair without a "
              "tip on either side falls back to CA and CB); under `--atoms cacb` it is the CA+CB RMSD of the "
              "previous milestone, which every hit also carries as `cacb_rmsd`. Under `--partial auto` the order "
              "is `eff_rmsd`: the RMSD plus 0.35 Å for each query residue left out. With a fixed `--coverage` it "
              "is residues matched, then RMSD. Folddisco orders by its `structure_score` (matched residues "
              "squared, times the square root of the length-penalised IDF, over 1 + RMSD); Foldseek by bit score.",
              "- Each query's own structure is in the corpus and counts as one of its positives, for every tool.",
              ""]
    tuned = data["tune"]
    lines += ["## 2. How the tip weight, the miss penalty and the default mode were chosen", "",
              "Two constants are new in this version: the share of a residue pair's alignment weight that goes "
              "to the functional tip (`--tip-weight`), and what a missing query residue adds to the RMSD when "
              "partial matches are ranked (`--miss-penalty`). A third choice is whether `--partial auto` is on "
              "by default. All three were settled on development data only, before any run on the six held-out "
              "families, on the DFG kinase set or on Tier 2:", "",
              "- the twelve families were split in two by a rule that knows no result (the six names with the "
              "smallest SHA-256 are the development half): **development** " + ", ".join(tuned["development"]) + ";",
              f"- the development corpus is Tier 1 plus the members of those six families ({tuned['structures']} "
              "structures): no Tier-2 decoy, no DFG-out kinase, and no member of a held-out family that is not "
              "already in Tier 1;",
              "- the rule: the highest mean sensitivity up to the 1st FP over the nine development queries, then "
              "the highest average precision, then the fewest false positives.", ""]
    lines += tune_tables(tuned)
    lines += ["", "## 3. Experiment 1: discrete and partial motifs (Folddisco Fig. 1d)", ""]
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
    lines += ["### Folddisco's distance and angle tolerances on the triad query", ""]
    lines += probe_tables(data["probe"])
    lines += ["", "## 4. Experiment 2: twelve M-CSA catalytic sites (Folddisco Fig. 1g)", "",
              f"Tier 2 ({len(corpus.tier_ids[2])} structures). Each query is the catalytic site of the M-CSA "
              "reference structure of one family; the positives are the structures carrying that family's Pfam "
              "accession. For the trypsin and subtilisin queries the other clan is neutral (the same triad in "
              "another fold is neither asked for nor wrong).", ""]
    lines += exp2_tables(data["exp2"])
    lines += ["", "## 5. Experiment 3: conformational states and a held-out pocket (Folddisco Fig. 2b)", ""]
    states = data["exp3"]["states"]
    lines += [f"Kinases in Tier 2 by KLIFS state: {len(states['in'])} DFG-in ({', '.join(states['in'])}), "
              f"{len(states['out'])} DFG-out ({', '.join(states['out'])}), {len(states['other'])} without a state "
              f"({', '.join(states['other'])}). The motif is the β3 lysine, the αC glutamate and Asp-Phe-Gly.", ""]
    lines += exp3_tables(data["exp3"])
    lines += ["", "## 6. Experiment 4: systems and scaling (Folddisco Fig. 1h)", ""]
    lines += exp4_tables(data["exp4"])
    ab = data["ablation"]
    lines += ["", "## 7. Ablation: functional tips and partial matches (3dgrep only)", "",
              "The twelve family queries against Tier 2 under each combination of the two changes: CA+CB "
              "alignment against CA+CB+tip, and every residue against calibrated partial matches "
              "(`--partial auto`: a query of four or more residues may leave one out if the rest fit within "
              "the RMSD limit times sqrt((m - 2) / (k - 2)), m of k residues matched) and against the fixed "
              "`--coverage 0.75` of the previous milestone (any match with three quarters of the residues, "
              "ordered by residues matched and then RMSD). The last arm orders the hits of the full method by "
              "the specificity score instead of `eff_rmsd`. **Development**: " + ", ".join(ab["development"]) +
              "; **held out**: " + ", ".join(ab["held_out"]) + ". The constants were fixed on the development "
              "data of section 2; the held-out half was run once, with those constants.", ""]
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
    parser.add_argument("--only", default="tune,exp1,probe,exp2,exp3,exp4,ablation,report",
                        help="comma-separated: tune, exp1, probe, exp2, exp3, exp4, ablation, report (default: all)")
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
    for name, function in (("tune", tune), ("exp1", exp1), ("probe", probe), ("exp2", exp2), ("exp3", exp3),
                           ("exp4", exp4), ("ablation", ablation)):
        if name in wanted:
            log(f"{name} ...")
            started = time.time()
            data[name] = function(corpus, log)
            log(f"{name} done in {time.time() - started:.0f} s")
            with open(RAW + ".part", "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=1, default=sorted)
            os.replace(RAW + ".part", RAW)
    if "report" in wanted:
        absent = [name for name in ("tune", "exp1", "probe", "exp2", "exp3", "exp4", "ablation") if name not in data]
        if absent:
            sys.exit("no results yet for: " + ", ".join(absent))
        write_report(data, corpus)
        log(f"wrote {os.path.relpath(REPORT, ROOT)}")


if __name__ == "__main__":
    main()
