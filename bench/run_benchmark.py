#!/usr/bin/env python3
"""Run the 3dgrep benchmark on the corpus of bench/manifest.json and write bench/RESULTS.md.

    python3 -I bench/fetch_benchmark.py                 # once: download the corpus
    python3 -I bench/run_benchmark.py                   # build, index, query, write RESULTS.md
    python3 -I bench/run_benchmark.py --sweep           # also index with other --max-dist windows
    python3 -I bench/run_benchmark.py --skip-build --reuse-index   # queries only

What it does, in order:

    1. builds `3dgrep` in release mode (`blood build --release -o 3dgrep`)
    2. indexes bench/data/structures recursively, without and with `--groups`, and records wall
       time, peak resident memory and index size
    3. runs each query of the manifest once ("first run") and then `--warm` more times, and
       records the process wall time, 3dgrep's own search timer and its counters
    4. scores the hits against the sets of the manifest: a structure counts as found when it
       has at least one hit; the truth is the CATH/Pfam annotation the corpus was built from
    5. checks the serine-protease answer independently: finds each structure's catalytic triad
       from its hydrogen-bond geometry and superposes it on the query triad here, in Python,
       as it is and as its mirror image
    6. runs Folddisco and Foldseek on the same corpus when they are on PATH

Outputs: bench/RESULTS.md (tracked) and bench/results.json (raw numbers, ignored by git). The
block of RESULTS.md between the two `findings` comment lines is written by hand and is
carried over unchanged.

Only the Python standard library is used, and this script makes no network request.
"""

import argparse
import importlib.util
import json
import math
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
MANIFEST = os.path.join(HERE, "manifest.json")
RESULTS = os.path.join(HERE, "RESULTS.md")
RAW = os.path.join(HERE, "results.json")
TMP = os.path.join(HERE, "tmp")
BINARY = os.path.join(ROOT, "3dgrep")
INDEX = os.path.join(HERE, "bench.3dg")
INDEX_GROUPS = os.path.join(HERE, "bench_groups.3dg")
CORPUS = os.path.join(HERE, "data", "structures")

LOG_BEGIN = "<!-- findings:begin (written by hand; run_benchmark.py keeps this block as it is) -->"
LOG_END = "<!-- findings:end -->"

# `ru_maxrss` is in bytes on macOS and in KiB on Linux.
RSS_UNIT = 1 if sys.platform == "darwin" else 1024
MIB = 1024.0 * 1024.0


# ── running programs ─────────────────────────────────────────────────────────────────────────

def rel(path):
    """`path` relative to the package root: what is passed to 3dgrep and printed."""
    return os.path.relpath(path, ROOT)


def run(cmd, cwd=ROOT):
    """Runs `cmd` to its end. Wall time is measured around the process; peak memory is the
    `ru_maxrss` that `wait4` reports for that one child."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        started = time.perf_counter()
        child = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        _, status, usage = os.wait4(child.pid, 0)
        wall = time.perf_counter() - started
        child.returncode = os.waitstatus_to_exitcode(status)
        assert isinstance(usage, resource.struct_rusage)
        out.seek(0)
        err.seek(0)
        return {
            "code": child.returncode,
            "wall_s": wall,
            "peak_rss": usage.ru_maxrss * RSS_UNIT,
            "stdout": out.read().decode("utf-8", "replace"),
            "stderr": err.read().decode("utf-8", "replace"),
        }


def first_line(text):
    lines = text.strip().splitlines()
    return lines[0] if lines else ""


def tool_version(cmd):
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return first_line(done.stdout or done.stderr)
    except (OSError, subprocess.SubprocessError):
        return ""


def find_blood():
    found = shutil.which("blood")
    if found:
        return found
    home = os.path.join(os.path.expanduser("~"), ".blood", "bin", "blood")
    return home if os.path.exists(home) else None


def build_release():
    blood = find_blood()
    if blood is None:
        sys.exit("blood is not on PATH (and not in ~/.blood/bin): build 3dgrep yourself and pass --skip-build")
    done = run([blood, "build", "--release", "-o", "3dgrep"])
    if done["code"] != 0:
        sys.exit("blood build failed:\n" + done["stdout"] + done["stderr"])
    return {"wall_s": done["wall_s"], "blood": tool_version([blood, "--version"])}


# ── indexing ─────────────────────────────────────────────────────────────────────────────────

SUMMARY = re.compile(r"indexed (\d+) structures \((\d+) residues, (\d+) triplets\) into .*: "
                     r"([0-9.]+) (B|KiB|MiB|GiB) in ([0-9.]+) ms")


def build_index(out, extra):
    """Indexes the corpus into `out` and returns the measurements of that run."""
    if os.path.exists(out):
        os.remove(out)
    cmd = [BINARY, "index", rel(CORPUS), "--out", rel(out)] + extra
    done = run(cmd)
    found = SUMMARY.search(done["stdout"])
    if done["code"] != 0 or found is None:
        sys.exit("indexing failed: " + " ".join(cmd) + "\n" + done["stdout"] + done["stderr"])
    size = os.path.getsize(out)
    structures = int(found.group(1))
    return {
        "command": " ".join(["3dgrep"] + cmd[1:]),
        "structures": structures,
        "residues": int(found.group(2)),
        "triplets": int(found.group(3)),
        "bytes": size,
        "mib_per_structure": size / MIB / max(structures, 1),
        "wall_s": done["wall_s"],
        "own_timer_s": float(found.group(6)) / 1000.0,
        "peak_rss": done["peak_rss"],
        "skipped": [line for line in done["stdout"].splitlines() if line.startswith("skipped ")],
    }


# ── querying ─────────────────────────────────────────────────────────────────────────────────

def query_cmd(index, query, structure_path, extra):
    cmd = [BINARY, "query", rel(index), "--structure", rel(structure_path)]
    if "ligand" in query:
        cmd += ["--ligand", query["ligand"]]
    else:
        cmd += ["--residues", query["residues"]]
    return cmd + extra + ["--max-hits", "1000000", "--json"]


def run_query(cmd):
    """One query process. Exit status 1 means "no hits", which is an answer, not a failure."""
    done = run(cmd)
    if done["code"] not in (0, 1):
        sys.exit("query failed: " + " ".join(cmd) + "\n" + done["stderr"])
    return done, json.loads(done["stdout"])


def percentile(values, share):
    """Nearest-rank percentile: with 10 samples the 95th is the largest."""
    ordered = sorted(values)
    rank = max(1, math.ceil(share * len(ordered)))
    return ordered[rank - 1]


def spread(values):
    return {"mean": statistics.fmean(values), "p50": statistics.median(values),
            "p95": percentile(values, 0.95), "min": min(values), "max": max(values)}


def measure(cmd, warm):
    """First run, then `warm` more. Returns the report of the first run and the timings."""
    done, report = run_query(cmd)
    out = {
        "command": " ".join(["3dgrep"] + cmd[1:]),
        "first": {"process_ms": done["wall_s"] * 1000.0, "search_ms": report["elapsed_ms"],
                  "peak_rss": done["peak_rss"]},
        "counters": {key: report[key] for key in
                     ("total_hits", "probes", "seeds", "voted_structures", "candidates", "truncated")},
        "residues": report["residues"],
    }
    process, search = [], []
    for _ in range(warm):
        again, repeat = run_query(cmd)
        if repeat["total_hits"] != report["total_hits"]:
            sys.exit("the same query gave a different number of hits: " + out["command"])
        process.append(again["wall_s"] * 1000.0)
        search.append(repeat["elapsed_ms"])
    if warm:
        out["warm"] = {"runs": warm, "process_ms": spread(process), "search_ms": spread(search)}
    return report, out


def variants_of(query):
    """(key, what it is, index, extra arguments, timed with warm runs)."""
    if "ligand" in query:
        return [
            ("exact", "exact residue types, default coverage (0.3)", INDEX, [], True),
            ("group", "`--group`, default coverage (0.3)", INDEX_GROUPS, ["--group"], True),
            ("exact_rank", "exact, `--coverage 0.1`: every candidate, for the ranking", INDEX,
             ["--coverage", "0.1"], False),
            ("group_rank", "`--group --coverage 0.1`: every candidate, for the ranking", INDEX_GROUPS,
             ["--group", "--coverage", "0.1"], False),
            ("exact_whole", "exact, `--coverage 1`: the whole pocket must match", INDEX,
             ["--coverage", "1"], False),
            ("group_whole", "`--group --coverage 1`: the whole pocket must match", INDEX_GROUPS,
             ["--group", "--coverage", "1"], False),
        ]
    out = [("exact", "default options", INDEX, [], True)]
    if query["name"] == "serine_triad":
        out.append(("rmsd1", "`--max-rmsd 1.0`", INDEX, ["--max-rmsd", "1.0"], True))
        out.append(("group", "`--group` (physicochemical groups: Asp and Glu are one class)",
                    INDEX_GROUPS, ["--group"], False))
    return out


# ── scoring ──────────────────────────────────────────────────────────────────────────────────

def structure_of(hit):
    """The corpus id of a hit: the name of the file it was indexed from."""
    source = hit.get("source") or hit["structure"]
    return os.path.splitext(os.path.basename(source))[0].upper()


def mapping_text(hit):
    return " ".join(pair["hit"] for pair in hit["pairs"])


def evaluate(query, report, set_of):
    """Structure-level retrieval. A structure is found when it has a hit; structures of the
    control sets are left out of precision and recall and listed on their own."""
    positive_sets, control_sets = set(query["positives"]), set(query.get("control", []))
    positives = {sid for sid, name in set_of.items() if name in positive_sets}
    controls = {sid for sid, name in set_of.items() if name in control_sets}
    best, order, count = {}, [], {}
    lowest_other = None
    for hit in report["hits"]:
        sid = structure_of(hit)
        count[sid] = count.get(sid, 0) + 1
        if sid not in best:
            best[sid] = hit
            order.append(sid)
        if sid not in positives and sid not in controls:
            if lowest_other is None or hit["rmsd"] < lowest_other["rmsd"]:
                lowest_other = {"id": sid, "set": set_of.get(sid, "?"), "rmsd": hit["rmsd"],
                                "matched": hit["matched"], "mapping": mapping_text(hit)}
    ranked = [sid for sid in order if sid not in controls]
    found = [sid for sid in ranked if sid in positives]
    wrong = [sid for sid in ranked if sid not in positives]
    precision = len(found) / len(ranked) if ranked else 0.0
    recall = len(found) / len(positives) if positives else 0.0
    k = len(positives)
    seen, precision_sum = 0, 0.0
    for rank, sid in enumerate(ranked, start=1):
        if sid in positives:
            seen += 1
            precision_sum += seen / rank
    by_set = {}
    for name in query["positives"]:
        members = sorted(sid for sid in positives if set_of[sid] == name)
        got = [sid for sid in members if sid in best]
        rmsds = [best[sid]["rmsd"] for sid in got]
        by_set[name] = {
            "members": len(members), "found": len(got),
            "missed": [sid for sid in members if sid not in best],
            "rmsd": ({"min": min(rmsds), "median": statistics.median(rmsds), "max": max(rmsds)}
                     if rmsds else None),
        }
    query_id = query["structure"].upper()
    others = positives - {query_id}
    return {
        "positives": len(positives),
        "retrieved": len(ranked),
        "tp": len(found),
        "fp": len(wrong),
        "fn": len(positives) - len(found),
        "precision": precision,
        "recall": recall,
        "recall_without_query": (len([s for s in found if s != query_id]) / len(others)) if others else 0.0,
        "f1": (2 * precision * recall / (precision + recall)) if precision + recall > 0 else 0.0,
        "k": k,
        "precision_at_k": (sum(1 for sid in ranked[:k] if sid in positives) / k) if k else 0.0,
        "average_precision": precision_sum / k if k else 0.0,
        "by_set": by_set,
        "false_positives": [{"id": sid, "set": set_of.get(sid, "?"), "rmsd": best[sid]["rmsd"],
                             "matched": best[sid]["matched"], "mapping": mapping_text(best[sid])}
                            for sid in wrong],
        "lowest_rmsd_other": lowest_other,
        "controls": [{"id": sid, "hits": count.get(sid, 0),
                      "best": ({"rmsd": best[sid]["rmsd"], "mapping": mapping_text(best[sid])}
                               if sid in best else None)}
                     for sid in sorted(controls)],
        "per_structure": [{"id": sid, "set": set_of[sid], "hits": count.get(sid, 0),
                           "rmsd": best[sid]["rmsd"] if sid in best else None,
                           "matched": best[sid]["matched"] if sid in best else 0,
                           "mapping": mapping_text(best[sid]) if sid in best else ""}
                          for sid in sorted(positives, key=lambda s: (set_of[s], s))],
        "best_matched_other": max([best[sid]["matched"] for sid in wrong], default=0),
        "matched_histogram_other": histogram(best[sid]["matched"] for sid in wrong),
    }


def histogram(values):
    out = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return {str(key): out[key] for key in sorted(out)}


# ── an independent look at the catalytic triads ──────────────────────────────────────────────

def read_atoms(path):
    """{(chain, residue number text, residue name): {atom name: (x, y, z)}} for the protein
    atoms of the first model of an mmCIF file. The first alternate location wins."""
    columns, rows, residues, first_model = [], 0, {}, None
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("_atom_site."):
                columns.append(line.strip().split(".", 1)[1])
                continue
            if not columns:
                continue
            if line.startswith("#") or line.startswith("loop_") or line.startswith("_"):
                if rows:
                    break
                columns = []
                continue
            cells = line.split()
            if len(cells) != len(columns):
                continue
            rows += 1
            row = dict(zip(columns, cells))
            if row.get("group_PDB") != "ATOM":
                continue
            model = row.get("pdbx_PDB_model_num", "1")
            if first_model is None:
                first_model = model
            if model != first_model:
                continue
            ins = row.get("pdbx_PDB_ins_code", "?")
            number = row.get("auth_seq_id", "") + ("" if ins in ("?", ".") else ins)
            key = (row.get("auth_asym_id", ""), number, row.get("label_comp_id", ""))
            try:
                xyz = (float(row["Cartn_x"]), float(row["Cartn_y"]), float(row["Cartn_z"]))
            except (KeyError, ValueError):
                continue
            residues.setdefault(key, {}).setdefault(row.get("label_atom_id", "").strip("\"'"), xyz)
    return residues


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def label_of(key):
    chain, number, name = key
    return f"{chain}:{name}{number}"


HBOND_REACH = 4.0


def catalytic_triad(residues):
    """The Ser-His-acid triad with the shortest hydrogen bonds, or None. A serine OG must lie
    within 4 Å of one ring nitrogen of a histidine and a carboxylate oxygen of an Asp or Glu
    within 4 Å of the other. 3dgrep is not involved: this reads side-chain atoms 3dgrep never
    indexes."""
    serines = [(k, a["OG"]) for k, a in residues.items() if k[2] == "SER" and "OG" in a and "CB" in a and "CA" in a]
    acids = []
    for key, atoms in residues.items():
        names = ("OD1", "OD2") if key[2] == "ASP" else ("OE1", "OE2") if key[2] == "GLU" else ()
        oxygens = [atoms[n] for n in names if n in atoms]
        if oxygens and "CA" in atoms and "CB" in atoms:
            acids.append((key, oxygens))
    best = None
    for key, atoms in residues.items():
        if key[2] != "HIS" or not all(n in atoms for n in ("CA", "CB", "ND1", "NE2")):
            continue
        for to_ser, to_acid in (("NE2", "ND1"), ("ND1", "NE2")):
            ser = min(((distance(og, atoms[to_ser]), k) for k, og in serines), default=None)
            acid = min(((min(distance(o, atoms[to_acid]) for o in oxygens), k) for k, oxygens in acids),
                       default=None)
            if ser is None or acid is None or ser[0] > HBOND_REACH or acid[0] > HBOND_REACH:
                continue
            score = ser[0] + acid[0]
            if best is None or score < best["score"]:
                best = {"score": score, "his": key, "acid": acid[1], "ser": ser[1],
                        "ser_his": ser[0], "acid_his": acid[0]}
    return best


def largest_eigenvalue(matrix):
    """Largest eigenvalue of a small symmetric matrix, by Jacobi rotations."""
    a = [row[:] for row in matrix]
    n = len(a)
    for _ in range(100):
        off = sum(a[i][j] ** 2 for i in range(n) for j in range(n) if i != j)
        if off < 1e-24:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                if abs(a[p][q]) < 1e-300:
                    continue
                theta = (a[q][q] - a[p][p]) / (2.0 * a[p][q])
                t = (1.0 if theta >= 0 else -1.0) / (abs(theta) + math.sqrt(theta * theta + 1.0))
                c = 1.0 / math.sqrt(t * t + 1.0)
                s = t * c
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p], a[k][q] = c * akp - s * akq, s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k], a[q][k] = c * apk - s * aqk, s * apk + c * aqk
    return max(a[i][i] for i in range(n))


def superposed_rmsd(moving, fixed):
    """RMSD of two point lists after the best rotation and translation (no reflection), by
    Horn's quaternion method."""
    n = len(moving)
    cm = [sum(p[i] for p in moving) / n for i in range(3)]
    cf = [sum(p[i] for p in fixed) / n for i in range(3)]
    x = [[p[i] - cm[i] for i in range(3)] for p in moving]
    y = [[p[i] - cf[i] for i in range(3)] for p in fixed]
    s = [[sum(x[k][i] * y[k][j] for k in range(n)) for j in range(3)] for i in range(3)]
    quad = [
        [s[0][0] + s[1][1] + s[2][2], s[1][2] - s[2][1], s[2][0] - s[0][2], s[0][1] - s[1][0]],
        [s[1][2] - s[2][1], s[0][0] - s[1][1] - s[2][2], s[0][1] + s[1][0], s[2][0] + s[0][2]],
        [s[2][0] - s[0][2], s[0][1] + s[1][0], -s[0][0] + s[1][1] - s[2][2], s[1][2] + s[2][1]],
        [s[0][1] - s[1][0], s[2][0] + s[0][2], s[1][2] + s[2][1], -s[0][0] - s[1][1] + s[2][2]],
    ]
    size = sum(v * v for p in x for v in p) + sum(v * v for p in y for v in p)
    return math.sqrt(max(0.0, (size - 2.0 * largest_eigenvalue(quad)) / n))


def minus(a, b):
    return [a[i] - b[i] for i in range(3)]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


DEFAULT_TOLERANCE = 1.25


def key_geometry(residues, his, acid, ser):
    """What 3dgrep's hash key is made of, for one triad, recomputed here from the atoms. The
    key's vertex order is by residue type (acid, His, Ser); its handedness bit is the sign of
    the volume (CA_His - CA_acid) x (CA_Ser - CA_acid) . (CB_acid - CA_acid), and a query looks
    up both signs when its own volume is within `margin` of zero (`handedness_margin` in
    src/core/geom_hash.blood, at the default tolerance)."""
    a, h, s = residues[acid], residues[his], residues[ser]
    u, v, w = minus(h["CA"], a["CA"]), minus(s["CA"], a["CA"]), minus(a["CB"], a["CA"])
    lu, lv, lw = (math.sqrt(dot(x, x)) for x in (u, v, w))
    normal = cross(u, v)
    e = DEFAULT_TOLERANCE
    return {
        "volume": dot(normal, w),
        "margin": e * (lv * lw + lu * lw + math.sqrt(dot(normal, normal))) + e * e * (lu + lv + lw) + e ** 3,
        "ca": [distance(a["CA"], h["CA"]), distance(a["CA"], s["CA"]), distance(h["CA"], s["CA"])],
        "cb": [distance(a["CB"], h["CB"]), distance(a["CB"], s["CB"]), distance(h["CB"], s["CB"])],
    }


def triad_points(residues, his, acid, ser):
    return [residues[key][atom] for key in (his, acid, ser) for atom in ("CA", "CB")]


def mirror_check(query, structures, reports, set_of):
    """For every structure of the query's positive and control sets: its hydrogen-bonded triad,
    how well that triad's CA and CB atoms superpose on the query's as they are ("proper") and
    after mirroring ("mirror"), and whether 3dgrep reported exactly that triad."""
    wanted = set(query["positives"]) | set(query.get("control", []))
    entry_of = {e["id"]: e for e in structures}
    query_residues = read_atoms(os.path.join(HERE, entry_of[query["structure"]]["path"]))
    numbers = [selector.split(":") for selector in query["residues"].split(",")]
    keys = []
    for (chain, number), name in zip(numbers, query["expect"]):
        keys.append((chain, number, name))
    reference = triad_points(query_residues, keys[0], keys[1], keys[2])
    asked = key_geometry(query_residues, keys[0], keys[1], keys[2])
    reported = {}
    for variant, report in reports.items():
        for hit in report["hits"]:
            reported.setdefault((variant, structure_of(hit), mapping_text(hit)), hit["rmsd"])
    rows = []
    for entry in structures:
        if entry["set"] not in wanted:
            continue
        residues = read_atoms(os.path.join(HERE, entry["path"]))
        triad = catalytic_triad(residues)
        row = {"id": entry["id"], "set": entry["set"], "triad": None}
        if triad is not None:
            points = triad_points(residues, triad["his"], triad["acid"], triad["ser"])
            mirrored = [(-p[0], p[1], p[2]) for p in points]
            mapping = " ".join(label_of(k) for k in (triad["his"], triad["acid"], triad["ser"]))
            row.update({
                "triad": mapping,
                "acid": triad["acid"][2],
                "ser_his": triad["ser_his"],
                "acid_his": triad["acid_his"],
                "geometry": key_geometry(residues, triad["his"], triad["acid"], triad["ser"]),
                "proper": superposed_rmsd(points, reference),
                "mirror": superposed_rmsd(mirrored, reference),
                "reported": {variant: reported.get((variant, entry["id"], mapping)) for variant in reports},
            })
        rows.append(row)
    return {"query": asked, "rows": rows}


# ── distance-window sweep ────────────────────────────────────────────────────────────────────

def default_max_dist():
    """The `--max-dist` an index gets when none is given, read from `3dgrep index --help`."""
    text = " ".join(run([BINARY, "index", "--help"])["stdout"].split())
    found = re.search(r"--max-dist\b.*?\[default: ([0-9.]+)\]", text)
    return float(found.group(1)) if found else None


def sweep(max_dists, queries, path_of, set_of):
    """Indexes the corpus with other `--max-dist` windows and runs every query twice."""
    rows = []
    for max_dist in max_dists:
        out = os.path.join(TMP, f"sweep_{max_dist}.3dg")
        built = build_index(out, ["--max-dist", str(max_dist)])
        row = {"max_dist": max_dist, "index": built, "queries": {}}
        for query in queries:
            cmd = query_cmd(out, query, path_of[query["structure"]], [])
            run(cmd)
            done = run(cmd)  # the second run: the index pages it needs are in memory by now
            if done["code"] not in (0, 1):
                # A motif wider than the window cannot be asked of this index at all.
                row["queries"][query["name"]] = {"error": first_line(done["stderr"])}
                continue
            report = json.loads(done["stdout"])
            scored = evaluate(query, report, set_of)
            row["queries"][query["name"]] = {
                "tp": scored["tp"], "fp": scored["fp"], "positives": scored["positives"],
                "search_ms": report["elapsed_ms"], "by_set": {name: [s["found"], s["members"]]
                                                              for name, s in scored["by_set"].items()},
            }
        os.remove(out)
        rows.append(row)
    return rows


# ── optional external baselines ──────────────────────────────────────────────────────────────

def flat_copy(structures):
    """A flat folder of links to the corpus files, for tools that do not walk subfolders."""
    flat = os.path.join(TMP, "flat")
    shutil.rmtree(flat, ignore_errors=True)
    os.makedirs(flat)
    for entry in structures:
        os.symlink(os.path.join(HERE, entry["path"]), os.path.join(flat, entry["id"] + ".cif"))
    return flat


def ids_in_output(text, known, column):
    """Corpus ids named in column `column` of a tab-separated tool output, in order."""
    out = []
    for line in text.splitlines():
        cells = line.split("\t")
        if line.startswith("#") or len(cells) <= column:
            continue
        stem = os.path.basename(cells[column].strip()).split(".")[0].split("_")[0].upper()
        if stem in known and stem not in out:
            out.append(stem)
    return out


def score_ids(ids, query, set_of):
    positive_sets, control_sets = set(query["positives"]), set(query.get("control", []))
    positives = {sid for sid, name in set_of.items() if name in positive_sets}
    ranked = [sid for sid in ids if set_of.get(sid) not in control_sets]
    tp = sum(1 for sid in ranked if sid in positives)
    by_set = {}
    for name in query["positives"]:
        members = [sid for sid in positives if set_of[sid] == name]
        by_set[name] = [sum(1 for sid in members if sid in ranked), len(members)]
    return {"retrieved": len(ranked), "tp": tp, "fp": len(ranked) - tp, "positives": len(positives),
            "precision": tp / len(ranked) if ranked else 0.0,
            "recall": tp / len(positives) if positives else 0.0, "by_set": by_set}


SELECTOR = re.compile(r"^(.+?):(?:[A-Z0-9]{3})?(-?\d+)[A-Za-z]?$")


def folddisco_residues(labels):
    """`A:HIS57` or `A:57` -> `A57`, the form Folddisco's `-q` takes."""
    out = []
    for label in labels:
        found = SELECTOR.match(label)
        if found:
            out.append(found.group(1) + found.group(2))
    return ",".join(out)


def external_baselines(structures, queries, measured, path_of, set_of):
    """Runs Folddisco and Foldseek when they are installed. Nothing here is needed for the
    3dgrep numbers; a tool that fails is reported, not fatal."""
    tools = {name: shutil.which(name) for name in ("folddisco", "foldseek")}
    out = {"found": tools, "runs": []}
    if not any(tools.values()):
        return out
    flat = flat_copy(structures)
    known = set(set_of)
    threads = str(os.cpu_count() or 1)
    if tools["folddisco"]:
        work = os.path.join(TMP, "folddisco")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        index = os.path.join(work, "index")
        built = run([tools["folddisco"], "index", "-p", flat, "-i", index, "-t", threads])
        out["folddisco_index"] = {"code": built["code"], "wall_s": built["wall_s"], "peak_rss": built["peak_rss"],
                                  "bytes": sum(os.path.getsize(os.path.join(work, f)) for f in os.listdir(work)),
                                  "error": first_line(built["stderr"]) if built["code"] != 0 else ""}
        for query in queries:
            residues = folddisco_residues(measured[query["name"]]["exact"]["residues"])
            done = run([tools["folddisco"], "query", "-p", path_of[query["structure"]], "-q", residues,
                        "-i", index, "-t", threads])
            entry = {"tool": "folddisco", "query": query["name"], "code": done["code"], "wall_s": done["wall_s"],
                     "command": f"folddisco query -p {rel(path_of[query['structure']])} -q {residues} -i INDEX"}
            if done["code"] == 0:
                entry.update(score_ids(ids_in_output(done["stdout"], known, 0), query, set_of))
            else:
                entry["error"] = first_line(done["stderr"])
            out["runs"].append(entry)
    if tools["foldseek"]:
        work = os.path.join(TMP, "foldseek")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        seen = set()
        for query in queries:
            if query["structure"] in seen:
                continue
            seen.add(query["structure"])
            table = os.path.join(work, query["structure"] + ".m8")
            done = run([tools["foldseek"], "easy-search", path_of[query["structure"]], flat, table,
                        os.path.join(work, "tmp"), "--threads", threads])
            entry = {"tool": "foldseek", "query": query["name"], "code": done["code"], "wall_s": done["wall_s"],
                     "command": f"foldseek easy-search {rel(path_of[query['structure']])} CORPUS OUT.m8 TMP"}
            if done["code"] == 0 and os.path.exists(table):
                with open(table, "r", encoding="utf-8", errors="replace") as handle:
                    entry.update(score_ids(ids_in_output(handle.read(), known, 1), query, set_of))
            else:
                entry["error"] = first_line(done["stderr"])
            out["runs"].append(entry)
    return out


# ── the report ───────────────────────────────────────────────────────────────────────────────

def ms(value):
    return f"{value:.1f}" if value >= 100 else f"{value:.2f}"


def pct(value):
    return f"{100.0 * value:.0f}%"


def mib(value):
    return f"{value / MIB:.1f}"


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(" --- " for _ in header) + "|"]
    out += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return out


def kept_tuning_log():
    """The hand-written block of the existing RESULTS.md, markers included."""
    try:
        with open(RESULTS, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        text = ""
    start, end = text.find(LOG_BEGIN), text.find(LOG_END)
    if start < 0 or end < start:
        return LOG_BEGIN + "\n\n_No entries yet._\n\n" + LOG_END
    return text[start:end + len(LOG_END)]


def index_rows(indexes):
    rows = []
    for label, key in (("default", "default"), ("`--groups`", "groups")):
        i = indexes.get(key)
        if i is None:
            continue
        rows.append([label, i["structures"], f"{i['residues']:,}", f"{i['triplets']:,}",
                     f"{mib(i['bytes'])} MiB", f"{i['mib_per_structure']:.2f}",
                     f"{i['wall_s']:.2f} s", f"{mib(i['peak_rss'])} MiB"])
    return table(["index", "structures", "residues", "triplets", "`.3dg` size", "MiB / structure",
                  "wall time", "peak RSS"], rows)


def latency_rows(queries, measured):
    rows = []
    for query in queries:
        for key, what, _, _, timed in variants_of(query):
            m = measured[query["name"]][key]
            c = m["counters"]
            if timed and "warm" in m:
                w = m["warm"]
                cells = [ms(w["process_ms"]["mean"]), ms(w["process_ms"]["p50"]), ms(w["process_ms"]["p95"]),
                         ms(w["search_ms"]["p50"]), ms(w["search_ms"]["p95"])]
            else:
                cells = ["-", "-", "-", "-", "-"]
            rows.append([f"`{query['name']}`", what, len(m["residues"]), ms(m["first"]["process_ms"]),
                         ms(m["first"]["search_ms"])] + cells +
                        [f"{c['probes']:,}", f"{c['seeds']:,}" + (" (cap)" if c["truncated"] else ""),
                         c["voted_structures"], f"{c['candidates']:,}", c["total_hits"]])
    return table(["query", "variant", "residues", "first: process ms", "first: search ms",
                  "warm process mean", "p50", "p95", "warm search p50", "p95", "probes", "seeds",
                  "structures voted", "alignments scored", "hits"], rows)


def accuracy_rows(queries, scored):
    rows = []
    for query in queries:
        for key, what, _, _, _ in variants_of(query):
            s = scored[query["name"]][key]
            rows.append([f"`{query['name']}`", what, f"{s['tp']}/{s['positives']}", s["fp"],
                         pct(s["precision"]), pct(s["recall"]), pct(s["recall_without_query"]),
                         f"{s['f1']:.2f}", f"{s['precision_at_k']:.2f} (K={s['k']})",
                         f"{s['average_precision']:.2f}"])
    return table(["query", "variant", "positives found", "other structures hit", "precision", "recall",
                  "recall without the query's own structure", "F1", "precision@K", "average precision"], rows)


def rmsd_text(stats):
    if stats is None:
        return "-"
    return f"{stats['min']:.3f} / {stats['median']:.3f} / {stats['max']:.3f}"


def other_text(other):
    if other is None:
        return "none"
    return f"{other['id']} at {other['rmsd']:.3f} Å ({other['mapping']})"


def triad_section(query, scored, mirror, set_title):
    s = scored["exact"]
    out = ["## Serine protease triad", "",
           f"`3dgrep query bench/bench.3dg -s {query['structure']}.cif -r {query['residues']}` "
           "(Streptomyces griseus trypsin, His57 / Asp102 / Ser195). Positives: every structure of the "
           "PA and SB clan sets. The SC clan set is a control and is counted in neither precision nor recall.",
           ""]
    rows = []
    for key, label in (("exact", "default (`--max-rmsd 1.5`)"), ("rmsd1", "`--max-rmsd 1.0`"), ("group", "`--group`")):
        v = scored[key]
        pa, sb = v["by_set"]["serine_pa"], v["by_set"]["serine_sb"]
        rows.append([label, f"{pa['found']}/{pa['members']}", f"{sb['found']}/{sb['members']}",
                     rmsd_text(pa["rmsd"]), rmsd_text(sb["rmsd"]), v["fp"], pct(v["precision"]),
                     pct(v["recall"]), f"{v['f1']:.2f}", other_text(v["lowest_rmsd_other"])])
    out += table(["options", "PA clan found", "SB clan found (convergent)", "PA RMSD Å min / median / max",
                  "SB RMSD Å min / median / max", "other structures hit", "precision", "recall", "F1",
                  "lowest-RMSD hit outside the positives"], rows)
    out += ["", "Best hit of each positive structure (default options):", ""]
    out += table(["structure", "set", "RMSD Å", "hits", "residues matched"],
                 [[p["id"], p["set"], f"{p['rmsd']:.3f}" if p["rmsd"] is not None else "missed", p["hits"],
                   p["mapping"]] for p in s["per_structure"]])
    if s["false_positives"]:
        out += ["", "Structures outside the positive sets with a hit (default options):", ""]
        out += table(["structure", "set", "RMSD Å", "residues matched"],
                     [[f["id"], f["set"], f"{f['rmsd']:.3f}", f["mapping"]] for f in s["false_positives"]])
    out += ["", "### The α/β-hydrolase control and the handedness of the triad", "",
            "The catalytic triad of each structure was found again without 3dgrep, from side-chain "
            f"hydrogen bonds (Ser OG and an Asp/Glu carboxylate oxygen within {HBOND_REACH:.0f} Å of the two ring "
            "nitrogens of one His), and its six CA and CB atoms were superposed on the query's in this "
            "script: once as they are (*proper*: rotation and translation only, what 3dgrep allows) and once "
            "after mirroring them (*mirror*). The last two columns say whether 3dgrep reported exactly that "
            "triad and at what RMSD.", ""]
    asked = mirror["query"]
    out += ["The table also recomputes what 3dgrep's hash key is made of: the *volume* whose sign is the key's "
            "handedness bit, and how far the His-acid distances are from the query's "
            f"(CA-CA {asked['ca'][0]:.2f} Å, CB-CB {asked['cb'][0]:.2f} Å in {query['structure']}).", ""]
    rows = []
    for m in mirror["rows"]:
        if m["triad"] is None:
            rows.append([m["id"], m["set"], "no hydrogen-bonded triad found", "-", "-", "-", "-", "-", "-", "-"])
            continue
        shown = []
        for variant in ("exact", "group"):
            value = m["reported"].get(variant)
            shown.append(f"{value:.3f}" if value is not None else "no")
        g = m["geometry"]
        rows.append([m["id"], m["set"], m["triad"], f"{m['ser_his']:.2f} / {m['acid_his']:.2f}",
                     f"{m['proper']:.3f}", f"{m['mirror']:.3f}", f"{g['volume']:+.1f}",
                     f"{g['ca'][0] - asked['ca'][0]:+.2f} / {g['cb'][0] - asked['cb'][0]:+.2f}",
                     shown[0], shown[1]])
    out += table(["structure", "set", "triad (His, acid, Ser)", "Ser-His / acid-His H-bond Å", "proper RMSD Å",
                  "mirror RMSD Å", "handedness volume Å³", "His-acid CA-CA / CB-CB vs query Å",
                  "3dgrep exact", "3dgrep `--group`"], rows)
    out += [""] + mirror_summary(mirror, s)
    return out


def mirror_summary(mirror, scored):
    asked = mirror["query"]
    both = abs(asked["volume"]) <= asked["margin"]
    lines = [f"- Query triad: handedness volume {asked['volume']:+.1f} Å³; at the default tolerance a query looks "
             f"up both signs when its volume is within {asked['margin']:.1f} Å³ of zero, so this query "
             + ("**probes both hands** and the handedness bit excludes nothing." if both
                else "probes its own hand only.")]
    sign = 1.0 if asked["volume"] > 0 else -1.0
    for name in ("serine_pa", "serine_sb", "hydrolase_sc"):
        rows = [m for m in mirror["rows"] if m["set"] == name and m["triad"] is not None]
        if not rows:
            continue
        proper = [m["proper"] for m in rows]
        mirrored = [m["mirror"] for m in rows]
        volumes = [m["geometry"]["volume"] for m in rows]
        shift = [m["geometry"]["ca"][0] - asked["ca"][0] for m in rows]
        same = sum(1 for v in volumes if v * sign > 0)
        better = sum(1 for m in rows if m["mirror"] < m["proper"])
        lines.append(f"- `{name}` ({len(rows)} triads): proper RMSD {min(proper):.2f}-{max(proper):.2f} Å "
                     f"(median {statistics.median(proper):.2f}), mirror RMSD {min(mirrored):.2f}-{max(mirrored):.2f} Å "
                     f"(median {statistics.median(mirrored):.2f}); the mirror image fits better in {better} of "
                     f"{len(rows)}. Handedness volume {min(volumes):+.1f} to {max(volumes):+.1f} Å³: the same sign "
                     f"as the query in {same} of {len(rows)}. His-acid CA-CA distance {min(shift):+.2f} to "
                     f"{max(shift):+.2f} Å from the query's.")
    agree = [abs(m["proper"] - m["reported"]["exact"]) for m in mirror["rows"]
             if m["triad"] is not None and m["reported"].get("exact") is not None]
    if agree:
        lines.append(f"- Where 3dgrep reported the same triad ({len(agree)} structures), its RMSD and the one "
                     f"computed here differ by at most {max(agree):.4f} Å.")
    controls = scored["controls"]
    hit = [c for c in controls if c["hits"]]
    lines.append(f"- Control structures with any hit at default options: {len(hit)} of {len(controls)}"
                 + ("".join(f"; {c['id']}: {c['hits']} hit(s), best {c['best']['rmsd']:.3f} Å on {c['best']['mapping']}"
                            for c in hit)) + ".")
    return lines


def finger_section(queries, scored):
    out = ["## Cys2His2 zinc finger", ""]
    for query in queries:
        s = scored[query["name"]]["exact"]
        z = s["by_set"]["zinc_finger"]
        out += [f"### `{query['name']}`: `-s {query['structure']}.cif -r {query['residues']}` "
                f"({' '.join(query['expect'])})", "",
                f"- zinc-finger structures found: **{s['tp']}/{s['positives']}**; other structures hit: {s['fp']}; "
                f"precision {pct(s['precision'])}, recall {pct(s['recall'])}, F1 {s['f1']:.2f}",
                f"- best-hit RMSD of the positives (min / median / max): {rmsd_text(z['rmsd'])} Å",
                f"- lowest-RMSD hit outside the positives: {other_text(s['lowest_rmsd_other'])}",
                f"- missed: {', '.join(z['missed']) if z['missed'] else 'none'}", ""]
        out += table(["structure", "sites found", "best RMSD Å"],
                     [[p["id"], p["hits"], f"{p['rmsd']:.3f}" if p["rmsd"] is not None else "missed"]
                      for p in s["per_structure"]])
        out.append("")
    return out


def pocket_section(queries, scored, measured):
    out = ["## Kinase ligand pockets", "",
           "`--ligand HET` takes every residue with an atom within 5 Å of the ligand as the motif. A pocket "
           "of 28 or 29 residues is never conserved whole across a family, so a hit may match part of it: "
           "`--coverage` is the smallest share of the motif a hit must match (default 0.3 with `--ligand`), "
           "and hits are ordered by the number of residues matched, then by RMSD. Positives: the 20 "
           "protein-kinase structures.", ""]
    for query in queries:
        name = query["name"]
        size = len(measured[name]["exact"]["residues"])
        out += [f"### `{name}`: `-s {query['structure']}.cif --ligand {query['ligand']}` ({size} residues)", ""]
        rows = []
        for key, what, _, _, _ in variants_of(query):
            s = scored[name][key]
            m = measured[name][key]
            search = m["warm"]["search_ms"]["p50"] if "warm" in m else m["first"]["search_ms"]
            rows.append([what, f"{s['tp']}/{s['positives']}", s["fp"], pct(s["precision"]), pct(s["recall"]),
                         f"{s['f1']:.2f}", f"{s['precision_at_k']:.2f}", f"{s['average_precision']:.2f}",
                         s["best_matched_other"], ms(search)])
        out += table(["variant", "kinases found", "other structures hit", "precision", "recall", "F1",
                      "precision@20", "average precision", "most residues matched by a non-kinase",
                      "search ms"], rows)
        out += ["", "Residues matched by the best hit of each kinase (from the `--coverage 0.1` runs), against "
                "the non-kinases:", ""]
        rows = []
        for key, label in (("exact_rank", "exact"), ("group_rank", "`--group`")):
            s = scored[name][key]
            kinases = sorted(s["per_structure"], key=lambda p: (-p["matched"], p["id"]))
            rows.append([label, ", ".join(f"{p['id']} {p['matched']}" for p in kinases),
                         ", ".join(f"{k} residues: {v}" for k, v in s["matched_histogram_other"].items())])
        out += table(["types", "kinases: residues matched", "non-kinase structures by residues matched"], rows)
        out.append("")
    return out


def swept_cell(result):
    if "error" in result:
        return "refused: " + result["error"].replace("3dgrep: ", "")
    return f"{result['tp']}/{result['positives']} (+{result['fp']}), {ms(result['search_ms'])} ms"


def sweep_section(rows, queries, indexes, scored, measured):
    out = ["## Distance window against index size", "",
           "`3dgrep index --max-dist D` stores triplets whose three CA-CA distances are at most D + 1.5 Å, and a "
           "query takes its triangles from pairs at most D apart. Each row is a fresh index of the same corpus "
           "(exact keys only); the search time is that of a second run of the query (warm p50 for the default "
           "row). A query whose residues are all further apart than D is refused.", ""]
    names = [q["name"] for q in queries]
    body = []
    for row in rows:
        i = row["index"]
        body.append([f"{row['max_dist']}", f"{i['triplets']:,}", f"{mib(i['bytes'])} MiB", f"{i['wall_s']:.2f} s",
                     f"{mib(i['peak_rss'])} MiB"] +
                    [swept_cell(row["queries"][n]) for n in names])
    base = indexes.get("default")
    if base is not None:
        default = default_max_dist()
        body.append([f"**{default:g} (default)**" if default else "default", f"{base['triplets']:,}",
                     f"{mib(base['bytes'])} MiB", f"{base['wall_s']:.2f} s", f"{mib(base['peak_rss'])} MiB"] +
                    [f"{scored[n]['exact']['tp']}/{scored[n]['exact']['positives']} (+{scored[n]['exact']['fp']}), "
                     f"{ms(measured[n]['exact']['warm']['search_ms']['p50'] if 'warm' in measured[n]['exact'] else measured[n]['exact']['first']['search_ms'])} ms"
                     for n in names])
    body.sort(key=lambda cells: float(re.sub(r"[^0-9.]", "", cells[0]) or 0))
    out += table(["`--max-dist` Å", "triplets", "index size", "build", "peak RSS"] +
                 [f"`{n}`: positives found (+ others), search" for n in names], body)
    out.append("")
    return out


def baseline_section(external):
    out = ["## External baselines (optional)", ""]
    found = external["found"]
    if not any(found.values()):
        out += ["Neither `folddisco` nor `foldseek` was on `PATH` when this report was written, so no "
                "head-to-head table was produced and **the code that runs them has never met the real tools**: "
                "it was run once against stand-in scripts that print output in the shape the runner expects, "
                "which shows the plumbing works, not that the command lines and the output parsing, written "
                "from the tools' documentation, are right.",
                "",
                "To add the comparison, install either tool (Folddisco: <https://github.com/steineggerlab/folddisco>, "
                "Foldseek: <https://github.com/steineggerlab/foldseek>), make sure `folddisco` or `foldseek` is on "
                "`PATH`, and run:", "",
                "    python3 -I bench/run_benchmark.py --skip-build --reuse-index", "",
                "The runner then links the corpus into one flat folder (`bench/tmp/flat/`), builds a Folddisco "
                "index of it and sends each query's residues to `folddisco query -q` (for the ligand queries, "
                "the pocket residues 3dgrep derived), and searches the corpus with `foldseek easy-search` using "
                "each query's whole structure. Foldseek compares folds, not motifs, so it is the baseline for "
                "\"same fold\", not for \"same site in another fold\".", ""]
        return out
    out.append("Tools found: " + ", ".join(f"`{name}` at `{path}`" for name, path in found.items() if path) + ".")
    out.append("")
    if "folddisco_index" in external:
        i = external["folddisco_index"]
        out += [f"Folddisco index: exit status {i['code']}, {i['wall_s']:.2f} s, peak RSS {mib(i['peak_rss'])} MiB, "
                f"{mib(i['bytes'])} MiB on disk. {i['error']}", ""]
    rows = []
    for r in external["runs"]:
        if "error" in r:
            rows.append([r["tool"], f"`{r['query']}`", f"failed (exit {r['code']}): {r['error']}", "-", "-", "-", "-",
                         f"{r['wall_s']:.2f}"])
        else:
            sets = ", ".join(f"{name} {a}/{b}" for name, (a, b) in r["by_set"].items())
            rows.append([r["tool"], f"`{r['query']}`", f"{r['tp']}/{r['positives']}", r["fp"], pct(r["precision"]),
                         pct(r["recall"]), sets, f"{r['wall_s']:.2f}"])
    out += table(["tool", "query", "positives found", "other structures hit", "precision", "recall", "by set",
                  "wall s"], rows)
    out.append("")
    return out


def write_report(data):
    manifest, queries = data["manifest"], data["manifest"]["queries"]
    scored, measured, indexes = data["scored"], data["measured"], data["indexes"]
    env = data["environment"]
    by_name = {q["name"]: q for q in queries}
    counts = {}
    for entry in manifest["structures"]:
        counts[entry["set"]] = counts.get(entry["set"], 0) + 1
    lines = ["# 3dgrep benchmark results", "",
             "Written by `python3 -I bench/run_benchmark.py`; do not edit outside the last section, the next run "
             "replaces everything else. Raw numbers: `bench/results.json` (not tracked).", "",
             f"- date: {env['date']}",
             f"- machine: {env['machine']}, {env['cpus']} logical CPUs; Python {env['python']}",
             f"- 3dgrep {env['version']}, built in release mode with {env['blood'] or 'blood (version not read)'}",
             f"- corpus: {len(manifest['structures'])} structures from the RCSB PDB, pinned by SHA-256 in "
             "`bench/manifest.json`: " + ", ".join(f"{name} {n}" for name, n in counts.items()),
             "", "## Headline", ""]
    triad, z4, z3 = scored["serine_triad"]["exact"], scored["zinc_finger_4"]["exact"], scored["zinc_finger_3"]["exact"]
    pa, sb = triad["by_set"]["serine_pa"], triad["by_set"]["serine_sb"]
    head = []
    if "default" in indexes:
        i = indexes["default"]
        head.append(["index, default", f"{mib(i['bytes'])} MiB ({i['mib_per_structure']:.2f} MiB / structure), "
                     f"built in {i['wall_s']:.2f} s, peak RSS {mib(i['peak_rss'])} MiB"])
    if "groups" in indexes:
        i = indexes["groups"]
        head.append(["index, `--groups`", f"{mib(i['bytes'])} MiB ({i['mib_per_structure']:.2f} MiB / structure), "
                     f"built in {i['wall_s']:.2f} s, peak RSS {mib(i['peak_rss'])} MiB"])

    def lat(name, key="exact"):
        w = measured[name][key]["warm"]
        return (f"search p50 {ms(w['search_ms']['p50'])} ms, p95 {ms(w['search_ms']['p95'])} ms; "
                f"whole process p50 {ms(w['process_ms']['p50'])} ms, p95 {ms(w['process_ms']['p95'])} ms")

    head.append(["serine triad (1SGT)", f"PA clan {pa['found']}/{pa['members']}, SB clan (convergent) "
                 f"{sb['found']}/{sb['members']}; precision {pct(triad['precision'])}, recall {pct(triad['recall'])}, "
                 f"F1 {triad['f1']:.2f}; {lat('serine_triad')}"])
    head.append(["zinc finger, 4 residues (1G2F)", f"{z4['tp']}/{z4['positives']} found, {z4['fp']} other structures; "
                 f"precision {pct(z4['precision'])}, recall {pct(z4['recall'])}; {lat('zinc_finger_4')}"])
    head.append(["zinc finger, 3 residues (1G2F)", f"{z3['tp']}/{z3['positives']} found, {z3['fp']} other structures; "
                 f"precision {pct(z3['precision'])}, recall {pct(z3['recall'])}; {lat('zinc_finger_3')}"])
    for name, title in (("kinase_imatinib", "kinase pocket, 1IEP + STI"), ("kinase_atp", "kinase pocket, 1ATP + ATP")):
        for key, label in (("exact", "exact"), ("group", "`--group`")):
            s = scored[name][key]
            rank = scored[name][key + "_rank"]
            head.append([f"{title}, {label}", f"{s['tp']}/{s['positives']} kinases, {s['fp']} other structures; "
                         f"precision {pct(s['precision'])}, recall {pct(s['recall'])}; precision@20 of the ranking "
                         f"{rank['precision_at_k']:.2f}; {lat(name, key)}"])
    lines += table(["", "result"], head)
    lines += ["", "## How to read the numbers", "",
              "- **Truth** is annotation, not 3dgrep: a structure belongs to a set when its CATH superfamily or "
              "Pfam family says so (`bench/fetch_benchmark.py`). A structure is *found* when it has at least one "
              "hit. Precision = positives found / all structures with a hit; recall = positives found / "
              "positives. Control structures are left out of both.",
              "- Each query's own structure is in the corpus and is one of its positives; the column \"recall "
              "without the query's own structure\" leaves it out.",
              "- **precision@K** ranks structures by their first hit in 3dgrep's order and takes K = the number "
              "of positives.",
              "- **process** time is the whole `3dgrep query` process, measured from outside: it includes "
              "starting up, mapping the index file and parsing the query structure. **search** time is 3dgrep's "
              "own timer around the search. The index is memory-mapped, so the **first** run of a command also "
              "pays for reading the index pages it touches from disk, as far as they are not in the operating "
              "system's file cache; that cache was not emptied (it needs root), so \"first\" is a lower bound "
              "of a cold start, not a measurement of one.",
              f"- Warm figures are over {data['warm']} runs; with so few, p95 (nearest rank) is the slowest run.",
              "- Peak RSS is `ru_maxrss` of the one child process, from `wait4`.",
              "- The default pocket coverage (0.3) and the seed budget were chosen while looking at this same "
              "corpus (see the last section), so the kinase numbers are a fit to it, not a held-out test.",
              "", "## Indexing", ""]
    if indexes:
        lines += index_rows(indexes)
        for key in ("default", "groups"):
            if key in indexes:
                lines += ["", f"    {indexes[key]['command']}"]
                for line in indexes[key]["skipped"]:
                    lines.append(f"    {line}")
    else:
        lines.append("Not measured in this run (`--reuse-index` and no earlier measurement).")
    lines += ["", "## Query latency and work done", ""]
    lines += latency_rows(queries, measured)
    lines += ["", "## Retrieval accuracy", ""]
    lines += accuracy_rows(queries, scored)
    lines += [""]
    lines += triad_section(by_name["serine_triad"], scored["serine_triad"], data["mirror"], None)
    lines += [""]
    lines += finger_section([by_name["zinc_finger_4"], by_name["zinc_finger_3"]], scored)
    lines += pocket_section([by_name["kinase_imatinib"], by_name["kinase_atp"]], scored, measured)
    if data.get("sweep"):
        lines += sweep_section(data["sweep"], queries, indexes, scored, measured)
    lines += baseline_section(data["external"])
    lines += ["## Findings and tuning log", "", kept_tuning_log(), ""]
    with open(RESULTS, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


# ── main ─────────────────────────────────────────────────────────────────────────────────────

def load_fetch_helpers():
    """bench/fetch_benchmark.py as a module, for its query checks (`-I` keeps the script's folder
    off the import path, so it is loaded by file name)."""
    spec = importlib.util.spec_from_file_location("fetch_benchmark", os.path.join(HERE, "fetch_benchmark.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def machine_text():
    text = f"{platform.system()} {platform.release()} {platform.machine()}"
    if sys.platform == "darwin":
        brand = tool_version(["sysctl", "-n", "machdep.cpu.brand_string"])
        if brand:
            text += f", {brand}"
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-build", action="store_true", help="use the 3dgrep binary as it is")
    parser.add_argument("--reuse-index", action="store_true",
                        help="keep bench/bench.3dg and bench/bench_groups.3dg if they exist")
    parser.add_argument("--warm", type=int, default=10, help="warm runs per timed query (default 10)")
    parser.add_argument("--sweep", action="store_true",
                        help="also index with the other --max-dist windows of --sweep-windows")
    parser.add_argument("--sweep-windows", default="10,14", help="windows of --sweep, in Å (default 10,14)")
    parser.add_argument("--no-external", action="store_true", help="do not look for folddisco / foldseek")
    args = parser.parse_args()

    with open(MANIFEST, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    structures, queries = manifest["structures"], manifest["queries"]
    path_of = {e["id"]: os.path.join(HERE, e["path"]) for e in structures}
    set_of = {e["id"]: e["set"] for e in structures}
    missing = [sid for sid, path in path_of.items() if not os.path.exists(path)]
    if missing:
        sys.exit(f"{len(missing)} structure files are missing: run `python3 -I bench/fetch_benchmark.py` first")
    fetch = load_fetch_helpers()
    for query in queries:
        problems = fetch.check_query(query, path_of[query["structure"]])
        if problems:
            sys.exit("the corpus does not hold what a query names: " + "; ".join(problems))
    print(f"corpus: {len(structures)} structures; every query names residues or a ligand that is there")

    os.makedirs(TMP, exist_ok=True)
    blood = find_blood()
    built = {"blood": tool_version([blood, "--version"]) if blood else ""}
    if not args.skip_build:
        built = build_release()
        print(f"built 3dgrep in {built['wall_s']:.1f} s")
    if not os.path.exists(BINARY):
        sys.exit("no 3dgrep binary at " + BINARY)

    earlier = {}
    if os.path.exists(RAW):
        try:
            with open(RAW, "r", encoding="utf-8") as handle:
                earlier = json.load(handle)
        except (OSError, ValueError):
            earlier = {}
    indexes = {}
    for key, out, extra in (("default", INDEX, []), ("groups", INDEX_GROUPS, ["--groups"])):
        if args.reuse_index and os.path.exists(out):
            if key in earlier.get("indexes", {}):
                indexes[key] = earlier["indexes"][key]
            print(f"index {rel(out)}: reused")
            continue
        indexes[key] = build_index(out, extra)
        i = indexes[key]
        print(f"index {rel(out)}: {i['structures']} structures, {i['triplets']:,} triplets, "
              f"{mib(i['bytes'])} MiB in {i['wall_s']:.2f} s, peak RSS {mib(i['peak_rss'])} MiB")

    measured, scored, reports = {}, {}, {}
    for query in queries:
        name = query["name"]
        measured[name], scored[name], reports[name] = {}, {}, {}
        for key, _, index, extra, timed in variants_of(query):
            cmd = query_cmd(index, query, path_of[query["structure"]], extra)
            report, timing = measure(cmd, args.warm if timed else 0)
            measured[name][key] = timing
            scored[name][key] = evaluate(query, report, set_of)
            reports[name][key] = report
            s = scored[name][key]
            print(f"{name} [{key}]: {s['tp']}/{s['positives']} positives, {s['fp']} others, "
                  f"search {ms(timing['first']['search_ms'])} ms")

    triad = next(q for q in queries if q["name"] == "serine_triad")
    mirror = mirror_check(triad, structures, reports["serine_triad"], set_of)
    windows = [w for w in args.sweep_windows.split(",") if w]
    swept = sweep(windows, queries, path_of, set_of) if args.sweep else earlier.get("sweep", [])
    external = ({"found": {"folddisco": None, "foldseek": None}, "runs": []} if args.no_external
                else external_baselines(structures, queries, measured, path_of, set_of))

    data = {
        "environment": {"date": time.strftime("%Y-%m-%d"), "machine": machine_text(), "cpus": os.cpu_count(),
                        "python": platform.python_version(), "version": tool_version([BINARY, "--version"]),
                        "blood": built["blood"]},
        "warm": args.warm,
        "indexes": indexes,
        "measured": measured,
        "scored": scored,
        "mirror": mirror,
        "sweep": swept,
        "external": external,
    }
    with open(RAW, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    data["manifest"] = manifest
    write_report(data)
    print(f"wrote {rel(RESULTS)} and {rel(RAW)}")


if __name__ == "__main__":
    main()
