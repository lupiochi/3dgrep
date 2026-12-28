#!/usr/bin/env python3
"""3dgrep v2.1 on the holo split-leakage benchmark (section 5), on a laptop.

    python3 -I bench/run_v21_holo.py            the pockets and the 4 x 5 splits
    python3 -I bench/run_v21_holo.py report     the tables, from bench/holo_leakage_v21.json

The study is that of bench/run_paper_holo.py (v2.0) with the frozen v2.1 binary: the same 1,112
complexes, the same five seeds, the same test share, and the sequence and fold relations of the
v0.1 study (bench/holo_leakage.json). What differs from the v2.0 script:

  * every child process goes through bench/guard.py (one at a time, nice -n 15, stopped at
    14 GiB), and nothing runs unless src/ is the frozen one;
  * the index and the split folders are made outside the package (../corpora), with hard links;
  * the pocket searches that build the pocket groups pass `--knobs tip_cap=0`, so that the
    `--max-rmsd 1.0` of `query --ligand` bounds the plain least-squares RMSD, as the limit of
    `audit-split` does. Without it `query` would bound the capped fit statistic.

Nothing here makes a network request.
"""

import importlib.util
import json
import os
import statistics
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
PH = sibling("run_paper_holo")
hs = PH.hs
sl = hs.sl

GREP3D = os.path.join(HERE, "bin", "3dgrep_v21")
OUT = os.path.join(HERE, "holo_leakage_v21.json")
V20 = os.path.join(HERE, "holo_leakage_v2.json")
INDEX = os.path.join(guard.OUTSIDE, "index_v21", "holo_v21.3dg")
THREADS = int(os.environ.get("V21_THREADS", "6"))


def pocket_query(entry, ligand, coverage):
    """The search `audit-split` makes for one pocket, through `query`: every hit, the limit on
    the plain RMSD."""
    cmd = [GREP3D, "query", INDEX, "-s", os.path.join(HERE, entry["path"]), "--ligand", ligand,
           "--radius", str(hs.RADIUS), "--coverage", repr(coverage), "--max-rmsd", str(hs.MAX_RMSD),
           "--knobs", "tip_cap=0", "--calibrate", "fixed", "--sort", "rmsd", "--max-hits", "1000000", "--json"]
    done = hs.run(cmd, {"BLOOD_THREADS": str(THREADS)})
    if done["code"] != 0:
        return None, done["stderr"].strip()[-300:], done["wall_s"], cmd
    return json.loads(done["stdout"]), "", done["wall_s"], cmd


def wire():
    guard.frozen_or_exit()
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    os.makedirs(guard.SCRATCH, exist_ok=True)
    PH.GREP3D = hs.GREP3D = GREP3D
    hs.INDEX = INDEX
    hs.THREADS = THREADS
    hs.WORKERS = 1
    guard.install(hs, "run", "env")
    guard.install(sl, "run", "env")
    PH.pocket_query = pocket_query
    hs.pocket_query = pocket_query


def step_run(log):
    wire()
    with open(hs.RAW) as handle:
        old = json.load(handle)
    data = {"cluster": old["cluster"]}
    if os.path.exists(OUT):
        with open(OUT) as handle:
            data = dict(json.load(handle), cluster=old["cluster"])

    def save():
        with open(OUT, "w") as out:
            json.dump({k: v for k, v in data.items() if k != "cluster"}, out)

    started = time.time()
    with tempfile.TemporaryDirectory(prefix="holo_v21_", dir=guard.SCRATCH) as scratch:
        if "pockets" not in data:
            log("pockets")
            data["pockets"] = hs.step_pockets(log, data, scratch)
            data["pockets"]["index_bytes"] = os.path.getsize(INDEX)
            save()
        if "splits" not in data:
            log("splits")
            data["splits"] = hs.step_splits(log, data, scratch, hs.SEEDS)
    data["seconds"] = data.get("seconds", 0) + time.time() - started
    data["binary"] = os.path.relpath(GREP3D, ROOT)
    data["threads"] = THREADS
    data["stopped"] = [list(k) for k in guard.KILLED]
    save()
    return data


def checks(data, cluster):
    """What the report states about the audit's own verdicts, counted from the stored rows:
    the largest RMSD of a site called leaked, and whether `audit-split` and the all-against-all
    `query` searches agree on each designated pocket of each test set."""
    worst, agree, differ = 0.0, 0, []
    known = hs.Known(dict(data, cluster=cluster))
    for run in data["splits"]["runs"]:
        for row in run["audit"]["rows"]:
            if row[2]:
                worst = max(worst, row[5])
        held = set(run["test"])
        train = set(known.ids) - held
        for sid, row in run["audit"]["designated"].items():
            mine = bool(known.shared(sid, train, False))
            if mine == bool(row[0]):
                agree += 1
            else:
                differ.append((run["scheme"], run["seed"], sid, bool(row[0]), mine))
    pocket_worst = max((h[2] for p in data["pockets"]["pockets"].values() if "error" not in p for h in p["hits"]),
                       default=0.0)
    return {"worst_leaked_rmsd": worst, "worst_pocket_hit_rmsd": pocket_worst, "agree": agree, "differ": differ}


def facts(data):
    pockets = data["pockets"]["pockets"]
    good = [p for p in pockets.values() if "error" not in p]
    return {"read": len(good), "of": len(pockets), "found": sum(1 for p in good if p["hits"]),
            "listed": data["pockets"]["listing"]["sites"], "complexes": data["pockets"]["listing"]["complexes"],
            "left_out": data["pockets"]["listing"]["left_out"],
            "groups": data["splits"]["groups"]["pocket"]["groups"]}


def step_report(log):
    with open(OUT) as handle:
        new = json.load(handle)
    with open(V20) as handle:
        v20 = json.load(handle)
    with open(hs.RAW) as handle:
        v01 = json.load(handle)
    a, b = facts(new), facts(v20)
    log("| | v2.1 (this laptop) | v2.0 (delta) |")
    log("|---|---:|---:|")
    log(f"| Index of the 1,112 complexes | {new['pockets'].get('index_bytes', 0) / 2 ** 20:.1f} MiB | 39.5 MiB |")
    log(f"| Designated pockets read | {a['read']:,} of {a['of']:,} | {b['read']:,} of {b['of']:,} |")
    log(f"| Pockets found by `audit-split` without naming a ligand | {a['listed']:,} in {a['complexes']:,} | {b['listed']:,} in {b['complexes']:,} |")
    log(f"| Pockets left out as smaller than `--min-matched` | {a['left_out']} | {b['left_out']} |")
    log(f"| Designated pockets found again in another complex | {a['found']} | {b['found']} |")
    log(f"| Pocket groups | {a['groups']} | {b['groups']} |")
    log("")
    log("| Split | v2.1: leaked pockets per seed | of pockets | passing | v2.0: leaked per seed | passing | v0.1: leaked per seed | passing |")
    log("|---|---|---|---:|---|---:|---|---:|")
    for scheme, title in hs.SCHEMES:
        cells = []
        for which, source in (("v21", new), ("v20", v20), ("v01", v01)):
            runs = [r for r in source["splits"]["runs"] if r["scheme"] == scheme]
            leaked = ", ".join(str(r["audit"]["summary"]["leaked_sites"]) for r in runs)
            passing = f"{sum(1 for r in runs if r['audit']['exit'] == 0)} of {len(runs)}"
            if which == "v21":
                sites = [r["audit"]["summary"]["sites"] for r in runs]
                cells += [leaked, f"{min(sites)}–{max(sites)}", passing]
            else:
                cells += [leaked, passing]
        log(f"| {title} | " + " | ".join(cells) + " |")
    log("")
    found = checks(new, v01["cluster"])
    log(f"largest RMSD of a site `audit-split` calls leaked: {found['worst_leaked_rmsd']:.3f} Å (limit {hs.MAX_RMSD})")
    log(f"largest RMSD of a hit of the pocket searches: {found['worst_pocket_hit_rmsd']:.3f} Å")
    log(f"designated test pockets on which `audit-split` and the `query` searches agree: {found['agree']:,}; "
        f"differ: {len(found['differ'])}")
    by = {}
    for scheme, seed, sid, audit, mine in found["differ"]:
        by.setdefault((scheme, "audit only" if audit else "query only"), []).append(f"{sid}/{seed}")
    for (scheme, kind), ids in sorted(by.items()):
        log(f"  {scheme}, {kind}: {len(ids)} ({', '.join(ids[:8])}{' …' if len(ids) > 8 else ''})")
    walls = [r["audit"]["wall_s"] for r in new["splits"]["runs"]]
    builds = [r["audit"]["index_s"] for r in new["splits"]["runs"]]
    log(f"audit-split wall per split: median {statistics.median(walls):.1f} s, max {max(walls):.1f} s; "
        f"index of a training set: median {statistics.median(builds):.1f} s ({new.get('threads')} threads, not an idle machine); "
        f"whole study {new['seconds']:.0f} s; children stopped by the watchdog: {len(new.get('stopped', []))}")


def main():
    def log(text):
        print(text, flush=True)

    if len(sys.argv) > 1 and sys.argv[1] == "report":
        step_report(log)
        return 0
    step_run(log)
    step_report(log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
