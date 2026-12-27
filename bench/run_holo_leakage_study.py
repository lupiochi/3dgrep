#!/usr/bin/env python3
"""Holo-ligand split-leakage study: what a sequence- or fold-disjoint train/test split of
protein-ligand complexes still shares in 3D, and what that does to a ligand-class predictor.

    python3 -I bench/fetch_holo.py                  # the complexes (network; once)
    python3 -I bench/run_holo_leakage_study.py      # everything below, then the report
    python3 -I bench/run_holo_leakage_study.py --only report

The corpus is the holo benchmark of `bench/holo_manifest.json`: about a thousand complexes in
nineteen ligand classes, each with one designated ligand. The steps, each kept in
`bench/holo_leakage.json` so that a later step or the report can be redone alone:

    cluster   MMseqs2 (sequence identity) and Foldseek (TM-score, E-value), all against all
    pockets   the pocket around every designated ligand searched in an index of all complexes
              with the settings `3dgrep audit-split --min-matched 6 --max-rmsd 1.0` uses: which
              other complexes hold that pocket
    splits    80/20 train/test splits, five seeds each, of four kinds: random, sequence-disjoint
              (< 30 % identity), fold-disjoint (TM-score < 0.5 and E-value > 1e-3) and pocket-
              disjoint (no pocket shared, by the step above); every split is then audited with
              the real `3dgrep audit-split` command on real train and test folders
    predict   a ligand-class predictor trained on the training set of every split and scored on
              its test set, per complex
    pairs     the example pairs of the report, with an exact Smith-Waterman identity and a
              TM-align TM-score of each

This script never touches the network. numpy is used for the logistic model when it is there;
the nearest-neighbour model is plain Python and always runs.
"""

import argparse
import concurrent.futures
import importlib.util
import json
import math
import os
import platform
import random
import shutil
import statistics
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def sibling(name):
    """Loads `bench/<name>.py` as a module (`python3 -I` keeps this folder off the path)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sl = sibling("run_split_leakage")
run, shown, table, pct = sl.run, sl.shown, sl.table, sl.pct

try:
    import numpy as np
except ImportError:  # the logistic rows of the report are then left out
    np = None

GREP3D = os.path.join(ROOT, "3dgrep")
MMSEQS, FOLDSEEK = sl.MMSEQS, sl.FOLDSEEK
MANIFEST = os.path.join(HERE, "holo_manifest.json")
DATA = os.path.join(HERE, "data_holo", "structures")
INDEX = os.path.join(HERE, "index", "holo.3dg")
RAW = os.path.join(HERE, "holo_leakage.json")
REPORT = os.path.join(HERE, "SPLIT_LEAKAGE.md")

THREADS = 12
WORKERS = 10
SEEDS = 5
TEST_SHARE = 0.20
SEQ_IDENTITY = 0.30
SEQ_EVALUE = 1.0e-3
TM_SCORE = 0.5
FOLD_EVALUE = 1.0e-3
KEEP_IDENTITY = 0.20
KEEP_TM = 0.30
# The audit under study: `3dgrep audit-split --min-matched 6 --max-rmsd 1.0`, everything else
# at its default (pocket radius 5 Å, coverage 0.5, exact amino acids, CA + CB + functional tip).
MIN_MATCHED = 6
MIN_SITE = 4            # `audit-split --min-residues`: the smallest site the command audits
MAX_RMSD = 1.0
COVERAGE = 0.5
RADIUS = 5.0
AUDIT_OPTIONS = ["--min-matched", str(MIN_MATCHED), "--max-rmsd", str(MAX_RMSD)]
# A test complex is scored by the predictor only when its class has this many training complexes.
MIN_TRAIN_PER_CLASS = 5
PAIRS_SHOWN = 10
SCHEMES = [("random", "random"),
           ("sequence", "sequence-disjoint (< 30 % identity)"),
           ("fold", "fold-disjoint (TM-score < 0.5, E-value > 1e-3)"),
           ("pocket", "`3dgrep audit-split` de-leaked")]
ADDITIVES = set("""HOH WAT DOD GOL EDO PEG PGE PG4 1PE 2PE P6G PE4 15P MPD MRD TRS MES EPE BTB DMS ACT ACY FMT SO4
PO4 SUL NO3 IPA EOH BME DTT IMD CIT FLC TLA MLI CL NA MG ZN CA MN FE K IOD BR BOG LDA LMT SDS C8E HEZ NAG MAN BMA
FUC""".split())

BEGIN = "<!-- hand:summary:begin (written by hand; run_holo_leakage_study.py keeps this block) -->"
END = "<!-- hand:summary:end -->"

LETTERS = "ACDEFGHIKLMNPQRSTVWY"
# The seven residue classes of the conjoint-triad descriptor (Shen et al. 2007).
SEVEN = {"A": 0, "G": 0, "V": 0, "I": 1, "L": 1, "F": 1, "P": 1, "Y": 2, "M": 2, "T": 2, "S": 2,
         "H": 3, "N": 3, "Q": 3, "W": 3, "R": 4, "K": 4, "D": 5, "E": 5, "C": 6}


def manifest():
    with open(MANIFEST, "r", encoding="utf-8") as handle:
        return json.load(handle)


def entries_of():
    return {e["id"]: e for e in manifest()["structures"]}


def key(a, b):
    return (a, b) if a < b else (b, a)


# ── cluster ──────────────────────────────────────────────────────────────────────────────────

def step_cluster(log, data, scratch):
    entries = entries_of()
    fasta = os.path.join(scratch, "chains.fasta")
    sequences, chains, residues = {}, 0, 0
    with open(fasta, "w", encoding="utf-8") as out:
        for sid in sorted(entries):
            found, _ = sl.read_structure(os.path.join(HERE, entries[sid]["path"]))
            sequences[sid] = found
            written = set()
            for chain, sequence in sorted(found.items()):
                # Copies of one chain in an entry are one sequence; it is searched once.
                if len(sequence) >= 10 and sequence not in written:
                    written.add(sequence)
                    out.write(f">{sid}_{chain}\n{sequence}\n")
                    chains += 1
                    residues += len(sequence)
    log(f"  {len(entries)} complexes, {chains} distinct chains of 10 residues or more, {residues} residues")

    seq_out = os.path.join(scratch, "seq.m8")
    cmd = [MMSEQS, "easy-search", fasta, fasta, seq_out, os.path.join(scratch, "tmp_mmseqs"), "-s", "7.5",
           "-e", str(SEQ_EVALUE), "--max-seqs", "100000", "--threads", str(THREADS), "-v", "1",
           "--format-output", "query,target,fident,alnlen,qcov,tcov,evalue"]
    done = run(cmd)
    if done["code"] != 0:
        sys.exit("mmseqs failed: " + done["stderr"][-400:])
    seq_cmd, seq_s = shown(cmd).replace(scratch, "$TMP"), done["wall_s"]
    seq = sl.best_pairs(seq_out, lambda f: float(f[2]), KEEP_IDENTITY)
    log(f"  MMseqs2: {seq_s:.0f} s, {sum(1 for v in seq.values() if v >= SEQ_IDENTITY)} pairs of complexes at "
        f"{SEQ_IDENTITY:.0%} identity or more")

    fold_out = os.path.join(scratch, "fold.m8")
    cmd = [FOLDSEEK, "easy-search", DATA, DATA, fold_out, os.path.join(scratch, "tmp_foldseek"),
           "--exhaustive-search", "1", "-e", "10", "--max-seqs", "100000", "--threads", str(THREADS), "-v", "1",
           "--format-output", "query,target,fident,alntmscore,qtmscore,ttmscore,evalue"]
    done = run(cmd)
    if done["code"] != 0:
        sys.exit("foldseek failed: " + done["stderr"][-400:])
    fold_cmd, fold_s = shown(cmd).replace(scratch, "$TMP"), done["wall_s"]
    fold = {}
    with open(fold_out, "r", encoding="utf-8") as handle:
        for line in handle:
            f = line.rstrip("\n").split("\t")
            a, b = sl.entry_of(f[0]), sl.entry_of(f[1])
            if a == b or a not in entries or b not in entries:
                continue
            tm, evalue = max(float(f[4]), float(f[5])), float(f[6])
            old = fold.get(key(a, b), (0.0, 1.0e9))
            fold[key(a, b)] = (max(old[0], tm), min(old[1], evalue))
    fold = {pair: v for pair, v in fold.items() if v[0] >= KEEP_TM or v[1] <= FOLD_EVALUE}
    log(f"  Foldseek: {fold_s:.0f} s, {sum(1 for v in fold.values() if v[0] >= TM_SCORE)} pairs at TM-score "
        f"{TM_SCORE} or more, {sum(1 for v in fold.values() if v[1] <= FOLD_EVALUE)} at E-value {FOLD_EVALUE:g} or less")
    return {"structures": len(entries), "chains": chains, "residues": residues, "sequences": sequences,
            "seq_pairs": [[a, b, round(v, 4)] for (a, b), v in sorted(seq.items())],
            "fold_pairs": [[a, b, round(v[0], 4), v[1]] for (a, b), v in sorted(fold.items())],
            "commands": {"mmseqs": seq_cmd, "foldseek": fold_cmd}, "seconds": {"mmseqs": seq_s, "foldseek": fold_s}}


# ── pockets ──────────────────────────────────────────────────────────────────────────────────

def pocket_query(entry, ligand, coverage):
    cmd = [GREP3D, "query", INDEX, "-s", os.path.join(HERE, entry["path"]), "--ligand", ligand,
           "--radius", str(RADIUS), "--coverage", repr(coverage), "--max-rmsd", str(MAX_RMSD),
           "--max-hits", "1000000", "--json"]
    done = run(cmd, {"BLOOD_THREADS": "1"})
    if done["code"] != 0:
        return None, done["stderr"].strip()[-300:], done["wall_s"], cmd
    return json.loads(done["stdout"]), "", done["wall_s"], cmd


def site_coverage(n):
    """The share of an n-residue site a hit must match: `site_coverage` of src/core/audit.blood."""
    floor = 1.0 if MIN_MATCHED >= n else MIN_MATCHED / n
    return max(floor, COVERAGE)


def site_of(job):
    """The pocket around one ligand of one complex and the other complexes that hold it."""
    entry, ligand = job
    report, why, wall, cmd = pocket_query(entry, ligand, COVERAGE)
    if report is not None and site_coverage(len(report["residues"])) != COVERAGE:
        more = pocket_query(entry, ligand, site_coverage(len(report["residues"])))
        report, why, wall, cmd = more[0], more[1], wall + more[2], more[3]
    if report is None:
        return entry["id"], ligand, {"error": why, "seconds": wall}
    best = {}
    for hit in report["hits"]:
        target = sl.entry_of(hit["structure"])
        if target == entry["id"] or hit["matched"] < min(MIN_MATCHED, len(report["residues"])):
            continue
        row = [target, hit["matched"], round(hit["rmsd"], 3), round(hit["seq_identity"], 3),
               hit["pairs"][0]["hit"].split(":")[0]]
        old = best.get(target)
        if old is None or (row[1], -row[2]) > (old[1], -old[2]):
            best[target] = row
    return entry["id"], ligand, {"residues": report["residues"], "coverage": site_coverage(len(report["residues"])),
                                 "truncated": report["truncated"], "skipped_triplets": report["skipped_triplets"],
                                 "hits": sorted(best.values()), "seconds": wall, "command": shown(cmd)}


def step_pockets(log, data, scratch):
    entries = entries_of()
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    built = run([GREP3D, "index", DATA, "-o", INDEX], {"BLOOD_THREADS": str(THREADS)})
    if built["code"] != 0:
        sys.exit("index failed: " + built["stderr"][-400:])
    log("  " + built["stdout"].strip().splitlines()[0])

    # Which pockets `audit-split` audits when it finds the ligands itself: the whole benchmark
    # audited against itself, only for the list of (complex, ligand) it gives.
    cmd = [GREP3D, "audit-split", "--train", INDEX, "--test", DATA, "--json"] + AUDIT_OPTIONS
    done = run(cmd, {"BLOOD_THREADS": str(THREADS)})
    if done["code"] not in (0, 1):
        sys.exit("audit-split failed: " + done["stderr"][-400:])
    listing = json.loads(done["stdout"])
    listed = {}
    for site in listing["sites"]:
        listed.setdefault(sl.entry_of(site["structure"]), []).append(site["site"])
    unlisted = sorted(sid for sid in entries if entries[sid]["ligand"] not in listed.get(sid, []))
    log(f"  audit-split finds {len(listing['sites'])} ligand pockets in {len(listed)} complexes by itself "
        f"({done['wall_s']:.0f} s); the designated ligand is not among them in {len(unlisted)} complexes")
    additives = {}
    for sid in sorted(entries):
        for het in sl.read_structure(os.path.join(HERE, entries[sid]["path"]))[1]:
            if het in ADDITIVES:
                additives[het] = additives.get(het, 0) + 1

    jobs = []
    for sid in sorted(entries):
        ligands = [entries[sid]["ligand"]] + [l for l in listed.get(sid, []) if l != entries[sid]["ligand"]]
        jobs += [(entries[sid], ligand) for ligand in ligands]
    pockets, started = {}, time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for count, (sid, ligand, found) in enumerate(pool.map(site_of, jobs), 1):
            if ligand == entries[sid]["ligand"]:
                found["others"] = {}
                pockets[sid] = found
            elif "error" in found:
                log(f"  no pocket for {ligand} of {sid}: {found['error']}")
            else:
                pockets[sid]["others"][ligand] = {"residues": len(found["residues"]), "hits": found["hits"],
                                                  "truncated": found["truncated"]}
            if count % 200 == 0 or count == len(jobs):
                log(f"  {count}/{len(jobs)} pockets searched, {time.time() - started:.0f} s")
    failed = sorted(s for s, p in pockets.items() if "error" in p)
    for sid in failed:
        log(f"  no pocket for {sid}: {pockets[sid]['error']}")
    good = [p for p in pockets.values() if "error" not in p]
    log(f"  {len(good)} designated pockets, {sum(1 for p in good if p['hits'])} found in another complex, "
        f"{sum(1 for p in good if p['truncated'])} searches stopped at the seed limit; "
        f"{sum(len(p['others']) for p in good)} pockets of other ligands, "
        f"{sum(1 for p in good for o in p['others'].values() if o['hits'])} found in another complex")
    return {"index_s": built["wall_s"], "index_text": built["stdout"].strip().splitlines()[0].replace(ROOT + "/", ""),
            "wall_s": time.time() - started, "workers": WORKERS, "searches": len(jobs), "pockets": pockets,
            "listing": {"sites": len(listing["sites"]), "complexes": len(listed), "unlisted": unlisted,
                        "left_out": len(listing["left_out"]), "wall_s": done["wall_s"], "command": shown(cmd),
                        "ligands": {name: sum(1 for v in listed.values() if name in v)
                                    for name in sorted({l for v in listed.values() for l in v})}},
            "additives": additives}


# ── splits ───────────────────────────────────────────────────────────────────────────────────

class Known:
    """Everything the first two steps found, by complex and by pair of complexes."""

    def __init__(self, data):
        self.entries = entries_of()
        self.pockets = {s: p for s, p in data["pockets"]["pockets"].items() if "error" not in p}
        # The complexes of the study: those whose pocket 3dgrep could take.
        self.ids = sorted(s for s in self.entries if s in self.pockets)
        self.label = {s: self.entries[s]["class"] for s in self.ids}
        self.seq = {(a, b): v for a, b, v in data["cluster"]["seq_pairs"]}
        self.fold = {(a, b): (tm, e) for a, b, tm, e in data["cluster"]["fold_pairs"]}
        self.sequences = data["cluster"]["sequences"]
        keep = set(self.ids)
        self.seq_near = {s: set() for s in self.ids}
        self.fold_near = {s: set() for s in self.ids}
        for (a, b), v in self.seq.items():
            if v >= SEQ_IDENTITY and a in keep and b in keep:
                self.seq_near[a].add(b)
                self.seq_near[b].add(a)
        for (a, b), (tm, evalue) in self.fold.items():
            if (tm >= TM_SCORE or evalue <= FOLD_EVALUE) and a in keep and b in keep:
                self.fold_near[a].add(b)
                self.fold_near[b].add(a)
        # `hits[s][t]`: the pocket of the designated ligand of s was found in complex t.
        self.hits = {s: {row[0]: row for row in self.pockets[s]["hits"] if row[0] in keep} for s in self.ids}
        # `site_hits[(s, ligand)]`: the complexes that hold the pocket of any audited ligand of s.
        self.site_hits = {}
        for s in self.ids:
            self.site_hits[(s, self.entries[s]["ligand"])] = set(self.hits[s])
            for ligand, other in self.pockets[s]["others"].items():
                self.site_hits[(s, ligand)] = {row[0] for row in other["hits"] if row[0] in keep}
        # Two complexes are tied by pocket when either holds the pocket of any ligand of the other.
        self.ties = sorted({key(s, t) for (s, _), found in self.site_hits.items() for t in found})

    def groups(self, scheme):
        if scheme == "random":
            return [[s] for s in self.ids]
        edges = [(a, b) for a in self.ids for b in self.seq_near[a] if a < b]
        if scheme == "fold":
            edges += [(a, b) for a in self.ids for b in self.fold_near[a] if a < b]
        if scheme == "pocket":
            edges = self.ties
        return sl.components(self.ids, edges)

    def identity(self, a, b):
        return self.seq.get(key(a, b))

    def tm(self, a, b):
        return self.fold.get(key(a, b), (None, None))[0]

    def evalue(self, a, b):
        return self.fold.get(key(a, b), (None, None))[1]

    def relation(self, a, b):
        """How the two searches relate a pair: "sequence" (30 % identity or more), "fold" (below
        that, but TM-score 0.5 or E-value 1e-3 reached) or "neither"."""
        if (self.identity(a, b) or 0.0) >= SEQ_IDENTITY:
            return "sequence"
        tm, evalue = self.fold.get(key(a, b), (0.0, 1.0e9))
        return "fold" if tm >= TM_SCORE or evalue <= FOLD_EVALUE else "neither"

    def shared_pairs(self):
        """{(a, b): match} for every pair of complexes of which one holds the designated pocket of
        the other, with the better of the two matches; "test" is the complex whose pocket it is."""
        found = {}
        for s in self.ids:
            for t, row in self.hits[s].items():
                match = {"test": s, "train": t, "matched": row[1], "rmsd": row[2], "pocket_identity": row[3],
                         "train_chain": row[4], "same_class": self.label[s] == self.label[t],
                         "relation": self.relation(s, t)}
                old = found.get(key(s, t))
                if old is None or (match["matched"], -match["rmsd"]) > (old["matched"], -old["rmsd"]):
                    found[key(s, t)] = match
        return found

    def shared(self, sid, train, same_class):
        """The training complexes that hold the pocket of `sid`, best match first."""
        rows = [row for t, row in self.hits[sid].items()
                if t in train and (not same_class or self.label[t] == self.label[sid])]
        return sorted(rows, key=lambda r: (-r[1], r[2], r[0]))


def split_of(groups, total, seed):
    """A test set of TEST_SHARE of the complexes made of whole groups: the groups in an order
    drawn from `seed`, each taken when it still fits."""
    order = sorted(groups, key=lambda g: g[0])
    random.Random(seed).shuffle(order)
    target = round(TEST_SHARE * total)
    test = []
    for group in order:
        if len(test) + len(group) <= target:
            test += group
    return sorted(test)


def step_splits(log, data, scratch, seeds):
    known = Known(data)
    sizes = {}
    runs = []
    for scheme, _ in SCHEMES:
        groups = known.groups(scheme)
        sizes[scheme] = {"groups": len(groups), "largest": [len(g) for g in groups[:5]],
                         "singletons": sum(1 for g in groups if len(g) == 1)}
        log(f"  {scheme}: {len(groups)} groups, largest {sizes[scheme]['largest']}")
        for seed in range(seeds):
            test = split_of(groups, len(known.ids), seed)
            held = set(test)
            base = os.path.join(scratch, f"{scheme}_{seed}")
            train_dir, test_dir, index = os.path.join(base, "train"), os.path.join(base, "test"), os.path.join(base, "train.3dg")
            os.makedirs(train_dir)
            os.makedirs(test_dir)
            for sid in known.ids:
                sl.place(os.path.join(HERE, known.entries[sid]["path"]), os.path.join(test_dir if sid in held else train_dir, sid + ".cif"))
            built = run([GREP3D, "index", train_dir, "-o", index], {"BLOOD_THREADS": str(THREADS)})
            if built["code"] != 0:
                sys.exit("index failed: " + built["stderr"][-400:])
            cmd = [GREP3D, "audit-split", "--train", index, "--test", test_dir, "--json"] + AUDIT_OPTIONS
            done = run(cmd, {"BLOOD_THREADS": str(THREADS)})
            if done["code"] not in (0, 1):
                sys.exit("audit-split failed: " + shown(cmd) + "\n" + done["stderr"][-400:])
            report = json.loads(done["stdout"])
            designated, ligands, rows = {}, {}, []
            for site in report["sites"]:
                sid = sl.entry_of(site["structure"])
                ligands[site["site"]] = ligands.get(site["site"], 0) + 1
                row = [site["leaked"], sl.entry_of(site["train"]) if site["train"] else "",
                       site["matched"], round(site["rmsd"], 3), site["incomplete"]]
                rows.append([sid, site["site"]] + row)
                if site["site"] == known.entries[sid]["ligand"]:
                    designated[sid] = row
            shutil.rmtree(base)
            runs.append({"scheme": scheme, "seed": seed, "test": test, "train": len(known.ids) - len(test),
                         "audit": {"exit": done["code"], "summary": report["summary"], "left_out": len(report["left_out"]),
                                   "sites": len(report["sites"]), "ligands": ligands, "designated": designated, "rows": rows,
                                   "index_s": built["wall_s"], "wall_s": done["wall_s"]}})
            mine = sum(1 for sid in test if known.shared(sid, set(known.ids) - held, False))
            log(f"  {scheme} seed {seed}: {len(test)} test / {len(known.ids) - len(test)} train; audit-split: "
                f"{sum(1 for v in designated.values() if v[0])}/{len(designated)} designated pockets leaked "
                f"(all-against-all search: {mine}), {report['summary']['leaked_sites']}/{report['summary']['sites']} of all "
                f"pockets, exit {done['code']}, {done['wall_s']:.1f} s")
    return {"seeds": seeds, "share": TEST_SHARE, "groups": sizes, "runs": runs,
            "example": shown([GREP3D, "audit-split", "--train", "train.3dg", "--test", "test/", "--json"] + AUDIT_OPTIONS)}


# ── predict ──────────────────────────────────────────────────────────────────────────────────

def features_of(known, sid):
    """(pocket features, sequence features) of one complex. Pocket: the share of each amino acid
    among the pocket's residues and the logarithm of their number. Sequence, of the chain that
    lines most of the pocket: the share of each amino acid, of each pair of neighbours in the
    seven-class alphabet, and the logarithm of the length."""
    labels = known.pockets[sid]["residues"]
    pocket = [0.0] * 20
    chains = {}
    for label in labels:
        chain, rest = label.split(":", 1)
        chains[chain] = chains.get(chain, 0) + 1
        letter = sl.AA.get(rest[:3], "X")
        if letter in LETTERS:
            pocket[LETTERS.index(letter)] += 1.0 / len(labels)
    pocket.append(math.log(len(labels)))
    held = known.sequences[sid]
    chain = max(sorted(chains), key=lambda c: chains[c])
    sequence = held.get(chain) or max(held.values(), key=len)
    single = [0.0] * 20
    double = [0.0] * 49
    for i, letter in enumerate(sequence):
        if letter in LETTERS:
            single[LETTERS.index(letter)] += 1.0 / len(sequence)
        if i + 1 < len(sequence) and letter in SEVEN and sequence[i + 1] in SEVEN:
            double[SEVEN[letter] * 7 + SEVEN[sequence[i + 1]]] += 1.0 / (len(sequence) - 1)
    return pocket, single + double + [math.log(len(sequence))]


def scaled(train, test):
    """Both sets with every feature brought to mean 0 and deviation 1 on the training set."""
    width = len(train[0])
    means = [statistics.fmean(row[j] for row in train) for j in range(width)]
    devs = [statistics.pstdev(row[j] for row in train) for j in range(width)]

    def fix(rows):
        return [[(row[j] - means[j]) / devs[j] if devs[j] > 1e-9 else 0.0 for j in range(width)] for row in rows]

    return fix(train), fix(test)


def nearest(train, labels, test):
    """1-nearest-neighbour: the class of the closest training complex (the first of equals)."""
    out = []
    for row in test:
        best, where = None, 0
        for i, other in enumerate(train):
            d = 0.0
            for a, b in zip(row, other):
                d += (a - b) * (a - b)
                if best is not None and d >= best:
                    break
            if best is None or d < best:
                best, where = d, i
        out.append(labels[where])
    return out


LOGISTIC_L2 = 0.01
LOGISTIC_STEPS = 2000


def logistic(train, labels, test):
    """Multinomial logistic regression with an L2 penalty, by plain gradient descent from zero
    with the step the curvature bound allows; no randomness, no tuning."""
    classes = sorted(set(labels))
    x = np.hstack([np.array(train), np.ones((len(train), 1))])
    y = np.eye(len(classes))[[classes.index(c) for c in labels]]
    w = np.zeros((x.shape[1], len(classes)))
    step = 1.0 / (0.5 * np.linalg.eigvalsh(x.T @ x / len(train))[-1] + LOGISTIC_L2)
    for _ in range(LOGISTIC_STEPS):
        z = x @ w
        z -= z.max(axis=1, keepdims=True)
        p = np.exp(z)
        p /= p.sum(axis=1, keepdims=True)
        g = x.T @ (p - y) / len(train)
        g[:-1] += LOGISTIC_L2 * w[:-1]
        w -= step * g
    scores = np.hstack([np.array(test), np.ones((len(test), 1))]) @ w
    return [classes[i] for i in scores.argmax(axis=1)]


MODELS = [("logistic_both", "logistic regression, pocket + sequence"),
          ("logistic_pocket", "logistic regression, pocket composition"),
          ("logistic_sequence", "logistic regression, sequence k-mers"),
          ("nearest_both", "1-nearest neighbour, pocket + sequence")]


def step_predict(log, data, scratch):
    known = Known(data)
    feats = {sid: features_of(known, sid) for sid in known.ids}
    out = []
    for cell in data["splits"]["runs"]:
        held = set(cell["test"])
        train = [s for s in known.ids if s not in held]
        test = cell["test"]
        labels = [known.label[s] for s in train]
        sets = {"pocket": lambda s: feats[s][0], "sequence": lambda s: feats[s][1], "both": lambda s: feats[s][0] + feats[s][1]}
        predicted = {}
        for name, _ in MODELS:
            kind, which = name.split("_")
            if kind == "logistic" and np is None:
                continue
            a, b = scaled([sets[which](s) for s in train], [sets[which](s) for s in test])
            answers = logistic(a, labels, b) if kind == "logistic" else nearest(a, labels, b)
            predicted[name] = dict(zip(test, answers))
        out.append({"scheme": cell["scheme"], "seed": cell["seed"], "predicted": predicted})
        first = next(iter(predicted.values()))
        log(f"  {cell['scheme']} seed {cell['seed']}: " + ", ".join(
            f"{name} {sum(1 for s in test if p[s] == known.label[s]) / len(test):.3f}" for name, p in predicted.items())
            + f" ({len(first)} test)")
    return {"numpy": np.__version__ if np is not None else None, "l2": LOGISTIC_L2, "steps": LOGISTIC_STEPS,
            "features": {"pocket": len(feats[known.ids[0]][0]), "sequence": len(feats[known.ids[0]][1])}, "runs": out}


# ── pairs ────────────────────────────────────────────────────────────────────────────────────

BLOSUM62 = """
 4 -1 -2 -2  0 -1 -1  0 -2 -1 -1 -1 -1 -2 -1  1  0 -3 -2  0
-1  5  0 -2 -3  1  0 -2  0 -3 -2  2 -1 -3 -2 -1 -1 -3 -2 -3
-2  0  6  1 -3  0  0  0  1 -3 -3  0 -2 -3 -2  1  0 -4 -2 -3
-2 -2  1  6 -3  0  2 -1 -1 -3 -4 -1 -3 -3 -1  0 -1 -4 -3 -3
 0 -3 -3 -3  9 -3 -4 -3 -3 -1 -1 -3 -1 -2 -3 -1 -1 -2 -2 -1
-1  1  0  0 -3  5  2 -2  0 -3 -2  1  0 -3 -1  0 -1 -2 -1 -2
-1  0  0  2 -4  2  5 -2  0 -3 -3  1 -2 -3 -1  0 -1 -3 -2 -2
 0 -2  0 -1 -3 -2 -2  6 -2 -4 -4 -2 -3 -3 -2  0 -2 -2 -3 -3
-2  0  1 -1 -3  0  0 -2  8 -3 -3 -1 -2 -1 -2 -1 -2 -2  2 -3
-1 -3 -3 -3 -1 -3 -3 -4 -3  4  2 -3  1  0 -3 -2 -1 -3 -1  3
-1 -2 -3 -4 -1 -2 -3 -4 -3  2  4 -2  2  0 -3 -2 -1 -2 -1  1
-1  2  0 -1 -3  1  1 -2 -1 -3 -2  5 -1 -3 -1  0 -1 -3 -2 -2
-1 -1 -2 -3 -1  0 -2 -3 -2  1  2 -1  5  0 -2 -1 -1 -1 -1  1
-2 -3 -3 -3 -2 -3 -3 -3 -1  0  0 -3  0  6 -4 -2 -2  1  3 -1
-1 -2 -2 -1 -3 -1 -1 -2 -2 -3 -3 -1 -2 -4  7 -1 -1 -4 -3 -2
 1 -1  1  0 -1  0  0  0 -1 -2 -2  0 -1 -2 -1  4  1 -3 -2 -2
 0 -1  0 -1 -1 -1 -1 -2 -2 -1 -1 -1 -1 -2 -1  1  5 -2 -2  0
-3 -3 -4 -4 -2 -2 -3 -2 -2 -3 -2 -3 -1  1 -4 -3 -2 11  2 -3
-2 -2 -2 -3 -2 -1 -2 -3  2 -1 -1 -2 -1  3 -3 -2 -2  2  7 -1
 0 -3 -3 -3 -1 -2 -2 -3 -3  3  1 -2  1 -1 -2 -2  0 -3 -1  4
"""
BLOSUM_ORDER = "ARNDCQEGHILKMFPSTWYV"
GAP_OPEN, GAP_EXTEND = 11, 1


def blosum():
    rows = [[int(v) for v in line.split()] for line in BLOSUM62.strip().splitlines()]
    assert len(rows) == 20 and all(len(r) == 20 for r in rows)
    assert all(rows[i][j] == rows[j][i] for i in range(20) for j in range(20))
    return {(a, b): rows[i][j] for i, a in enumerate(BLOSUM_ORDER) for j, b in enumerate(BLOSUM_ORDER)}


def smith_waterman(a, b):
    """The best local alignment of two sequences (BLOSUM62, gap 11 + 1 per residue), exactly:
    (identical positions, aligned columns, score)."""
    matrix = blosum()
    rows, cols = len(a), len(b)
    low = -10 ** 9
    h = [[0] * (cols + 1) for _ in range(rows + 1)]
    e = [[low] * (cols + 1) for _ in range(rows + 1)]
    f = [[low] * (cols + 1) for _ in range(rows + 1)]
    best, where = 0, (0, 0)
    for i in range(1, rows + 1):
        hi, hp, ei, fi, fp = h[i], h[i - 1], e[i], f[i], f[i - 1]
        ai = a[i - 1]
        for j in range(1, cols + 1):
            ei[j] = max(ei[j - 1] - GAP_EXTEND, hi[j - 1] - GAP_OPEN)
            fi[j] = max(fp[j] - GAP_EXTEND, hp[j] - GAP_OPEN)
            score = max(0, hp[j - 1] + matrix.get((ai, b[j - 1]), -4), ei[j], fi[j])
            hi[j] = score
            if score > best:
                best, where = score, (i, j)
    i, j = where
    same, columns, state = 0, 0, "h"
    while i > 0 and j > 0:
        if state == "h":
            if h[i][j] == 0:
                break
            if h[i][j] == e[i][j]:
                state = "e"
            elif h[i][j] == f[i][j]:
                state = "f"
            else:
                same += a[i - 1] == b[j - 1]
                columns += 1
                i, j = i - 1, j - 1
        elif state == "e":
            columns += 1
            state = "e" if e[i][j] == e[i][j - 1] - GAP_EXTEND else "h"
            j -= 1
        else:
            columns += 1
            state = "f" if f[i][j] == f[i - 1][j] - GAP_EXTEND else "h"
            i -= 1
    return same, columns, best


def pocket_chain(known, sid):
    chains = {}
    for label in known.pockets[sid]["residues"]:
        chains[label.split(":", 1)[0]] = chains.get(label.split(":", 1)[0], 0) + 1
    return max(sorted(chains), key=lambda c: chains[c])


def step_pairs(log, data, scratch):
    known = Known(data)
    tests = [set(cell["test"]) for cell in data["splits"]["runs"] if cell["scheme"] == "sequence"]
    hidden = [m for m in known.shared_pairs().values() if m["same_class"] and m["relation"] != "sequence"]
    for match in hidden:
        # In how many sequence-disjoint splits the two complexes are on opposite sides.
        match["apart"] = sum(1 for held in tests if (match["test"] in held) != (match["train"] in held))
    order = sorted(hidden, key=lambda m: (-m["matched"], m["rmsd"], m["test"], m["train"]))
    chosen, used, classes = [], set(), set()

    def take(pool, one_per_class):
        for match in pool:
            label = known.label[match["test"]]
            if len(chosen) >= PAIRS_SHOWN or match["test"] in used or match["train"] in used:
                continue
            if one_per_class and label in classes:
                continue
            chosen.append(match)
            used.update((match["test"], match["train"]))
            classes.add(label)

    # Every pair that neither search relates; then, of the pairs that only the fold search
    # relates and that a sequence-disjoint split did put on opposite sides, the best of every
    # ligand class and then the best of the rest. A complex is shown in one pair only.
    apart = [m for m in order if m["relation"] == "fold" and m["apart"]]
    take([m for m in order if m["relation"] == "neither"], False)
    take(apart, True)
    take(apart, False)
    take([m for m in order if m["relation"] == "fold"], False)

    folder = os.path.join(scratch, "pairs")
    os.makedirs(folder)
    for sid in sorted(used):
        sl.place(os.path.join(HERE, known.entries[sid]["path"]), os.path.join(folder, sid + ".cif"))
    tm = {}
    cmd = None
    if used:
        out = os.path.join(scratch, "pairs.m8")
        cmd = [FOLDSEEK, "easy-search", folder, folder, out, os.path.join(scratch, "tmp_pairs"), "--alignment-type", "1",
               "--exhaustive-search", "1", "-e", "10", "--tmscore-threshold", "0.0", "--threads", str(THREADS), "-v", "1",
               "--format-output", "query,target,qtmscore,ttmscore"]
        done = run(cmd)
        if done["code"] != 0:
            sys.exit("foldseek (TM-align) failed: " + done["stderr"][-400:])
        with open(out, "r", encoding="utf-8") as handle:
            for line in handle:
                f = line.rstrip("\n").split("\t")
                pair = key(sl.entry_of(f[0]), sl.entry_of(f[1]))
                tm[pair] = max(tm.get(pair, 0.0), float(f[2]), float(f[3]))
    for pair in chosen:
        a = known.sequences[pair["test"]].get(pocket_chain(known, pair["test"]), "")
        b = known.sequences[pair["train"]].get(pair["train_chain"], "")
        same, columns, score = smith_waterman(a, b) if a and b else (0, 0, 0)
        pair.update({"sw_identity": same / columns if columns else 0.0, "sw_columns": columns, "sw_score": score,
                     "sw_lengths": [len(a), len(b)], "tmalign": tm.get(key(pair["test"], pair["train"]))})
        log(f"  {pair['train']} / {pair['test']} ({known.label[pair['test']]}, {pair['relation']}, apart in {pair['apart']}): "
            f"{pair['matched']} residues at {pair['rmsd']} Å; SW identity {pair['sw_identity']:.0%} over {columns} columns; "
            f"TM-align {pair['tmalign']}")
    return {"pairs": chosen, "hidden": len(hidden), "hidden_apart": sum(1 for m in hidden if m["apart"]),
            "command": shown(cmd).replace(scratch, "$TMP") if cmd else ""}


# ── report ───────────────────────────────────────────────────────────────────────────────────

def mean_sd(values, digits=1, unit=" %"):
    if not values:
        return "-"
    if len(values) == 1:
        return f"{values[0]:.{digits}f}{unit}"
    return f"{statistics.fmean(values):.{digits}f} ± {statistics.stdev(values):.{digits}f}{unit}"


def whole(fraction):
    return f"{100.0 * fraction:.0f} %"


def share(part, whole):
    return 100.0 * part / whole if whole else 0.0


def scores_of(truth, predicted):
    """(top-1 accuracy, macro-F1 over the classes that occur in `truth`), in percent."""
    if not truth:
        return None, None
    hits = sum(1 for t, p in zip(truth, predicted) if t == p)
    f1 = []
    for label in sorted(set(truth)):
        tp = sum(1 for t, p in zip(truth, predicted) if t == label and p == label)
        fp = sum(1 for t, p in zip(truth, predicted) if t != label and p == label)
        fn = sum(1 for t, p in zip(truth, predicted) if t == label and p != label)
        f1.append(2.0 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return 100.0 * hits / len(truth), 100.0 * statistics.fmean(f1)


def kept_block(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        text = ""
    start, stop = text.find(BEGIN), text.find(END)
    if start < 0 or stop < start:
        return BEGIN + "\n\n_Not written yet._\n\n" + END
    return text[start:stop + len(END)]


def cells_of(data, known, scheme):
    """One record per split of kind `scheme`: its test complexes and what each shares with the
    training set."""
    out = []
    for cell in data["splits"]["runs"]:
        if cell["scheme"] != scheme:
            continue
        held = set(cell["test"])
        train = set(known.ids) - held
        count = {}
        for sid in train:
            count[known.label[sid]] = count.get(known.label[sid], 0) + 1
        rows = {}
        for sid in cell["test"]:
            rows[sid] = {"seq": bool(known.seq_near[sid] & train), "fold": bool(known.fold_near[sid] & train),
                         "any": bool(known.shared(sid, train, False)), "same": bool(known.shared(sid, train, True)),
                         "evaluable": count.get(known.label[sid], 0) >= MIN_TRAIN_PER_CLASS}
        out.append({"seed": cell["seed"], "test": cell["test"], "train": train, "rows": rows, "audit": cell["audit"]})
    return out


def write_report(data):
    known = Known(data)
    man = manifest()
    env = data["environment"]
    pockets = data["pockets"]
    predict = {(r["scheme"], r["seed"]): r["predicted"] for r in data["predict"]["runs"]}
    cells = {scheme: cells_of(data, known, scheme) for scheme, _ in SCHEMES}
    names = dict(SCHEMES)
    out = []
    add = out.append

    add("# Hidden 3D pocket leakage in holo protein-ligand splits, and what it does to a predictor")
    add("")
    add(f"_Written by `bench/run_holo_leakage_study.py` on {env['date']}; raw numbers in `bench/holo_leakage.json` "
        "(not tracked). The summary between the two markers is written by hand and kept across runs; every table "
        "below it is generated._")
    add("")
    add(kept_block(REPORT))
    add("")

    # ── corpus ──
    add("## The benchmark")
    add("")
    by_class = {}
    for sid in known.ids:
        by_class.setdefault(known.label[sid], []).append(sid)
    dropped = sorted(set(known.entries) - set(known.ids))
    add(f"{len(known.ids)} crystal structures of a protein with a bound ligand, in {len(by_class)} ligand classes, chosen by "
        f"`bench/fetch_holo.py` through the RCSB search API (and KLIFS for the two kinase classes) and pinned with their "
        f"SHA-256 in `bench/holo_manifest.json`. All are X-ray structures of proteins only, at {man['rule']['max_resolution']} Å "
        f"or better, of at most {man['rule']['max_residues']} residues, released by {man['released_by']}. A class is filled "
        f"round by round: {man['rule']['rounds']}. An entry belongs to one class. Each complex has one designated ligand, "
        "and its pocket is the residues within 5 Å of the first copy of that ligand in the file."
        + (f" {len(dropped)} of the {len(known.entries)} downloaded complexes are left out ({', '.join(dropped)}): their "
           "ligand is modelled only as a second alternate conformation, and 3dgrep's reader keeps the atoms without an "
           "alternate-conformation letter and those of conformation A, so it does not see the ligand." if dropped else ""))
    add("")
    rows = []
    for item in man["classes"]:
        ids = by_class.get(item["name"], [])
        sizes = [len(known.pockets[s]["residues"]) for s in ids]
        ligands = sorted({known.entries[s]["ligand"] for s in ids})
        rows.append([item["name"], item["title"], len(ids), len({known.entries[s]["cluster50"] for s in ids}),
                     len({known.entries[s]["cluster30"] for s in ids}),
                     ", ".join(ligands) if len(ligands) <= 9 else f"{len(ligands)} different ligands",
                     f"{statistics.median(sizes):.0f}" if sizes else "-"])
    add("\n".join(table(["class", "what", "complexes", "50 % clusters", "30 % clusters", "designated ligands",
                         "median pocket (residues)"], rows)))
    add("")
    add("The 50 % and 30 % columns count the sequence clusters of the RCSB for the longest protein chain of each entry: "
        "how many different proteins and how many different protein families a class spans. The classes that follow a "
        "drug family (the kinase inhibitors, the sulfonamides, the protease inhibitors) hold one protein family each by "
        "construction; the cofactor classes span many.")
    add("")

    # ── method ──
    add("## What was compared")
    add("")
    seq_edges = sum(1 for v in known.seq.values() if v >= SEQ_IDENTITY)
    fold_edges = sum(1 for tm, e in known.fold.values() if tm >= TM_SCORE or e <= FOLD_EVALUE)
    found = sum(1 for s in known.ids if known.hits[s])
    links = len(known.shared_pairs())
    listing = pockets["listing"]
    others = sum(len(known.pockets[s]["others"]) for s in known.ids)
    add(f"- **Sequence.** MMseqs2 `easy-search -s 7.5 -e {SEQ_EVALUE:g}`, every chain against every chain "
        f"({data['cluster']['chains']} distinct chains). Two complexes are tied when any two of their chains align at "
        f"{whole(SEQ_IDENTITY)} identity or more: {seq_edges} tied pairs.")
    add(f"- **Fold.** Foldseek `easy-search --exhaustive-search 1`, every chain against every chain. Two complexes are "
        f"tied when any two of their chains reach TM-score {TM_SCORE} (normalised by either chain) or an E-value of "
        f"{FOLD_EVALUE:g} or less, or when they are tied by sequence: {fold_edges} tied pairs.")
    add(f"- **Pocket.** `3dgrep`: the pocket of every complex searched in an index of all {len(known.ids)} with the "
        f"settings of `3dgrep audit-split {' '.join(AUDIT_OPTIONS)}`. A pocket is shared when another complex matches "
        f"at least half of its residues and at least {MIN_MATCHED} of them, with the same amino acids, within {MAX_RMSD} Å "
        f"over CA, CB and the functional tip of the side chains. {found} of the {len(known.ids)} designated pockets are "
        f"found in at least one other complex, in {links} pairs of complexes. For the de-leaked split the pockets of the "
        f"other ligands that `audit-split` audits by itself are searched too ({others} more pockets), and two complexes "
        f"are tied when either holds any audited pocket of the other: {len(known.ties)} tied pairs.")
    add("")
    add("A split of each kind keeps tied complexes on one side: the groups are the connected components of the ties, "
        "and whole groups are dealt to the test set, in an order drawn from the seed, until it holds "
        f"{whole(TEST_SHARE)} of the complexes. Five seeds for each kind. Because a tie is never cut, no test complex of a "
        "sequence-disjoint split has a training complex at 30 % identity or more, and likewise for the other kinds.")
    add("")
    big = data["splits"]["groups"]["fold"]["largest"][0]
    add(f"Ties chain: the fold ties join {big} of the {len(known.ids)} complexes ({pct(big, len(known.ids))}) into one "
        "group (Rossmann-like and other nucleotide-binding folds, joined through intermediates), which is larger than a "
        f"test set and so always stays in training. The test sets of the fold-disjoint splits are drawn from the other "
        f"{len(known.ids) - big} complexes only, and are not a random sample of the benchmark.")
    add("")
    rows = []
    for scheme, title in SCHEMES:
        g = data["splits"]["groups"][scheme]
        tests = [len(c["test"]) for c in cells[scheme]]
        rows.append([title, g["groups"], ", ".join(str(v) for v in g["largest"]), g["singletons"],
                     f"{min(tests)}–{max(tests)}" if min(tests) != max(tests) else str(tests[0])])
    add("\n".join(table(["split", "groups", "largest groups (complexes)", "groups of one", "test complexes"], rows)))
    add("")
    add("A test pocket is **leaked** when a training complex of the **same ligand class** shares it. That is the kind "
        "of leak a ligand-class predictor can use. Shared with a training complex of any class is reported beside it.")
    add("")

    # ── table 1 ──
    add("## Table 1. Hidden 3D pocket leakage rate")
    add("")
    add("Share of the test complexes of each split that still have, in the training set: a sequence relative, a fold "
        "relative, their pocket in any complex, their pocket in a complex of the same ligand class. Mean ± standard "
        f"deviation over the {data['splits']['seeds']} seeds; the last column is the mean number of leaked test complexes "
        "over the mean size of the test set.")
    add("")
    rows = []
    for scheme, title in SCHEMES:
        col = {name: [share(sum(1 for r in c["rows"].values() if r[name]), len(c["rows"])) for c in cells[scheme]]
               for name in ("seq", "fold", "any", "same")}
        leaked = statistics.fmean(sum(1 for r in c["rows"].values() if r["same"]) for c in cells[scheme])
        size = statistics.fmean(len(c["rows"]) for c in cells[scheme])
        rows.append([title, mean_sd(col["seq"]), mean_sd(col["fold"]), mean_sd(col["any"]),
                     "**" + mean_sd(col["same"]) + "**", f"{leaked:.1f} / {size:.0f}"])
    add("\n".join(table(["split", "≥ 30 % identity in training", "fold relative in training",
                         "pocket in training, any class", "pocket in training, same class (leaked)", "leaked / test"], rows)))
    add("")

    # pair level
    shared = known.shared_pairs()
    kinds = [("sequence", "30 % identity or more: both splits keep them together"),
             ("fold", "below 30 % identity, fold-related: **hidden from a sequence-disjoint split**"),
             ("neither", "below 30 % identity and not fold-related: **hidden from both**")]
    rows = []
    for kind, title in kinds:
        every = [m for m in shared.values() if m["relation"] == kind]
        same = [m for m in every if m["same_class"]]
        rows.append([title, len(every), pct(len(every), len(shared)), len(same),
                     pct(len(same), sum(1 for m in shared.values() if m["same_class"]))])
    rows.append(["all", len(shared), "", sum(1 for m in shared.values() if m["same_class"]), ""])
    add("### Where the shared pockets are")
    add("")
    add("The same question without a split: every pair of complexes of which one holds the designated pocket of the "
        "other, by what the sequence search and the fold search say about the pair.")
    add("")
    add("\n".join(table(["pairs of complexes that share a pocket", "pairs", "share", "of one ligand class", "share"], rows)))
    add("")

    # agreement with the real command
    agree, differ, absent, incomplete, total = 0, [], 0, 0, 0
    all_leaked, small_rows, small = 0, 0, {}
    rows = []
    seconds = []
    for scheme, title in SCHEMES:
        sites, leaked, wrong, clean = [], [], 0, 0
        for c in cells[scheme]:
            audit = c["audit"]
            seconds.append(audit["wall_s"])
            sites.append(audit["sites"])
            leaked.append(audit["summary"]["leaked_sites"])
            clean += audit["exit"] == 0
            listed = set()
            for sid, ligand, verdict, _, matched, _, stopped in audit["rows"]:
                listed.add((sid, ligand))
                total += 1
                if verdict:
                    all_leaked += 1
                    if matched < MIN_MATCHED:
                        small.setdefault((sid, ligand, matched), set()).add(title)
                        small_rows += 1
                incomplete += bool(stopped)
                mine = bool(known.site_hits.get((sid, ligand), set()) & c["train"])
                if verdict == mine:
                    agree += 1
                else:
                    wrong += 1
                    differ.append(f"{ligand} of {sid} ({scheme}, seed {c['seed']}: audit-split says "
                                  f"{'leaked' if verdict else 'clean'})")
            absent += sum(1 for sid in c["test"] if (sid, known.entries[sid]["ligand"]) not in listed)
        rows.append([title, f"{statistics.fmean(sites):.0f}", f"{statistics.fmean(leaked):.1f}",
                     f"{min(leaked)}–{max(leaked)}", f"{clean} of {len(cells[scheme])}"])
    add("### Checked with the real command")
    add("")
    add(f"Every one of the {sum(len(v) for v in cells.values())} splits was written to a training folder and a test "
        f"folder, the training folder indexed, and the test folder audited with `{data['splits']['example']}` in its "
        "automatic mode, which finds the ligands itself and audits the pocket of each: the designated ligand and any "
        "other organic ligand of six heavy atoms or more in the file.")
    add("")
    add("\n".join(table(["split", "pockets audited a split", "leaked, mean", "leaked, range",
                         "audits that pass (exit status 0)"], rows)))
    add("")
    add(f"Over all {total} audited pockets the command's verdict and the all-against-all search behind the tables agree "
        f"in {agree}"
        + (f" and differ in {len(differ)}: {'; '.join(differ[:10])}" + (" …" if len(differ) > 10 else "") if differ
           else " and differ in none")
        + (f"; for {absent} test complexes the command did not list the designated ligand" if absent else "")
        + f". {incomplete} of those searches stopped at the seed limit. One audit of {len(cells['random'][0]['test'])} "
        f"test complexes against {len(cells['random'][0]['train'])} training complexes took "
        f"{statistics.fmean(seconds):.1f} s on average ({min(seconds):.1f}–{max(seconds):.1f} s), single-threaded search.")
    if small:
        add("")
        add(f"**Small sites.** {small_rows} of the {all_leaked} leaked verdicts are matches of fewer than {MIN_MATCHED} "
            f"residues. The command audits a site of {MIN_SITE} or {MIN_MATCHED - 1} residues too, and because such a "
            f"site cannot match {MIN_MATCHED} it has to match whole. None is a designated pocket (the smallest of those "
            f"has {min(e['pocket_residues'] for e in known.entries.values())} residues), so the tables above do not "
            "count them; all are sites of a second molecule in the file, and they are what is left of the leaked "
            "pockets under the fold-disjoint split: "
            + "; ".join(f"{ligand} of {sid} ({matched} residues; {', '.join(sorted(where))})"
                        for (sid, ligand, matched), where in sorted(small.items())) + ".")
    add("")
    buffers = sorted(name for name in listing["ligands"] if name in ADDITIVES)
    unlisted = [sid for sid in listing["unlisted"] if sid in known.pockets]
    common = sorted(listing["ligands"].items(), key=lambda kv: (-kv[1], kv[0]))
    present = sorted(pockets["additives"].items(), key=lambda kv: (-kv[1], kv[0]))
    add(f"**Buffer filter.** Run on the whole benchmark, the automatic mode audits {listing['sites']} pockets of "
        f"{len(listing['ligands'])} different ligands in {listing['complexes']} complexes"
        + f" of the {len(known.entries)} downloaded"
        + (f" (it does not list the designated ligand of {len(unlisted)} complexes of the study: "
           f"{', '.join(unlisted[:12])}{' …' if len(unlisted) > 12 else ''})" if unlisted
           else f", the designated ligand of each of the {len(known.ids)} complexes of the study among them")
        + ". "
        + ("None of them is on the exclusion list of buffers, salts, ions, cryoprotectants and detergents. "
           if not buffers else f"Of the exclusion list it still audits: {', '.join(buffers)}. ")
        + f"The files do hold such molecules: {sum(1 for _ in present)} ids of the list occur, the commonest being "
        + ", ".join(f"{name} (in {n} complexes)" for name, n in present[:10])
        + ". The ligands audited most often: " + ", ".join(f"{name} ({n})" for name, n in common[:14]) + ".")
    add("")

    # leak by class, sequence split
    add("### Which classes leak")
    add("")
    add("Test complexes of the sequence-disjoint and of the fold-disjoint splits, pooled over the five seeds (a complex "
        "counts once for every seed in which it is a test complex), by ligand class.")
    add("")
    rows = []
    for item in man["classes"]:
        row = [item["name"]]
        for scheme in ("sequence", "fold"):
            n = sum(1 for c in cells[scheme] for s in c["test"] if known.label[s] == item["name"])
            k = sum(1 for c in cells[scheme] for s in c["test"] if known.label[s] == item["name"] and c["rows"][s]["same"])
            row += [n, k, pct(k, n)]
        rows.append(row)
    add("\n".join(table(["class", "test, sequence-disjoint", "leaked", "rate", "test, fold-disjoint", "leaked", "rate"], rows)))
    add("")

    # pairs
    pairs = data["pairs"]
    add("### Concrete pairs")
    add("")
    add(f"{pairs['hidden']} pairs of complexes of one ligand class share a pocket below 30 % sequence identity (the two "
        f"lower rows of the table above); {pairs['hidden_apart']} of them were on opposite sides of at least one of the five "
        "sequence-disjoint splits. Shown: every pair that the fold search does not relate either; then, of the pairs a "
        "sequence-disjoint split did separate, the one with the most matched residues of every ligand class, then the "
        "best of the rest; each complex once. The complex whose pocket was searched is the test one. Sequence identity "
        "is given twice: what MMseqs2 found between any two chains of the pair, and an exact Smith-Waterman alignment "
        "(BLOSUM62, gap 11 + 1) of the two chains that line the pockets, as identical positions over aligned columns "
        "(a local alignment: a short one can be high by chance). "
        "TM-score likewise: the Foldseek search behind the split (3Di + amino-acid alignment, with its E-value), and a TM-align "
        "superposition of the pair (`foldseek --alignment-type 1`), the higher of the two normalisations, best chain "
        "pair.")
    add("")
    rows = []
    for p in pairs["pairs"]:
        a, b = known.entries[p["train"]], known.entries[p["test"]]
        identity, tm = known.identity(p["train"], p["test"]), known.tm(p["train"], p["test"])
        evalue = known.evalue(p["train"], p["test"])
        rows.append([f"{p['train']} ({a['ligand']})", f"{p['test']} ({b['ligand']})", known.label[p["test"]],
                     (whole(identity) if identity is not None else "none found") + f"; SW {whole(p['sw_identity'])} over "
                     f"{p['sw_columns']}",
                     (f"{tm:.3f} (E {evalue:.1e})" if tm is not None else f"< {KEEP_TM}") + "; TM-align "
                     + (f"{p['tmalign']:.3f}" if p["tmalign"] is not None else "-"),
                     f"{p['matched']} of {len(known.pockets[p['test']]['residues'])}", f"{p['rmsd']:.2f} Å",
                     ("sequence and fold" if p["relation"] == "neither" else "sequence")
                     + f"; apart in {p['apart']} of {len(cells['sequence'])} sequence-disjoint splits"])
    add("\n".join(table(["train_pdb (ligand)", "test_pdb (ligand)", "ligand class", "sequence identity",
                         "Foldseek TM-score", "pocket residues matched", "3dgrep functional RMSD", "hidden from"], rows)))
    add("")
    for p in pairs["pairs"]:
        a, b = known.entries[p["train"]], known.entries[p["test"]]
        add(f"- **{p['train']} / {p['test']}**: {a['protein'] or a['title']} ({a['title']}) and "
            f"{b['protein'] or b['title']} ({b['title']}).")
    add("")

    # ── table 2 ──
    add("## Table 2. Downstream ML metric inflation")
    add("")
    feats = data["predict"]["features"]
    add(f"A ligand-class predictor is trained on the training set of a sequence-disjoint split and asked for the class of "
        f"every test complex ({len(by_class)} classes; one guess in {len(by_class)} is {100.0 / len(by_class):.1f} %). It "
        f"never sees 3dgrep's output. Its inputs are {feats['pocket']} pocket numbers (the share of each amino acid among "
        f"the pocket's residues, and their number) and {feats['sequence']} sequence numbers of the chain that lines the "
        "pocket (the share of each amino acid, of each pair of neighbouring residues in a seven-class alphabet, and the "
        "length), scaled on the training set. Two learners: multinomial logistic regression "
        f"(L2 {data['predict']['l2']}, {data['predict']['steps']} steps of plain gradient descent from zero, nothing tuned) "
        "and 1-nearest neighbour. The test complexes are then divided by what the table above found: **leaked** (their "
        "pocket is in a training complex of the same class) and **disjoint** (it is not). A test complex whose class has "
        f"fewer than {MIN_TRAIN_PER_CLASS} training complexes is not scored, because no predictor could name its class.")
    if data["predict"]["numpy"] is None:
        add("")
        add("numpy was not available when this ran, so the logistic rows are missing.")
    add("")

    def subset_scores(scheme, model, pick):
        tops, f1s, sizes = [], [], []
        truth_all, pred_all = [], []
        for c in cells[scheme]:
            answers = predict[(scheme, c["seed"])].get(model)
            if answers is None:
                continue
            ids = [s for s in c["test"] if c["rows"][s]["evaluable"] and pick(c["rows"][s])]
            truth, pred = [known.label[s] for s in ids], [answers[s] for s in ids]
            top, f1 = scores_of(truth, pred)
            sizes.append(len(ids))
            truth_all += truth
            pred_all += pred
            if top is not None:
                tops.append(top)
                f1s.append(f1)
        return tops, f1s, sizes, scores_of(truth_all, pred_all)

    def inflation_table(scheme):
        rows = []
        for model, title in MODELS:
            if model not in predict[(scheme, 0)]:
                continue
            everything = subset_scores(scheme, model, lambda r: True)
            leaked = subset_scores(scheme, model, lambda r: r["same"])
            clean = subset_scores(scheme, model, lambda r: not r["same"])
            gap_top = leaked[3][0] - clean[3][0] if leaked[3][0] is not None and clean[3][0] is not None else None
            gap_f1 = leaked[3][1] - clean[3][1] if leaked[3][1] is not None and clean[3][1] is not None else None
            rows.append([title, f"{mean_sd(everything[0])} / {mean_sd(everything[1])}",
                         f"{mean_sd(leaked[0])} / {mean_sd(leaked[1])}", f"{mean_sd(clean[0])} / {mean_sd(clean[1])}",
                         f"{leaked[3][0]:.1f} % vs {clean[3][0]:.1f} %" if gap_top is not None else "-",
                         f"**{gap_top:+.1f}** / {gap_f1:+.1f}" if gap_top is not None else "-"])
        first = MODELS[0][0] if MODELS[0][0] in predict[(scheme, 0)] else MODELS[-1][0]
        sizes = (subset_scores(scheme, first, lambda r: True)[2], subset_scores(scheme, first, lambda r: r["same"])[2],
                 subset_scores(scheme, first, lambda r: not r["same"])[2])
        head = ["predictor", f"all scored test complexes ({statistics.fmean(sizes[0]):.0f} a seed)",
                f"pocket-leaked ({statistics.fmean(sizes[1]):.0f} a seed)",
                f"pocket-disjoint ({statistics.fmean(sizes[2]):.0f} a seed)", "Top-1 pooled over seeds, leaked vs disjoint",
                "inflation, points (Top-1 / Macro-F1, pooled)"]
        return table(head, rows), sizes

    lines, sizes = inflation_table("sequence")
    unscored = [sum(1 for s in c["test"] if not c["rows"][s]["evaluable"]) for c in cells["sequence"]]
    add("Cells are Top-1 accuracy / Macro-F1, mean ± standard deviation over the five seeds. Macro-F1 is averaged over "
        "the classes that occur in the subset. The last two columns pool the test complexes of all seeds.")
    add("")
    add("\n".join(lines))
    add("")
    add(f"Not scored for want of training complexes of their class: {statistics.fmean(unscored):.0f} test complexes a seed "
        f"on average ({min(unscored)}–{max(unscored)}).")
    add("")

    # class-matched
    add("### The same comparison inside each class")
    add("")
    add("Leaked and disjoint test complexes are not spread evenly over the classes (see \"Which classes leak\"), so part "
        "of the gap above could be that leaky classes are simply easier. Below, the comparison is made inside each class "
        "that has at least five leaked and five disjoint scored test complexes when the seeds are pooled, for the first "
        "predictor of the table; the last rows average the per-class differences.")
    add("")
    def class_matched(scheme):
        first = MODELS[0][0] if MODELS[0][0] in predict[(scheme, 0)] else MODELS[-1][0]
        per = {}
        for c in cells[scheme]:
            answers = predict[(scheme, c["seed"])][first]
            for sid in c["test"]:
                r = c["rows"][sid]
                if r["evaluable"]:
                    slot = per.setdefault(known.label[sid], {True: [0, 0], False: [0, 0]})[r["same"]]
                    slot[0] += 1
                    slot[1] += answers[sid] == known.label[sid]
        rows, gaps, weights = [], [], []
        for item in man["classes"]:
            slot = per.get(item["name"])
            if slot is None:
                continue
            both = slot[True][0] >= 5 and slot[False][0] >= 5
            gap = share(slot[True][1], slot[True][0]) - share(slot[False][1], slot[False][0]) if both else None
            if gap is not None:
                gaps.append(gap)
                weights.append(slot[True][0])
            rows.append([item["name"], slot[True][0], pct(slot[True][1], slot[True][0]), slot[False][0],
                         pct(slot[False][1], slot[False][0]), f"{gap:+.1f}" if gap is not None else "-"])
        rows.append([f"**mean over the {len(gaps)} classes with both**", "", "", "", "",
                     f"**{statistics.fmean(gaps):+.1f}**" if gaps else "-"])
        rows.append(["**the same, each class weighted by its leaked complexes**", "", "", "", "",
                     f"**{sum(g * w for g, w in zip(gaps, weights)) / sum(weights):+.1f}**" if gaps else "-"])
        return table(["class", "leaked, scored", "Top-1", "disjoint, scored", "Top-1", "difference, points"], rows)

    add("Sequence-disjoint split:")
    add("")
    add("\n".join(class_matched("sequence")))
    add("")
    add("Random split, where leaked test complexes are many (most of them also have a sequence relative in training, so "
        "this is the inflation of an unaudited split, not of the pocket alone):")
    add("")
    add("\n".join(class_matched("random")))
    add("")

    # other splits
    add("### The same predictor under the other splits")
    add("")
    add("Top-1 accuracy / Macro-F1 over all scored test complexes of each kind of split (mean ± standard deviation over "
        "the seeds), and the same leaked-against-disjoint comparison where a split has leaked test complexes.")
    add("")
    rows = []
    for scheme, title in SCHEMES:
        row = [title]
        for model, _ in MODELS:
            if model not in predict[(scheme, 0)]:
                continue
            tops, f1s, _, _ = subset_scores(scheme, model, lambda r: True)
            row.append(f"{mean_sd(tops)} / {mean_sd(f1s)}")
        rows.append(row)
    add("\n".join(table(["split"] + [title for model, title in MODELS if model in predict[("random", 0)]], rows)))
    add("")
    for scheme in ("random", "fold", "pocket"):
        leaked = sum(1 for c in cells[scheme] for r in c["rows"].values() if r["same"] and r["evaluable"])
        if leaked == 0:
            add(f"{names[scheme][0].upper() + names[scheme][1:]} split: no scored test complex is pocket-leaked, so "
                "there is nothing to compare.")
            add("")
            continue
        lines, _ = inflation_table(scheme)
        add(f"{names[scheme][0].upper() + names[scheme][1:]} split, leaked against disjoint:")
        add("")
        add("\n".join(lines))
        add("")

    # ── reproduce ──
    add("## How to reproduce")
    add("")
    add("```")
    add("python3 -I bench/fetch_holo.py                 # downloads the complexes bench/holo_manifest.json pins")
    add("python3 -I bench/fetch_mmseqs.py               # MMseqs2 into bench/bin/ (Foldseek is there from the comparison)")
    add("blood build --release -o 3dgrep")
    add("python3 -I bench/run_holo_leakage_study.py")
    add("```")
    add("")
    add(f"- Machine: {env['machine']}. Python {env['python']}"
        + (f", numpy {data['predict']['numpy']}" if data["predict"]["numpy"] else ", no numpy") + ".")
    add(f"- Versions: 3dgrep {env['versions']['3dgrep']}; MMseqs2 {env['versions']['mmseqs']}; Foldseek "
        f"{env['versions']['foldseek']}.")
    add(f"- `{data['cluster']['commands']['mmseqs']}` ({data['cluster']['seconds']['mmseqs']:.0f} s)")
    add(f"- `{data['cluster']['commands']['foldseek']}` ({data['cluster']['seconds']['foldseek']:.0f} s)")
    example = next(p for p in pockets["pockets"].values() if "command" in p)
    add(f"- `{listing['command']}` ({listing['wall_s']:.0f} s), for the list of ligands the command audits by itself")
    add(f"- `3dgrep index`: {pockets['index_text']} ({pockets['index_s']:.1f} s)")
    add(f"- `{example['command']}` and the like, one per complex, {pockets['workers']} at a time: "
        f"{pockets['wall_s']:.0f} s for {pockets['searches']} pockets; a pocket of fewer than {2 * MIN_MATCHED} residues is searched with the coverage "
        f"that asks for {MIN_MATCHED} of them, as `audit-split` does.")
    add(f"- `{data['splits']['example']}`, once per split.")
    if pairs["command"]:
        add(f"- `{pairs['command']}`")
    add("")
    add("## The first pass")
    add("")
    add("The first version of this report audited the 247 structures of the catalytic-site corpus that hold a ligand "
        "(286 pockets, crystallization buffers among them) with a floor of four matched residues. Under that looser "
        "rule 31.8 % of the test pockets of a random split, 16.0 % of a sequence-disjoint one and 15.4 % of a "
        "fold-disjoint one had a match in training; asking for six residues cut those to 18.8 %, 1.5 % and 0.7 %. This "
        "study replaces it: a corpus built for the question, buffers filtered out, six residues and 1.0 Å throughout, and "
        "ligand classes, which the first pass did not have. `bench/run_split_leakage.py` still runs the first pass; its "
        "report now goes to `bench/tmp/`.")
    add("")
    with open(REPORT + ".part", "w", encoding="utf-8") as handle:
        handle.write("\n".join(out))
    os.replace(REPORT + ".part", REPORT)


# ── main ─────────────────────────────────────────────────────────────────────────────────────

STEPS = ["cluster", "pockets", "splits", "predict", "pairs"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default=",".join(STEPS + ["report"]),
                        help="comma-separated: " + ", ".join(STEPS + ["report"]) + " (default: all)")
    parser.add_argument("--seeds", type=int, default=SEEDS, help=f"how many splits of each kind (default {SEEDS})")
    args = parser.parse_args()
    wanted = set(args.only.split(","))

    def log(message):
        print(message, flush=True)

    data = {}
    if os.path.exists(RAW):
        with open(RAW, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    if wanted & set(STEPS):
        for path in (GREP3D, MMSEQS, FOLDSEEK, MANIFEST, DATA):
            if not os.path.exists(path):
                sys.exit("missing: " + os.path.relpath(path, ROOT))
        data["environment"] = {
            "date": time.strftime("%Y-%m-%d"), "machine": sl.machine_text(), "python": platform.python_version(),
            "versions": {"3dgrep": sl.version_of([GREP3D, "--version"]), "mmseqs": sl.version_of([MMSEQS, "version"]),
                         "foldseek": sl.version_of([FOLDSEEK, "version"])}}
        scratch = tempfile.mkdtemp(prefix="3dgrep_holo_")
        try:
            for at, name in enumerate(STEPS):
                if name not in wanted:
                    continue
                absent = [earlier for earlier in STEPS[:at] if earlier not in data and earlier != "predict"]
                if absent:
                    sys.exit(f"run the `{absent[0]}` step first")
                log(f"{name} ...")
                started = time.time()
                if name == "cluster":
                    data[name] = step_cluster(log, data, scratch)
                elif name == "pockets":
                    data[name] = step_pockets(log, data, scratch)
                elif name == "splits":
                    data[name] = step_splits(log, data, scratch, args.seeds)
                elif name == "predict":
                    data[name] = step_predict(log, data, scratch)
                else:
                    data[name] = step_pairs(log, data, scratch)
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
