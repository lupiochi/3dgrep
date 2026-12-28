#!/usr/bin/env python3
"""3dgrep v2 on the holo split-leakage benchmark: the re-verification of bench/PAPER_BENCHMARK.md.

    python3 -I bench/run_paper_holo.py

Runs the `pockets` and `splits` steps of bench/run_holo_leakage_study.py with the v2 binary
(bench/bin/3dgrep_v2, index format 3DGIDX05) on all 1,112 complexes of bench/holo_manifest.json,
and writes bench/holo_leakage_v2.json. The sequence and fold relations between the complexes
(MMseqs2, Foldseek) are those of the v0.1 study, read from bench/holo_leakage.json: they do not
depend on 3dgrep. Nothing of the v0.1 study is overwritten. This script makes no network request.
"""

import importlib.util
import json
import os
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


hs = sibling("run_holo_leakage_study")
sl = hs.sl

GREP3D = os.path.join(HERE, "bin", "3dgrep_v2")
OUT = os.path.join(HERE, "holo_leakage_v2.json")
hs.GREP3D = GREP3D
hs.INDEX = os.path.join(HERE, "index", "holo_v2.3dg")


def pocket_query(entry, ligand, coverage):
    """The search `audit-split` makes for one pocket: every hit, with a fixed E-value scale (the
    verdict reads the residues matched and the RMSD, not the E-value)."""
    cmd = [GREP3D, "query", hs.INDEX, "-s", os.path.join(HERE, entry["path"]), "--ligand", ligand,
           "--radius", str(hs.RADIUS), "--coverage", repr(coverage), "--max-rmsd", str(hs.MAX_RMSD),
           "--calibrate", "fixed", "--sort", "rmsd", "--max-hits", "1000000", "--json"]
    done = hs.run(cmd, {"BLOOD_THREADS": "1"})
    if done["code"] != 0:
        return None, done["stderr"].strip()[-300:], done["wall_s"], cmd
    return json.loads(done["stdout"]), "", done["wall_s"], cmd


def site_of(job):
    entry, ligand = job
    report, why, wall, cmd = pocket_query(entry, ligand, hs.COVERAGE)
    if report is not None and hs.site_coverage(len(report["residues"])) != hs.COVERAGE:
        more = pocket_query(entry, ligand, hs.site_coverage(len(report["residues"])))
        report, why, wall, cmd = more[0], more[1], wall + more[2], more[3]
    if report is None:
        return entry["id"], ligand, {"error": why, "seconds": wall}
    best = {}
    for hit in report["hits"]:
        target = sl.entry_of(hit["structure"])
        if target == entry["id"] or hit["matched"] < min(hs.MIN_MATCHED, len(report["residues"])):
            continue
        row = [target, hit["matched"], round(hit["rmsd"], 3), round(hit["seq_identity"], 3),
               hit["pairs"][0]["hit"].split(":")[0]]
        old = best.get(target)
        if old is None or (row[1], -row[2]) > (old[1], -old[2]):
            best[target] = row
    return entry["id"], ligand, {"residues": report["residues"], "coverage": hs.site_coverage(len(report["residues"])),
                                 "truncated": report["truncated"], "skipped_structures": report["skipped_structures"],
                                 "hits": sorted(best.values()), "seconds": wall, "command": hs.shown(cmd)}


hs.pocket_query = pocket_query
hs.site_of = site_of


def main():
    def log(text):
        print(text, flush=True)

    with open(hs.RAW) as handle:
        old = json.load(handle)
    data = {"cluster": old["cluster"]}
    if os.path.exists(OUT) and "--splits-only" in sys.argv:
        with open(OUT) as handle:
            data = dict(json.load(handle), cluster=old["cluster"])
    started = time.time()
    os.makedirs(os.path.join(HERE, "tmp"), exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="holo_v2_", dir=os.path.join(HERE, "tmp")) as scratch:
        if "pockets" not in data:
            log("pockets")
            data["pockets"] = hs.step_pockets(log, data, scratch)
            with open(OUT, "w") as out:
                json.dump({k: v for k, v in data.items() if k != "cluster"}, out)
        log("splits")
        data["splits"] = hs.step_splits(log, data, scratch, hs.SEEDS)
    data["seconds"] = time.time() - started
    data["binary"] = os.path.relpath(GREP3D, ROOT)
    with open(OUT, "w") as out:
        json.dump({k: v for k, v in data.items() if k != "cluster"}, out)
    pockets = data["pockets"]["pockets"]
    read = sum(1 for p in pockets.values() if "error" not in p)
    log(f"{read}/{len(pockets)} designated pockets read")
    for scheme, title in hs.SCHEMES:
        runs = [r for r in data["splits"]["runs"] if r["scheme"] == scheme]
        leaked = [r["audit"]["summary"]["leaked_sites"] for r in runs]
        log(f"{title}: leaked pockets {leaked}; audits passing {sum(1 for r in runs if r['audit']['exit'] == 0)} of {len(runs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
