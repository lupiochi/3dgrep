#!/usr/bin/env python3
"""3dgrep v2 beside Folddisco on AlphaFold's models of all of Swiss-Prot (about 542,000
proteins), the largest corpus of bench/PAPER_BENCHMARK.md.

    python3 -I bench/run_swissprot_542k.py fetch     the models, straight out of the archive
    python3 -I bench/run_swissprot_542k.py index     both indexes: size, build time, peak memory
    python3 -I bench/run_swissprot_542k.py query     the 15 templates of the human proteome study
    python3 -I bench/run_swissprot_542k.py report    the tables, as Markdown, on standard output
    python3 -I bench/run_swissprot_542k.py clean     delete the models and the indexes

Disk. `fetch` looks at the free space first and does nothing with less than 45 GB. The archive
(`swissprot_cif_v<N>.tar`, tens of GB of gzip-compressed mmCIF) is never written to disk: it is
read from the network as a stream and each model is unpacked as it goes by, so the space used
is that of the unpacked models alone. The fetch stops, and can be started again where it
stopped, when the free space falls under a reserve (`--reserve`, 10 GB). A broken connection is
picked up at the byte it broke at, and a second `fetch` continues after the last model written.

What can be judged. Nothing says which of 542,000 proteins hold which site, so most hits here
have no label. The human proteins among them do (the annotations of the human proteome study),
so each search is judged on those alone, as a check that what was found among 20,000 proteins
is still found, and still ranked first, among 27 times as many. The rest is counted, by
E-value. Results go to bench/paper_swissprot.json.
"""

import argparse
import gzip
import hashlib
import http.client
import importlib.util
import json
import os
import re
import shutil
import statistics
import sys
import tarfile
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


F = sibling("fetch_human_proteome")

ARCHIVE_NAME = re.compile(r"\b(swissprot_cif_v(\d+)\.tar)\b")
OUT_DIR = os.path.join(HERE, "swissprot_afdb")
CIF_DIR = os.path.join(OUT_DIR, "cif")
STATE = os.path.join(OUT_DIR, "fetch_state.json")
WORK = os.path.join(OUT_DIR, "index")
INDEX = {"v2": os.path.join(WORK, "v2.3dg"), "folddisco": os.path.join(WORK, "folddisco", "index")}
RAW = os.path.join(HERE, "paper_swissprot.json")
MIN_FREE_BYTES = 45 * 1000 ** 3
THREADS = 12
WARM_RUNS = 3
E_LEVELS = [0.01, 0.1, 1.0, 10.0]
GIB = 1024 ** 3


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


def free_bytes():
    folder = OUT_DIR if os.path.isdir(OUT_DIR) else HERE
    return shutil.disk_usage(folder).free


# ── fetch ────────────────────────────────────────────────────────────────────────────────────

def patient_open(url, start=None):
    """`F.http_open`, tried again for a few minutes when the server refuses or drops the
    connection, as the EBI server does now and then."""
    for attempt in range(1, 9):
        try:
            return F.http_open(url, start) if start else F.http_open(url)
        except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
            if attempt == 8 or isinstance(error, urllib.error.HTTPError):
                raise
            log(f"  {url.rsplit('/', 1)[-1] or 'listing'}: {error}; trying again ({attempt})")
            time.sleep(min(120, 15 * attempt))


class Stream:
    """The archive as a forward-only file read over HTTP from byte `start`. A read that fails is
    tried again from the byte it failed at, so a dropped connection costs nothing but time."""

    def __init__(self, url, start):
        self.url = url
        self.pos = start
        self.response = None
        with patient_open(url) as first:
            self.total = int(first.headers["Content-Length"])
            self.stamp = {"last_modified": first.headers.get("Last-Modified"), "etag": first.headers.get("ETag")}

    def read(self, size):
        tries = 0
        while True:
            if self.pos >= self.total:
                return b""
            try:
                if self.response is None:
                    self.response = F.http_open(self.url, self.pos)
                    if self.pos and self.response.status != 206:
                        raise OSError("the server does not serve byte ranges")
                block = self.response.read(size)
                if not block:
                    raise OSError("the connection ended early")
                self.pos += len(block)
                return block
            except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
                self.close()
                tries += 1
                if tries > 12:
                    raise
                log(f"  connection lost at byte {self.pos} ({error}); trying again ({tries})")
                time.sleep(min(120, 10 * tries))

    def close(self):
        if self.response is not None:
            try:
                self.response.close()
            except OSError:
                pass
            self.response = None


def newest(listing):
    found = {int(version): name for name, version in ARCHIVE_NAME.findall(listing)}
    return (found[max(found)], max(found)) if found else None


def corpus_digest():
    """Name and size of every model, sorted, hashed: what `fetch` left on disk, in one line."""
    digest = hashlib.sha256()
    count = size = 0
    for name in sorted(os.listdir(CIF_DIR)):
        if not name.endswith(".cif"):
            continue
        bytes_ = os.path.getsize(os.path.join(CIF_DIR, name))
        digest.update(f"{name}\t{bytes_}\n".encode())
        count += 1
        size += bytes_
    return {"models": count, "bytes": size, "listing_sha256": digest.hexdigest()}


def step_fetch(data, args):
    free = free_bytes()
    if free < MIN_FREE_BYTES:
        data["fetch"] = {"skipped": f"{free / 1e9:.0f} GB free, under the {MIN_FREE_BYTES / 1e9:.0f} GB this needs"}
        save(data)
        sys.exit(f"abort: {data['fetch']['skipped']}; nothing was downloaded")
    os.makedirs(CIF_DIR, exist_ok=True)
    state = {"offset": 0, "members": 0, "extracted": 0, "refused": 0, "other": 0, "later_windows": 0, "done": False}
    if os.path.exists(STATE):
        with open(STATE) as handle:
            state = json.load(handle)
    if state["done"]:
        log("already fetched; `clean` removes it")
    else:
        with patient_open(F.LISTING_URL) as response:
            hit = newest(response.read(8 << 20).decode("utf-8", "replace"))
        if not hit:
            sys.exit(f"abort: {F.LISTING_URL} lists no swissprot_cif_v*.tar")
        name, version = hit
        if state.get("archive") not in (None, name):
            sys.exit(f"abort: the fetch began with {state['archive']} and the server now has {name}; `clean` first")
        stream = Stream(F.LISTING_URL + name, state["offset"])
        if state.get("stamp") not in (None, stream.stamp):
            sys.exit("abort: the archive changed on the server since the fetch began; `clean` first")
        state.update(archive=name, version=version, archive_bytes=stream.total, stamp=stream.stamp, url=F.LISTING_URL + name)
        log(f"{name}: {stream.total / 1e9:.1f} GB, from byte {state['offset']}; {free / 1e9:.0f} GB free")
        reserve = int(args.reserve * 1000 ** 3)
        started = time.time()
        base = state["offset"]
        stopped = None
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            for member in archive:
                state["members"] += 1
                inner = member.name[2:] if member.name.startswith("./") else member.name
                match = F.MEMBER_NAME.match(inner)
                if not match or not member.isreg() or match.group(4) != "cif":
                    state["other"] += 1
                else:
                    if int(match.group(2)) != 1:
                        state["later_windows"] += 1
                    out_path = os.path.join(CIF_DIR, f"AF-{match.group(1)}-F{int(match.group(2))}-model_v{match.group(3)}.cif")
                    written = 0
                    try:
                        with gzip.GzipFile(fileobj=archive.extractfile(member)) as packed, open(out_path + ".tmp", "wb") as out:
                            while True:
                                block = packed.read(F.CHUNK)
                                if not block:
                                    break
                                written += len(block)
                                if written > F.MAX_MODEL_BYTES:
                                    raise OSError("larger than any AlphaFold model")
                                out.write(block)
                        os.replace(out_path + ".tmp", out_path)
                        state["extracted"] += 1
                    except (EOFError, gzip.BadGzipFile, tarfile.TarError) as error:
                        state["refused"] += 1
                        log(f"  refused {inner}: {error}")
                        if os.path.exists(out_path + ".tmp"):
                            os.remove(out_path + ".tmp")
                # `archive.offset` is where the next member's header starts, counted from `base`.
                state["offset"] = base + archive.offset
                if state["members"] % 5000 == 0:
                    with open(STATE + ".part", "w") as out:
                        json.dump(state, out)
                    os.replace(STATE + ".part", STATE)
                    if state["members"] % 25000 == 0:
                        log(f"  {state['extracted']} models, {state['offset'] / 1e9:.1f} of {stream.total / 1e9:.1f} GB read, "
                            f"{time.time() - started:.0f} s")
                    if free_bytes() < reserve:
                        stopped = f"stopped with {free_bytes() / 1e9:.0f} GB free (reserve {args.reserve:g} GB)"
                        break
                if args.limit and state["extracted"] >= args.limit:
                    stopped = f"stopped at the {args.limit} models asked for"
                    break
        stream.close()
        state["done"] = stopped is None
        state["seconds"] = state.get("seconds", 0) + time.time() - started
        with open(STATE + ".part", "w") as out:
            json.dump(state, out)
        os.replace(STATE + ".part", STATE)
        if stopped:
            log(stopped)
    summary = dict(state, **corpus_digest())
    summary["free_bytes_before"] = free
    summary["free_bytes_after"] = free_bytes()
    data["fetch"] = summary
    save(data)
    log(f"{summary['models']} models, {summary['bytes'] / 1e9:.1f} GB unpacked; {summary['refused']} refused; "
        f"{summary['later_windows']} later windows of long proteins; {summary['free_bytes_after'] / 1e9:.0f} GB free")


# ── index ────────────────────────────────────────────────────────────────────────────────────

def step_index(data, args):
    U = sibling("run_paper_human")
    P, H, C = U.P, U.H, U.C
    out = data.setdefault("index", {})
    out["machine"] = P.idle_or_exit(args)
    out["models"] = sum(1 for name in os.listdir(CIF_DIR) if name.endswith(".cif"))
    os.makedirs(WORK, exist_ok=True)
    env = {"BLOOD_THREADS": str(args.threads)}
    wanted = args.only.split(",") if args.only else ["v2", "folddisco"]
    if "v2" in wanted:
        if os.path.exists(INDEX["v2"]):
            os.remove(INDEX["v2"])
        out["v2"] = U.built([P.V2, "index", CIF_DIR, "--out", INDEX["v2"]], env, INDEX["v2"])
        log(f"  v2: {out['v2']['bytes'] / GIB:.2f} GiB in {out['v2']['wall_s']:.0f} s, peak {out['v2']['peak_rss'] / GIB:.2f} GiB  "
            f"{out['v2'].get('summary', '')} {out['v2'].get('error', '')}")
        save(data)
    if "folddisco" in wanted:
        folder = os.path.dirname(INDEX["folddisco"])
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        cmd = [C.FOLDDISCO, "index", "-p", CIF_DIR, "-i", INDEX["folddisco"], "-t", str(args.threads)]
        done = H.run_watched(cmd, None, rss_limit=int(args.rss_limit * GIB), time_limit=args.time_limit * 3600)
        row = {"command": C.shown(cmd), "code": done["code"], "wall_s": done["wall_s"], "peak_rss": done["peak_rss"],
               "bytes": C.folder_bytes(folder), "structures": out["models"], "stopped": done.get("stopped")}
        if done["code"] != 0:
            row["error"] = done.get("stopped") or C.last_lines(done["stderr"] or done["stdout"], 2)
        out["folddisco"] = row
        log(f"  folddisco: {row['bytes'] / GIB:.2f} GiB in {row['wall_s']:.0f} s, peak {row['peak_rss'] / GIB:.2f} GiB {row.get('error', '')}")
        save(data)


# ── query ────────────────────────────────────────────────────────────────────────────────────

def step_query(data, args):
    U = sibling("run_paper_human")
    P, H, C = U.P, U.H, U.C
    P.THREADS = args.threads
    proteome = H.Proteome()
    corpus = H.tier2_corpus()
    index = data.get("index", {})
    arms = [("v2", "3dgrep v2 (default)", []), ("v2_fixed", "3dgrep v2, `--calibrate fixed`", ["--calibrate", "fixed"]),
            ("v2_flex", "3dgrep v2, `--flexible`", ["--flexible"])]
    arms = [a for a in arms if not index.get("v2", {}).get("error")]
    with_folddisco = "folddisco" in index and not index["folddisco"].get("error")
    out = {"machine": P.idle_or_exit(args), "threads": args.threads, "warm": WARM_RUNS, "queries": {}, "order": [],
           "labels": {key: label for key, label, _ in arms}, "human_proteins": len(proteome.known)}
    out["labels"]["folddisco"] = "Folddisco (default)"
    for name, kind, split, structure, residues, truth in H.plddt_queries(proteome, corpus):
        selectors = residues.split(",")
        cell = {"kind": kind, "split": split, "positives": len(truth["positives"]), "arms": {}}

        def one(key):
            if key == "folddisco":
                return C.folddisco_query(INDEX["folddisco"], structure, C.folddisco_residues(selectors), threads=args.threads)
            extra = next(e for k, _, e in arms if k == key)
            return P.grep_query(P.V2, INDEX["v2"], structure, selectors, extra)

        for key in [a[0] for a in arms] + (["folddisco"] if with_folddisco else []):
            runs = [one(key) for _ in range(WARM_RUNS + 1)]
            last = runs[-1]
            if "error" in last:
                cell["arms"][key] = {"error": last["error"], "command": last["command"]}
                log(f"  {name} [{key}]: ERROR {last['error']}")
                continue
            everything = {}
            for m in last["matches"]:
                everything.setdefault(m["id"], m)
            human, _ = H.annotate(last, proteome)
            judged = H.judged(human, truth)
            keep = {"command": last["command"], "first_run_ms": runs[0]["wall_s"] * 1000.0,
                    "process_ms": statistics.median(r["wall_s"] for r in runs[1:]) * 1000.0,
                    "peak_rss": max(r["peak_rss"] for r in runs[1:]), "structures_hit": len(everything),
                    "matches": len(last["matches"]), "human_structures_hit": len({m["id"] for m in human}),
                    "truncated": last.get("truncated", False), "sigma0": last.get("sigma0"),
                    "human": {k: judged[k] for k in ("positives", "tp", "fp", "roc1", "average_precision", "tp_before_first_fp")}}
            if "elapsed_ms" in last:
                keep["search_ms"] = statistics.median(r["elapsed_ms"] for r in runs[1:])
            if last["matches"] and last["matches"][0].get("evalue") is not None:
                first = {}
                for m in human:
                    first.setdefault(m["id"], m)
                wrong = {w["id"] for w in judged["wrong"]}
                keep["by_evalue"] = {str(x): {
                    "structures": sum(1 for m in everything.values() if m["evalue"] <= x),
                    "human_tp": sum(1 for sid in judged["found"] if first[sid]["evalue"] <= x),
                    "human_fp": sum(1 for sid in wrong if first[sid]["evalue"] <= x)} for x in E_LEVELS}
                # Where the first human protein that is no positive stands among all 542k: how many
                # unlabelled proteins of other species rank between the human positives.
                order = list(everything)
                keep["rank_of_last_human_tp"] = max((order.index(m["model"]) + 1 for m in first.values()
                                                     if m["id"] in set(judged["found"])), default=None)
            cell["arms"][key] = keep
            log(f"  {name} [{key}]: {keep['structures_hit']} proteins hit, human {keep['human']['tp']}/{keep['human']['positives']} "
                f"positives and {keep['human']['fp']} false; {keep['process_ms']:.0f} ms")
        out["queries"][name] = cell
        out["order"].append(name)
        data["query"] = out
        save(data)


# ── report ───────────────────────────────────────────────────────────────────────────────────

def spread(values):
    values = sorted(values)
    if not values:
        return None, None
    p95 = values[min(len(values) - 1, int(round(0.95 * (len(values) - 1))))]
    return statistics.median(values), p95


def step_report(data):
    fetch = data.get("fetch")
    if fetch:
        if fetch.get("skipped"):
            print(f"Not run: {fetch['skipped']}.")
            return
        print(f"`{fetch['archive']}` ({fetch['archive_bytes'] / 1e9:.1f} GB, {fetch['stamp']['last_modified']}): "
              f"{fetch['models']} models, {fetch['bytes'] / 1e9:.1f} GB unpacked, {fetch['refused']} refused, "
              f"read as a stream in {fetch.get('seconds', 0) / 60:.0f} min; listing sha256 `{fetch['listing_sha256']}`.\n")
    index = data.get("index")
    if index:
        print("| Index | Models | Size | KiB / model | Build time | Peak RSS |\n|---|---:|---:|---:|---:|---:|")
        for key, label in (("v2", "3dgrep v2 (`3DGIDX05`)"), ("folddisco", "Folddisco")):
            b = index.get(key)
            if not b:
                continue
            n = b.get("structures") or index["models"]
            note = f" — {b['error']}" if b.get("error") else ""
            print(f"| {label}{note} | {n} | {b['bytes'] / GIB:.2f} GiB | {b['bytes'] / 1024 / n:.1f} | "
                  f"{b['wall_s'] / 60:.1f} min | {b['peak_rss'] / GIB:.2f} GiB |")
        if index.get("v2", {}).get("summary"):
            print(f"\n`v2`: {index['v2']['summary']}")
        print()
    query = data.get("query")
    if query:
        keys = [k for k in query["labels"] if any(k in query["queries"][n]["arms"] for n in query["order"])]
        print(f"**Query time over the {len(query['order'])} templates** (median of {query['warm']} warm runs; {query['threads']} threads; "
              f"load average at the start {query['machine']['load_average'][0]:.2f})\n")
        print("| Search | Process p50 | Process p95 | Search alone p50 | Search alone p95 | Peak RSS | Proteins hit (median) |\n|---|---:|---:|---:|---:|---:|---:|")
        for k in keys:
            arms = [query["queries"][n]["arms"][k] for n in query["order"] if "error" not in query["queries"][n]["arms"].get(k, {"error": 1})]
            if not arms:
                continue
            p50, p95 = spread([a["process_ms"] for a in arms])
            inner = [a["search_ms"] for a in arms if "search_ms" in a]
            i50, i95 = spread(inner)
            print(f"| {query['labels'][k]} | {p50:.0f} ms | {p95:.0f} ms | " + (f"{i50:.0f} ms | {i95:.0f} ms" if inner else "– | –")
                  + f" | {max(a['peak_rss'] for a in arms) / GIB:.2f} GiB | {statistics.median(a['structures_hit'] for a in arms):.0f} |")
        print()
        print("**The human proteins among them** (TP / FP on the human annotations; sensitivity to the first human false positive; proteins of any species hit)\n")
        print("| Template | Human positives | " + " | ".join(query["labels"][k] for k in keys) + " |")
        print("|---|---:|" + "---|" * len(keys))
        for n in query["order"]:
            cell = query["queries"][n]
            row = []
            for k in keys:
                a = cell["arms"].get(k)
                row.append("error" if not a or "error" in a else
                           f"{a['human']['tp']} / {a['human']['fp']} ({100 * a['human']['roc1']:.0f}%); {a['structures_hit']} hit")
            print(f"| {n} | {cell['positives']} | " + " | ".join(row) + " |")
        total = []
        for k in keys:
            arms = [query["queries"][n]["arms"].get(k, {}) for n in query["order"]]
            arms = [a for a in arms if "human" in a]
            total.append(f"**{sum(a['human']['tp'] for a in arms)} / {sum(a['human']['fp'] for a in arms)}**; "
                         f"{sum(a['structures_hit'] for a in arms)} hit")
        print(f"| **all** | {sum(query['queries'][n]['positives'] for n in query['order'])} | " + " | ".join(total) + " |")
        print()
        print("**By E-value, summed over the templates** (proteins of any species; human positives / human false positives)\n")
        print("| Search | " + " | ".join(f"E ≤ {x:g}" for x in E_LEVELS) + " | any E |\n|---|" + "---:|" * (len(E_LEVELS) + 1))
        for k in keys:
            arms = [query["queries"][n]["arms"].get(k, {}) for n in query["order"]]
            arms = [a for a in arms if "by_evalue" in a]
            if not arms:
                continue
            print(f"| {query['labels'][k]} | " + " | ".join(
                f"{sum(a['by_evalue'][str(x)]['structures'] for a in arms)}; {sum(a['by_evalue'][str(x)]['human_tp'] for a in arms)} / "
                f"{sum(a['by_evalue'][str(x)]['human_fp'] for a in arms)}" for x in E_LEVELS)
                + f" | {sum(a['structures_hit'] for a in arms)}; {sum(a['human']['tp'] for a in arms)} / {sum(a['human']['fp'] for a in arms)} |")


def step_clean(data):
    before = free_bytes()
    shutil.rmtree(OUT_DIR, ignore_errors=True)
    data["cleaned"] = {"freed_bytes": free_bytes() - before, "date": time.strftime("%Y-%m-%d %H:%M:%S")}
    save(data)
    log(f"removed {OUT_DIR}: {data['cleaned']['freed_bytes'] / 1e9:.0f} GB freed")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["fetch", "index", "query", "report", "clean"])
    parser.add_argument("--reserve", type=float, default=10.0, help="fetch: stop when less than this many GB are free")
    parser.add_argument("--limit", type=int, default=0, help="fetch: stop after this many models (a trial run)")
    parser.add_argument("--only", help="index: only these, comma-separated (v2, folddisco)")
    parser.add_argument("--threads", type=int, default=THREADS)
    parser.add_argument("--rss-limit", type=float, default=96.0, help="index: stop Folddisco past this many GiB of memory")
    parser.add_argument("--time-limit", type=float, default=12.0, help="index: stop Folddisco after this many hours")
    parser.add_argument("--busy-ok", action="store_true", help="run even when the machine is busy (timings are then not to be used)")
    args = parser.parse_args()
    data = load()
    if args.step == "fetch":
        step_fetch(data, args)
    elif args.step == "index":
        step_index(data, args)
    elif args.step == "query":
        step_query(data, args)
    elif args.step == "clean":
        step_clean(data)
    else:
        step_report(data)


if __name__ == "__main__":
    main()
