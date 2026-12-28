#!/usr/bin/env python3
"""Puts the structure files of the benchmark corpora back on disk from their manifests.

    python3 -I bench/restore_corpora.py [--only mcsa_full,holo] [--jobs 6] [--check]

Each manifest (`manifest.json`, `mcsa_manifest.json`, `holo_manifest.json`,
`mcsa_full_manifest.json`) lists, for every structure, where it belongs under bench/ and the
SHA-256 and size of the file the benchmarks were run on. A file that is missing, or is not the
one the manifest names, is downloaded again from the RCSB and kept only if it is that file,
byte for byte. The PDB does revise entries: a structure whose current file differs is reported
and left out, to be copied from a machine that has the original. `--check` downloads nothing.

This is how a second machine gets the corpora without copying gigabytes between the two.
"""

import argparse
import concurrent.futures
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
USER_AGENT = "3dgrep-bench/1.0 (python-urllib)"
DOWNLOAD_URL = "https://files.rcsb.org/download/{id}.cif.gz"
MANIFESTS = {"tier1": "manifest.json", "tier2": "mcsa_manifest.json", "holo": "holo_manifest.json",
             "mcsa_full": "mcsa_full_manifest.json"}
MAX_BYTES = 1 << 30


def digest_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(1 << 20)
            if not block:
                return digest.hexdigest()
            digest.update(block)


def is_inside(path, folder):
    return os.path.commonpath([os.path.realpath(path), os.path.realpath(folder)]) == os.path.realpath(folder)


def restore(entry, check):
    """'present', 'restored', 'missing' (with --check), 'changed' or 'failed: ...' for one structure."""
    path = os.path.join(HERE, entry["path"])
    if not is_inside(path, HERE) or not entry["id"].isalnum():
        return "failed: the manifest names a path outside bench/"
    if os.path.exists(path) and os.path.getsize(path) == entry["bytes"] and digest_of(path) == entry["sha256"]:
        return "present"
    if check:
        return "missing"
    request = urllib.request.Request(DOWNLOAD_URL.format(id=entry["id"]), headers={"User-Agent": USER_AGENT})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                raw = response.read(MAX_BYTES)
            data = gzip.decompress(raw)
            break
        except (urllib.error.URLError, OSError, EOFError) as error:
            last = error
            time.sleep(3 * (attempt + 1))
    else:
        return f"failed: {last}"
    if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        return "changed"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as out:
        out.write(data)
    os.replace(path + ".part", path)
    return "restored"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", help="comma-separated: " + ", ".join(MANIFESTS))
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--check", action="store_true", help="only say what is missing")
    args = parser.parse_args()
    names = args.only.split(",") if args.only else list(MANIFESTS)
    odd = []
    for name in names:
        with open(os.path.join(HERE, MANIFESTS[name])) as handle:
            entries = json.load(handle)["structures"]
        counts = {}
        started = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for entry, verdict in zip(entries, pool.map(lambda e: restore(e, args.check), entries)):
                counts[verdict.split(":")[0]] = counts.get(verdict.split(":")[0], 0) + 1
                if verdict not in ("present", "restored"):
                    odd.append((name, entry["path"], verdict))
        print(f"{name}: {len(entries)} structures; " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
              + f"; {time.time() - started:.0f} s", flush=True)
    for name, path, verdict in odd:
        print(f"NOT_RESTORED\t{name}\t{path}\t{verdict}")
    print(f"RESTORE_DONE {len(odd)} not restored", flush=True)
    sys.exit(1 if odd else 0)


if __name__ == "__main__":
    main()
