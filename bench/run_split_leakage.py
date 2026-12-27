#!/usr/bin/env python3
"""3D active-site leakage across train/test splits, measured with `3dgrep audit-split`.

    python3 -I bench/run_split_leakage.py                 # everything
    python3 -I bench/run_split_leakage.py --only report   # rewrite the report from the raw results

The question: when a set of enzyme and ligand-bound structures is split so that no test protein
has a training protein of 30 % sequence identity or more, or so that no test protein shares a
fold with a training protein, how many binding sites of the test set still have a 3D near-copy
in the training set?

Steps (each keeps its result in bench/split_leakage.json):

    cluster   one sequence per chain of the 1,000 structures of bench/mcsa_manifest.json;
              MMseqs2 all against all (sequence identity) and Foldseek all against all
              (TM-score); structures joined into groups that a split must keep together
    audit     three ways of splitting, each as five folds so that every structure is a test
              structure exactly once: at random, sequence-disjoint, fold-disjoint. For every
              fold the training structures are indexed with `3dgrep index` and the test
              structures audited with `3dgrep audit-split --json`: ligand pockets at three
              thresholds, and the catalytic sites of the M-CSA reference structures
    report    bench/tmp/SPLIT_LEAKAGE_first_pass.md (bench/SPLIT_LEAKAGE.md is the holo study's now)

No network access: MMseqs2 comes from bench/fetch_mmseqs.py, Foldseek from the earlier comparison.
Standard library only. The temporary folders of MMseqs2 and Foldseek hold a symbolic link, which
`blood check` refuses inside the package, so everything temporary lives outside it and is
removed at the end.
"""

import argparse
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GREP3D = os.path.join(ROOT, "3dgrep")
MMSEQS = os.path.join(HERE, "bin", "mmseqs", "bin", "mmseqs")
FOLDSEEK = os.path.join(HERE, "bin", "foldseek", "bin", "foldseek")
MANIFEST = os.path.join(HERE, "mcsa_manifest.json")
RAW = os.path.join(HERE, "split_leakage.json")
# bench/SPLIT_LEAKAGE.md now belongs to the holo study (bench/run_holo_leakage_study.py); this first
# pass keeps its own report beside the other untracked benchmark output.
REPORT = os.path.join(HERE, "tmp", "SPLIT_LEAKAGE_first_pass.md")

THREADS = 12
FOLDS = 5
# Two structures belong together in a sequence-disjoint split when any two of their chains align
# with at least this identity (MMseqs2, E-value at most SEQ_EVALUE, no coverage asked: the
# strict reading), and in a fold-disjoint split when, besides, any two of their chains reach
# this TM-score normalized by either chain (Foldseek, every pair aligned).
SEQ_IDENTITY = 0.30
SEQ_EVALUE = 1.0e-3
TM_SCORE = 0.5
# What is kept of the two all-against-all searches: pairs at or above these.
KEEP_IDENTITY = 0.20
KEEP_TM = 0.30
SCHEMES = [("random", "random"), ("sequence", "sequence-disjoint (< 30 % identity)"),
           ("fold", "fold-disjoint (TM-score < 0.5 and < 30 % identity)")]
# Share of a pocket's residues a training structure must match: the tool's default and two
# stricter ones. Everything else is the tool's default (at least 4 residues, 1.5 Å RMSD over CA,
# CB and functional tip, exact amino acids, ligands of 6 atoms or more that are not additives).
COVERAGES = [0.5, 0.7, 0.9]
# Added after the first run was read: every match that survived the fold-disjoint split had four
# or five residues, so the audit is run once more asking for six.
STRICT_MATCHED = 6
# Catalytic sites are three to six residues: every one must match.
NAMED_OPTIONS = ["--coverage", "1.0", "--min-residues", "3", "--min-matched", "3"]
EXTRA_SITES = [("1SGT", "A:57,A:102,A:195", "serine_triad_1SGT"), ("1G2F", "F:207,F:212,F:225,F:229", "zinc_finger_1G2F")]

BEGIN = "<!-- hand:summary:begin (written by hand; run_split_leakage.py keeps this block) -->"
END = "<!-- hand:summary:end -->"

AA = {"ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C", "GLN": "Q", "GLU": "E", "GLY": "G",
      "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P", "SER": "S",
      "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V", "MSE": "M", "SEC": "C", "PYL": "K"}


def run(cmd, env=None):
    full = dict(os.environ)
    full.update(env or {})
    started = time.perf_counter()
    done = subprocess.run(cmd, cwd=ROOT, env=full, stdin=subprocess.DEVNULL, capture_output=True)
    return {"code": done.returncode, "wall_s": time.perf_counter() - started,
            "stdout": done.stdout.decode("utf-8", "replace"), "stderr": done.stderr.decode("utf-8", "replace")}


def shown(cmd):
    return " ".join(os.path.relpath(word, ROOT) if os.path.isabs(word) and word.startswith(ROOT) else word for word in cmd)


def version_of(cmd):
    try:
        done = run(cmd)
    except OSError:
        return "not found"
    lines = (done["stdout"] or done["stderr"]).strip().splitlines()
    return lines[0].strip() if lines else "unknown"


# ── structures ───────────────────────────────────────────────────────────────────────────────

def read_structure(path):
    """({chain: one-letter sequence of the residues that have a CA}, {HET ids other than water})
    of the first model of an mmCIF file."""
    chains, seen, hets = {}, set(), set()
    columns, model = None, None
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].startswith("_atom_site."):
            i += 1
            continue
        columns = []
        while i < len(lines) and lines[i].startswith("_atom_site."):
            columns.append(lines[i].strip().split(".", 1)[1])
            i += 1
        at = {name: k for k, name in enumerate(columns)}
        chain_col = at.get("auth_asym_id", at.get("label_asym_id"))
        number_col = at.get("auth_seq_id", at.get("label_seq_id"))
        while i < len(lines) and lines[i] and lines[i][0] not in "#_" and not lines[i].startswith("loop_"):
            fields = lines[i].split()
            i += 1
            if len(fields) != len(columns):
                continue
            this_model = fields[at["pdbx_PDB_model_num"]] if "pdbx_PDB_model_num" in at else "1"
            model = model or this_model
            if this_model != model:
                continue
            comp = fields[at["label_comp_id"]]
            if fields[at["group_PDB"]] == "HETATM" and comp not in AA:
                if comp not in ("HOH", "DOD"):
                    hets.add(comp)
                continue
            if fields[at["label_atom_id"]].strip('"') != "CA":
                continue
            key = (fields[chain_col], fields[number_col], fields[at["pdbx_PDB_ins_code"]] if "pdbx_PDB_ins_code" in at else "?")
            if key in seen:
                continue
            seen.add(key)
            chains.setdefault(fields[chain_col], []).append(AA.get(comp, "X"))
        break
    return {chain: "".join(letters) for chain, letters in chains.items()}, hets


def place(source, target):
    """`source` at `target`: a hard link where the file system allows one, a copy otherwise."""
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def entry_of(name):
    """The structure a chain name of MMseqs2 or Foldseek belongs to: its first four letters."""
    return name[:4].upper()


# ── clustering ───────────────────────────────────────────────────────────────────────────────

def best_pairs(path, score_of, floor):
    """{(a, b): highest score} over the lines of a tab-separated search result, a < b."""
    best = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            a, b = entry_of(fields[0]), entry_of(fields[1])
            if a == b:
                continue
            score = score_of(fields)
            if score is None or score < floor:
                continue
            key = (a, b) if a < b else (b, a)
            if score > best.get(key, -1.0):
                best[key] = score
    return best


def components(ids, edges):
    parent = {sid: sid for sid in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    groups = {}
    for sid in sorted(ids):
        groups.setdefault(find(sid), []).append(sid)
    return sorted(groups.values(), key=lambda g: (-len(g), g[0]))


def step_cluster(log, data, scratch):
    with open(MANIFEST, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    entries = {e["id"]: e for e in manifest["structures"]}
    flat = os.path.join(scratch, "all")
    os.makedirs(flat)
    fasta = os.path.join(scratch, "chains.fasta")
    hets, chains, residues = {}, 0, 0
    with open(fasta, "w", encoding="utf-8") as out:
        for sid in sorted(entries):
            source = os.path.join(HERE, entries[sid]["path"])
            place(source, os.path.join(flat, sid + ".cif"))
            sequences, found = read_structure(source)
            hets[sid] = sorted(found)
            for chain, sequence in sorted(sequences.items()):
                if len(sequence) >= 10:
                    out.write(f">{sid}_{chain}\n{sequence}\n")
                    chains += 1
                    residues += len(sequence)
    log(f"  {len(entries)} structures, {chains} chains of 10 residues or more, {residues} residues")

    seq_out = os.path.join(scratch, "seq.m8")
    cmd = [MMSEQS, "easy-search", fasta, fasta, seq_out, os.path.join(scratch, "tmp_mmseqs"), "-s", "7.5",
           "-e", str(SEQ_EVALUE), "--max-seqs", "10000", "--threads", str(THREADS), "-v", "1",
           "--format-output", "query,target,fident,alnlen,qcov,tcov,evalue"]
    done = run(cmd)
    if done["code"] != 0:
        sys.exit("mmseqs failed: " + done["stderr"][-400:])
    seq_cmd, seq_s = shown(cmd).replace(scratch, "$TMP"), done["wall_s"]
    seq = best_pairs(seq_out, lambda f: float(f[2]), KEEP_IDENTITY)
    log(f"  MMseqs2: {seq_s:.0f} s, {sum(1 for v in seq.values() if v >= SEQ_IDENTITY)} pairs of structures at "
        f"{SEQ_IDENTITY:.0%} identity or more")

    fold_out = os.path.join(scratch, "fold.m8")
    cmd = [FOLDSEEK, "easy-search", flat, flat, fold_out, os.path.join(scratch, "tmp_foldseek"), "--exhaustive-search", "1",
           "-e", "10", "--max-seqs", "10000", "--threads", str(THREADS), "-v", "1",
           "--format-output", "query,target,fident,alntmscore,qtmscore,ttmscore,evalue"]
    done = run(cmd)
    if done["code"] != 0:
        sys.exit("foldseek failed: " + done["stderr"][-400:])
    fold_cmd, fold_s = shown(cmd).replace(scratch, "$TMP"), done["wall_s"]
    fold = best_pairs(fold_out, lambda f: max(float(f[4]), float(f[5])), KEEP_TM)
    log(f"  Foldseek: {fold_s:.0f} s, {sum(1 for v in fold.values() if v >= TM_SCORE)} pairs of structures at "
        f"TM-score {TM_SCORE} or more")

    ids = sorted(entries)
    seq_edges = [pair for pair, v in seq.items() if v >= SEQ_IDENTITY]
    fold_edges = seq_edges + [pair for pair, v in fold.items() if v >= TM_SCORE]
    groups = {"random": [[sid] for sid in ids], "sequence": components(ids, seq_edges), "fold": components(ids, fold_edges)}
    for key in ("sequence", "fold"):
        sizes = [len(g) for g in groups[key]]
        log(f"  {key}: {len(sizes)} groups, largest {sizes[:5]}, {sum(1 for s in sizes if s == 1)} of one structure")
    return {"structures": len(ids), "chains": chains, "residues": residues, "hets": hets,
            "seq_pairs": [[a, b, round(v, 4)] for (a, b), v in sorted(seq.items())],
            "fold_pairs": [[a, b, round(v, 4)] for (a, b), v in sorted(fold.items())],
            "groups": groups, "commands": {"mmseqs": seq_cmd, "foldseek": fold_cmd},
            "seconds": {"mmseqs": seq_s, "foldseek": fold_s}}


# ── audits ───────────────────────────────────────────────────────────────────────────────────

def folds_of(groups, seed):
    """`groups` dealt into FOLDS folds of nearly equal size: largest group first, each to the
    fold that is smallest so far; groups of one size in an order drawn from `seed`."""
    order = [list(g) for g in groups]
    random.Random(seed).shuffle(order)
    order.sort(key=len, reverse=True)
    folds = [[] for _ in range(FOLDS)]
    for group in order:
        min(folds, key=len).extend(group)
    return [sorted(fold) for fold in folds]


def slim(site):
    return {"structure": entry_of(site["structure"]), "site": site["site"], "size": len(site["residues"]),
            "leaked": site["leaked"], "train": entry_of(site["train"]) if site["train"] else "",
            "matched": site["matched"], "rmsd": round(site["rmsd"], 3), "identity": round(site["seq_identity"], 3),
            "train_hits": site["train_hits"], "incomplete": site["incomplete"]}


def audit(index, test, extra):
    cmd = [GREP3D, "audit-split", "--train", index, "--test", test, "--json"] + extra
    done = run(cmd, {"BLOOD_THREADS": str(THREADS)})
    if done["code"] not in (0, 1):
        sys.exit("audit-split failed: " + shown(cmd) + "\n" + done["stderr"][-400:])
    report = json.loads(done["stdout"])
    return {"summary": report["summary"], "left_out": len(report["left_out"]), "wall_s": done["wall_s"],
            "sites": [slim(site) for site in report["sites"]]}


def step_audit(log, data, scratch, seeds):
    with open(MANIFEST, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    entries = {e["id"]: e for e in manifest["structures"]}
    named = [(f["reference"], f["query"], f["name"]) for f in manifest["families"]] + EXTRA_SITES
    sites_file = os.path.join(scratch, "sites.txt")
    with open(sites_file, "w", encoding="utf-8") as out:
        out.write("# STRUCTURE RESIDUES NAME\n" + "".join(f"{sid} {residues} {name}\n" for sid, residues, name in named))
    runs = []
    for scheme, _ in SCHEMES:
        for seed in range(seeds):
            folds = folds_of(data["cluster"]["groups"][scheme], seed)
            for k, test_ids in enumerate(folds):
                held = set(test_ids)
                base = os.path.join(scratch, f"{scheme}_{seed}_{k}")
                train_dir, test_dir, index = os.path.join(base, "train"), os.path.join(base, "test"), os.path.join(base, "train.3dg")
                os.makedirs(train_dir)
                os.makedirs(test_dir)
                for sid, entry in entries.items():
                    place(os.path.join(HERE, entry["path"]), os.path.join(test_dir if sid in held else train_dir, sid + ".cif"))
                built = run([GREP3D, "index", train_dir, "-o", index], {"BLOOD_THREADS": str(THREADS)})
                if built["code"] != 0:
                    sys.exit("index failed: " + built["stderr"][-400:])
                cell = {"scheme": scheme, "seed": seed, "fold": k, "test": test_ids, "train": len(entries) - len(held),
                        "index_s": built["wall_s"], "pockets": {}}
                for coverage in COVERAGES:
                    cell["pockets"][str(coverage)] = audit(index, test_dir, ["--coverage", str(coverage)])
                cell["strict"] = audit(index, test_dir, ["--coverage", str(COVERAGES[0]), "--min-matched", str(STRICT_MATCHED)])
                cell["catalytic"] = audit(index, test_dir, ["--sites", sites_file] + NAMED_OPTIONS)
                shutil.rmtree(base)
                runs.append(cell)
                first = cell["pockets"][str(COVERAGES[0])]["summary"]
                log(f"  {scheme} seed {seed} fold {k}: {len(held)} test / {cell['train']} train; "
                    f"{first['leaked_sites']}/{first['sites']} pockets leaked at {COVERAGES[0]}, "
                    f"{cell['strict']['summary']['leaked_sites']} with {STRICT_MATCHED} residues or more, "
                    f"{cell['catalytic']['summary']['leaked_sites']}/{cell['catalytic']['summary']['sites']} catalytic sites; "
                    f"{sum(a['wall_s'] for a in cell['pockets'].values()):.1f} s")
    return {"seeds": seeds, "folds": FOLDS, "coverages": COVERAGES, "strict_matched": STRICT_MATCHED,
            "named": [list(n) for n in named],
            "named_options": NAMED_OPTIONS, "runs": runs,
            "example": shown([GREP3D, "audit-split", "--train", "train.3dg", "--test", "test/", "--coverage", "0.5", "--json"]),
            "example_named": shown([GREP3D, "audit-split", "--train", "train.3dg", "--test", "test/", "--sites", "sites.txt"]
                                   + NAMED_OPTIONS + ["--json"])}


# ── report ───────────────────────────────────────────────────────────────────────────────────

def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(" --- " for _ in header) + "|"]
    out += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return out


def kept(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        text = ""
    start, stop = text.find(BEGIN), text.find(END)
    if start < 0 or stop < start:
        return BEGIN + "\n\n_Not written yet._\n\n" + END
    return text[start:stop + len(END)]


def pct(part, whole, digits=1):
    return "-" if not whole else f"{100.0 * part / whole:.{digits}f} %"


def spread(values, digits=1):
    """Mean of percentages with their range."""
    if not values:
        return "-"
    if len(values) == 1 or max(values) - min(values) < 0.05:
        return f"{statistics.fmean(values):.{digits}f} %"
    return f"{statistics.fmean(values):.{digits}f} % ({min(values):.{digits}f}–{max(values):.{digits}f})"


class Known:
    """What the manifest and the two searches say about a pair of structures."""

    def __init__(self, data):
        with open(MANIFEST, "r", encoding="utf-8") as handle:
            self.entries = {e["id"]: e for e in json.load(handle)["structures"]}
        self.seq = {(a, b): v for a, b, v in data["cluster"]["seq_pairs"]}
        self.fold = {(a, b): v for a, b, v in data["cluster"]["fold_pairs"]}
        self.hets = data["cluster"]["hets"]

    def identity(self, a, b):
        return self.seq.get((a, b) if a < b else (b, a))

    def tm(self, a, b):
        return self.fold.get((a, b) if a < b else (b, a))

    def relation(self, a, b):
        x, y = self.entries[a], self.entries[b]
        if set(x["pfam"]) & set(y["pfam"]):
            return "same Pfam family"
        if set(x["cath"]) & set(y["cath"]):
            return "same CATH superfamily"
        if {c.rsplit(".", 1)[0] for c in x["cath"]} & {c.rsplit(".", 1)[0] for c in y["cath"]}:
            return "same CATH topology"
        if {e.rsplit(".", 1)[0] for e in x["ec"]} & {e.rsplit(".", 1)[0] for e in y["ec"]}:
            return "same EC sub-subclass"
        return "none of these"

    def pair_text(self, a, b):
        identity, tm = self.identity(a, b), self.tm(a, b)
        return (f"{identity:.0%}" if identity is not None else f"< {KEEP_IDENTITY:.0%} or none",
                f"{tm:.2f}" if tm is not None else f"< {KEEP_TM}")


RELATIONS = ["same Pfam family", "same CATH superfamily", "same CATH topology", "same EC sub-subclass", "none of these"]


def runs_of(data, scheme, seed=None):
    return [r for r in data["audit"]["runs"] if r["scheme"] == scheme and (seed is None or r["seed"] == seed)]


def sites_of(data, scheme, seed, coverage):
    return [site for r in runs_of(data, scheme, seed) for site in r["pockets"][str(coverage)]["sites"]]


def write_report(data):
    known = Known(data)
    cluster, audit_data = data["cluster"], data["audit"]
    seeds, env = audit_data["seeds"], data["environment"]
    lines = ["# 3D active-site leakage across train/test splits", "",
             "Tables written by `python3 -I bench/run_split_leakage.py`; the summary is written by hand and kept by "
             "the script. Raw numbers: `bench/split_leakage.json` (not tracked).", "", kept(REPORT), "",
             "## 1. What was done", "",
             f"- **Corpus.** The {cluster['structures']} experimental structures of `bench/mcsa_manifest.json` "
             f"(the Tier-2 set of the Folddisco comparison: {cluster['chains']} protein chains, {cluster['residues']:,} "
             "residues): 12 M-CSA enzyme families, serine peptidases of two clans, kinases, zinc fingers, and 817 "
             "structures chosen as decoys, at most one per CATH superfamily.",
             f"- **Sequence-disjoint.** MMseqs2 (`{env['versions']['mmseqs']}`), every chain against every chain. Two "
             f"structures are tied when any two of their chains align at {SEQ_IDENTITY:.0%} identity or more "
             f"(E-value ≤ {SEQ_EVALUE:g}, no coverage asked). Tied structures form groups (single linkage) that a split keeps "
             "on one side.",
             f"- **Fold-disjoint.** Foldseek (`{env['versions']['foldseek'][:12]}`), every chain aligned to every chain "
             f"(`--exhaustive-search`). Two structures are tied when any two of their chains reach TM-score {TM_SCORE} "
             "normalized by either chain, or are tied by sequence. Groups as above.",
             f"- **Splits.** For each of the three ways (random, sequence-disjoint, fold-disjoint) the groups are dealt "
             f"into {audit_data['folds']} folds of nearly equal size; each fold is the test set once and the other four the "
             f"training set, so every structure is audited exactly once per split. Repeated with {seeds} different deals.",
             "- **Audit.** `3dgrep index` on the training structures, then `3dgrep audit-split --train train.3dg --test test/`. "
             "A *site* is the pocket within 5 Å of a ligand of 6 atoms or more that is not an ion or a crystallization "
             "additive, and has at least 4 residues. A site is **leaked** when one training structure holds at least the "
             "stated share of its residues (and at least 4) as the same amino acids in the same arrangement, within 1.5 Å "
             "RMSD over CA, CB and functional tip. These are the tool's defaults; nothing was tuned for this study.",
             "- **Catalytic sites.** The catalytic residues of the 12 M-CSA reference structures, the 1SGT triad and "
             "the 1G2F zinc finger, given with `--sites`; every residue must match (`" + " ".join(audit_data["named_options"]) + "`).",
             "", "## 2. The groups a split keeps together", ""]
    rows = []
    for key, label in SCHEMES[1:]:
        sizes = [len(g) for g in cluster["groups"][key]]
        rows.append([label, len(sizes), sum(1 for s in sizes if s == 1), ", ".join(str(s) for s in sizes[:6])])
    lines += table(["split", "groups", "groups of one structure", "largest groups (structures)"], rows)
    seq_ties = sum(1 for _, _, v in cluster["seq_pairs"] if v >= SEQ_IDENTITY)
    fold_ties = sum(1 for _, _, v in cluster["fold_pairs"] if v >= TM_SCORE)
    lines += ["", f"Pairs of structures tied by sequence: {seq_ties}; pairs at TM-score ≥ {TM_SCORE}: {fold_ties}. "
              f"MMseqs2 took {cluster['seconds']['mmseqs']:.0f} s, Foldseek {cluster['seconds']['foldseek']:.0f} s.", ""]

    # Check of the splits themselves.
    rows = []
    for scheme, label in SCHEMES:
        over_seq = over_tm = 0
        for r in runs_of(data, scheme):
            held = set(r["test"])
            over_seq += sum(1 for (a, b), v in known.seq.items() if v >= SEQ_IDENTITY and (a in held) != (b in held))
            over_tm += sum(1 for (a, b), v in known.fold.items() if v >= TM_SCORE and (a in held) != (b in held))
        folds = [len(r["test"]) for r in runs_of(data, scheme, 0)]
        rows.append([label, " / ".join(str(n) for n in folds), over_seq // seeds, over_tm // seeds])
    lines += ["Test-set sizes of the five folds (first deal), and how many test–training pairs of structures cross "
              "each threshold (mean per deal, summed over the five folds):", ""]
    lines += table(["split", "test structures per fold", f"pairs at ≥ {SEQ_IDENTITY:.0%} identity across the split",
                    f"pairs at TM ≥ {TM_SCORE} across the split"], rows)

    # Main table.
    lines += ["", "## 3. Ligand pockets of the test set found in the training set", "",
              f"Percent of audited pockets that are leaked; mean over the {seeds} deals with the range in brackets. "
              "Each deal audits every structure once.", ""]
    rows = []
    for scheme, label in SCHEMES:
        row = [label]
        counts = []
        for coverage in COVERAGES:
            shares = []
            for seed in range(seeds):
                sites = sites_of(data, scheme, seed, coverage)
                shares.append(100.0 * sum(1 for s in sites if s["leaked"]) / max(1, len(sites)))
                counts.append(len(sites))
            row.append(spread(shares))
        strict = []
        for seed in range(seeds):
            parts = [r["strict"]["summary"] for r in runs_of(data, scheme, seed)]
            strict.append(100.0 * sum(p["leaked_sites"] for p in parts) / max(1, sum(p["sites"] for p in parts)))
        row.append(spread(strict))
        shares, whole, cut = [], [], 0
        for seed in range(seeds):
            parts = [r["pockets"][str(COVERAGES[0])]["summary"] for r in runs_of(data, scheme, seed)]
            shares.append(100.0 * sum(p["leaked_structures"] for p in parts) / max(1, sum(p["structures_with_sites"] for p in parts)))
            whole.append(100.0 * sum(p["fully_matched_sites"] for p in parts) / max(1, sum(p["sites"] for p in parts)))
            cut += sum(p["incomplete_sites"] for p in parts)
        rows.append([row[0], counts[0]] + row[1:] + [spread(whole), spread(shares), cut])
    lines += table(["split", "pockets audited"] + [f"leaked at {c:.0%} of the pocket" for c in COVERAGES]
                   + [f"leaked at {COVERAGES[0]:.0%} and {audit_data['strict_matched']} residues or more", "every residue matched", f"test structures with a leaked pocket (at {COVERAGES[0]:.0%})",
                      "searches cut short that found nothing"], rows)
    first = runs_of(data, "random", 0)
    parts = [r["pockets"][str(COVERAGES[0])]["summary"] for r in first]
    lines += ["", f"Of the {sum(p['test_structures'] for p in parts)} structures, "
              f"{sum(p['structures_with_sites'] for p in parts)} have at least one pocket to audit; "
              f"{sum(p['sites_left_out'] for p in parts)} ligand pockets were left out for having fewer than 4 residues "
              f"or no residue in reach, and {sum(p['unread_files'] for p in parts)} files could not be read.", "",
              f"The column *{audit_data['strict_matched']} residues or more* is the same audit run with `--min-matched "
              f"{audit_data['strict_matched']}` (default 4). It was added after the first run of this study was read: "
              "every match that survived the fold-disjoint split had four or five residues. Pockets of four or five "
              f"residues stay in the count and must then be matched whole "
              f"({sum(1 for s in sites_of(data, 'random', 0, COVERAGES[0]) if s['size'] < audit_data['strict_matched'])} "
              "of the pockets audited).", ""]

    # Who the training match is.
    coverage = COVERAGES[0]
    lines += [f"### What the matching training structure is (first deal, {coverage:.0%} of the pocket)", "",
              "For every leaked pocket, the training structure the audit names (the one that matched most of the "
              "pocket) against the test structure: the closest annotation they share, whether the training structure "
              "holds the same ligand, and how the two compare by sequence and fold.", ""]
    rows = []
    for scheme, label in SCHEMES:
        leaked = [s for s in sites_of(data, scheme, 0, coverage) if s["leaked"]]
        tally = {name: 0 for name in RELATIONS}
        same_ligand = close_seq = close_fold = 0
        for s in leaked:
            tally[known.relation(s["structure"], s["train"])] += 1
            same_ligand += s["site"] in known.hets.get(s["train"], [])
            close_seq += (known.identity(s["structure"], s["train"]) or 0.0) >= SEQ_IDENTITY
            close_fold += (known.tm(s["structure"], s["train"]) or 0.0) >= TM_SCORE
        rows.append([label, len(leaked)] + [tally[name] for name in RELATIONS]
                    + [pct(same_ligand, len(leaked)), close_seq, close_fold])
    lines += table(["split", "leaked pockets"] + RELATIONS + ["training structure holds the same ligand",
                                                               f"pair at ≥ {SEQ_IDENTITY:.0%} identity", f"pair at TM ≥ {TM_SCORE}"], rows)

    # Strength of the evidence.
    lines += ["", f"### How much of the pocket matched (first deal, {coverage:.0%} threshold)", "",
              "Leaked pockets by the number of residues the training structure matched. A match of four or five "
              "residues is the weakest evidence the audit accepts; ten or more residues in the same arrangement is "
              "not a chance event.", ""]
    rows = []
    bands = [("4–5", 4, 5), ("6–9", 6, 9), ("10–14", 10, 14), ("15 or more", 15, 10 ** 6)]
    for scheme, label in SCHEMES:
        leaked = [s for s in sites_of(data, scheme, 0, coverage) if s["leaked"]]
        row = [label, len(leaked)]
        for _, low, high in bands:
            inside = [s for s in leaked if low <= s["matched"] <= high]
            unrelated = sum(1 for s in inside if known.relation(s["structure"], s["train"]) == "none of these")
            row.append(f"{len(inside)} ({unrelated})")
        rmsds = [s["rmsd"] for s in leaked]
        row.append(f"{statistics.median(rmsds):.2f}" if rmsds else "-")
        rows.append(row)
    lines += table(["split", "leaked pockets"] + [f"{name} residues matched (of which no shared annotation)" for name, _, _ in bands]
                   + ["median RMSD Å"], rows)

    # Ligands.
    lines += ["", "### Which ligands (fold-disjoint split, first deal)", "",
              "The ten ligands with the most leaked pockets, with the number of pockets of that ligand audited.", ""]
    sites = sites_of(data, "fold", 0, coverage)
    by_ligand = {}
    for s in sites:
        cell = by_ligand.setdefault(s["site"], [0, 0, 0])
        cell[0] += 1
        cell[1] += s["leaked"]
        cell[2] += s["leaked"] and s["site"] in known.hets.get(s["train"], [])
    top = sorted(by_ligand.items(), key=lambda item: (-item[1][1], item[0]))[:10]
    lines += table(["ligand (HET id)", "pockets audited", "leaked", "training match holds the same ligand"],
                   [[name, cell[0], cell[1], cell[2]] for name, cell in top if cell[1]])

    # Examples.
    lines += ["", "### The largest leaks that survive the fold-disjoint split (first deal)", "",
              "Leaked pockets of the fold-disjoint split, most residues matched first. Sequence identity and TM-score "
              "are those of the test structure against the training structure named.", ""]
    leaked = sorted((s for s in sites if s["leaked"]), key=lambda s: (-s["matched"], s["rmsd"], s["structure"]))[:20]
    rows = []
    for s in leaked:
        identity, tm = known.pair_text(s["structure"], s["train"])
        rows.append([s["structure"], s["site"], f"{s['matched']} / {s['size']}", f"{s['rmsd']:.2f}", s["train"],
                     known.relation(s["structure"], s["train"]), "yes" if s["site"] in known.hets.get(s["train"], []) else "no",
                     identity, tm, (known.entries[s["structure"]]["keywords"] or "-").lower()[:34],
                     (known.entries[s["train"]]["keywords"] or "-").lower()[:34]])
    lines += table(["test structure", "ligand", "residues matched", "RMSD Å", "training structure", "shared annotation",
                    "same ligand there", "sequence identity", "TM-score", "test structure is", "training structure is"], rows)

    # Catalytic sites.
    lines += ["", "## 4. Catalytic sites", "",
              "Each site is audited once per split and deal, in the fold its structure falls into. The cell says in how "
              f"many of the {seeds} deals the site was leaked, and names the training match of the first deal with its "
              "relation to the test structure (sequence identity, TM-score).", ""]
    rows = []
    totals = {scheme: [0, 0] for scheme, _ in SCHEMES}
    for sid, residues, name in audit_data["named"]:
        row = [name, sid, len(residues.split(","))]
        for scheme, _ in SCHEMES:
            found = []
            for seed in range(seeds):
                found += [s for r in runs_of(data, scheme, seed) for s in r["catalytic"]["sites"]
                          if s["structure"] == sid and s["site"] == name]
            hits = [s for s in found if s["leaked"]]
            totals[scheme][0] += len(hits)
            totals[scheme][1] += len(found)
            if not found:
                row.append("not audited")
            elif not hits:
                row.append(f"0 / {len(found)}")
            else:
                s = hits[0]
                identity, tm = known.pair_text(sid, s["train"])
                row.append(f"{len(hits)} / {len(found)}: {s['train']} at {s['rmsd']:.2f} Å, {known.relation(sid, s['train'])} "
                           f"({identity}; TM {tm}); {s['train_hits']} training structures match")
        rows.append(row)
    lines += table(["site", "structure", "residues"] + [label for _, label in SCHEMES], rows)
    lines += ["", "Leaked over all sites and deals: " + "; ".join(
        f"{label} {totals[scheme][0]} / {totals[scheme][1]}" for scheme, label in SCHEMES) + ".", ""]

    # Cost.
    index_s = [r["index_s"] for r in audit_data["runs"]]
    audit_s = [r["pockets"][str(COVERAGES[0])]["wall_s"] for r in audit_data["runs"]]
    lines += ["## 5. Cost", "",
              f"{env['machine']}, {THREADS} threads. Indexing the ~{statistics.median(r['train'] for r in audit_data['runs']):.0f} "
              f"training structures of a fold: median {statistics.median(index_s):.1f} s. Auditing the ligand pockets of the "
              f"~{statistics.median(len(r['test']) for r in audit_data['runs']):.0f} test structures against that index at "
              f"{COVERAGES[0]:.0%}: median {statistics.median(audit_s):.1f} s, longest {max(audit_s):.1f} s.", "",
              "## 6. Commands", "",
              "    python3 -I bench/fetch_mmseqs.py", "    python3 -I bench/run_split_leakage.py", "",
              "What the runner runs:", "",
              f"    {cluster['commands']['mmseqs']}", f"    {cluster['commands']['foldseek']}",
              "    3dgrep index train/ -o train.3dg",
              f"    {audit_data['example']}",
              f"    {audit_data['example'].replace(' --json', '')} --min-matched {audit_data['strict_matched']} --json",
              f"    {audit_data['example_named']}", "",
              f"Versions: 3dgrep `{env['versions']['3dgrep']}`, MMseqs2 `{env['versions']['mmseqs']}`, Foldseek "
              f"`{env['versions']['foldseek']}`; Python {env['python']}; {env['date']}.", ""]
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT + ".part", "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    os.replace(REPORT + ".part", REPORT)


# ── main ─────────────────────────────────────────────────────────────────────────────────────

STEPS = ["cluster", "audit"]


def machine_text():
    try:
        done = run(["sysctl", "-n", "machdep.cpu.brand_string"])
        name = done["stdout"].strip() or platform.processor()
    except OSError:
        name = platform.processor() or platform.machine()
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024.0 ** 3
    return f"{name}, {os.cpu_count()} CPUs, {memory:.0f} GiB"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default=",".join(STEPS + ["report"]),
                        help="comma-separated: " + ", ".join(STEPS + ["report"]) + " (default: all)")
    parser.add_argument("--seeds", type=int, default=3, help="how many deals of the groups into folds (default 3)")
    args = parser.parse_args()
    wanted = set(args.only.split(","))

    def log(message):
        print(message, flush=True)

    data = {}
    if os.path.exists(RAW):
        with open(RAW, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    if wanted & set(STEPS):
        for path in (GREP3D, MMSEQS, FOLDSEEK, MANIFEST):
            if not os.path.exists(path):
                sys.exit("missing: " + os.path.relpath(path, ROOT)
                         + (" (run bench/fetch_mmseqs.py)" if path == MMSEQS else ""))
        data["environment"] = {
            "date": time.strftime("%Y-%m-%d"), "machine": machine_text(), "python": platform.python_version(),
            "versions": {"3dgrep": version_of([GREP3D, "--version"]), "mmseqs": version_of([MMSEQS, "version"]),
                         "foldseek": version_of([FOLDSEEK, "version"])}}
        scratch = tempfile.mkdtemp(prefix="3dgrep_split_")
        try:
            for name in STEPS:
                if name not in wanted:
                    continue
                if name == "audit" and "cluster" not in data:
                    sys.exit("run the `cluster` step first")
                log(f"{name} ...")
                started = time.time()
                data[name] = step_cluster(log, data, scratch) if name == "cluster" else step_audit(log, data, scratch, args.seeds)
                log(f"{name} done in {time.time() - started:.0f} s")
                with open(RAW + ".part", "w", encoding="utf-8") as handle:
                    json.dump(data, handle)
                os.replace(RAW + ".part", RAW)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
    if "report" in wanted:
        absent = [name for name in STEPS if name not in data]
        if absent:
            sys.exit("no results yet for: " + ", ".join(absent))
        write_report(data)
        log(f"wrote {os.path.relpath(REPORT, ROOT)}")


if __name__ == "__main__":
    main()
