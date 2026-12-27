#!/usr/bin/env python3
"""Download the AlphaFold models of the human reference proteome (UP000005640) for the benchmark.

    python3 -I bench/fetch_human_proteome.py              # download, extract, validate, clean up
    python3 -I bench/fetch_human_proteome.py --keep-tar   # the same, but leave the archive on disk
    python3 -I bench/fetch_human_proteome.py --check      # only validate what is already extracted

What it does, in order:

1. Refuses to start with less than 20 GB free on the disk that holds `bench/`.
2. Reads the directory listing of the AlphaFold database at EMBL-EBI and takes the archive name
   `UP000005640_9606_HUMAN_v<N>.tar` from it (the highest N), so a new version tag is found
   without editing this script. If the HTTPS listing cannot be read, `rsync` is asked instead.
3. Downloads the archive to `bench/<archive>.tar` (resuming a partial download).
4. Reads the archive once, front to back. The archive holds every model twice (`.pdb.gz` and
   `.cif.gz`), and proteins longer than 2,700 residues as overlapping 1,400-residue windows
   `-F1`, `-F2`, ... Only `AF-<accession>-F1-model_v<N>.cif.gz` is taken: one file per protein,
   written decompressed to `bench/human_afdb/cif/`. For a protein that was cut into windows, F1 is
   its first 1,400 residues; those proteins are listed in the manifest.
5. Validates every extracted file (not empty, an mmCIF data block with an `_atom_site` table),
   writes `bench/human_proteome_manifest.json`, and deletes the archive.

Member names from the archive are never used as paths: a name must match the AlphaFold file-name
pattern exactly, and the output name is built from the matched parts. Only the Python standard
library is used. This script, `fetch_benchmark.py` and `fetch_tier2.py` are the only places the
benchmark talks to the network; 3dgrep itself cannot.
"""

import argparse
import datetime
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
USER_AGENT = "3dgrep-bench/1.0 (python-urllib)"
LISTING_URL = "https://ftp.ebi.ac.uk/pub/databases/alphafold/latest/"
RSYNC_URLS = ["rsync://rsync.ebi.ac.uk/pub/databases/alphafold/latest/",
              "rsync.ebi.ac.uk::pub/databases/alphafold/latest/"]
PROTEOME = "UP000005640_9606_HUMAN"
ARCHIVE_NAME = re.compile(r"\b(" + PROTEOME + r"_v(\d+)\.tar)\b")
MEMBER_NAME = re.compile(r"^AF-([A-Z0-9]{6,10}(?:-\d+)?)-F(\d+)-model_v(\d+)\.(cif|pdb)\.gz$")

OUT_DIR = os.path.join(HERE, "human_afdb")
CIF_DIR = os.path.join(OUT_DIR, "cif")
MANIFEST = os.path.join(HERE, "human_proteome_manifest.json")
MIN_FREE_BYTES = 20 * 1000 ** 3
# No AlphaFold model comes near this decompressed; a member that does is not one.
MAX_MODEL_BYTES = 256 * 1024 ** 2
CHUNK = 1 << 20


def say(text):
    print(text, flush=True)


def free_bytes():
    return shutil.disk_usage(HERE).free


def http_open(url, start=0):
    headers = {"User-Agent": USER_AGENT}
    if start:
        headers["Range"] = f"bytes={start}-"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)


def newest_archive(listing_text):
    """The `(name, version)` of the highest-versioned human proteome archive named in a listing."""
    found = {int(version): name for name, version in ARCHIVE_NAME.findall(listing_text)}
    if not found:
        return None
    version = max(found)
    return found[version], version


def discover():
    """Where the archive is: `(name, version, how, base)` with how 'https' or 'rsync'."""
    try:
        with http_open(LISTING_URL) as response:
            text = response.read(8 << 20).decode("utf-8", "replace")
        hit = newest_archive(text)
        if hit:
            return hit[0], hit[1], "https", LISTING_URL
        say(f"note: {LISTING_URL} lists no {PROTEOME}_v*.tar")
    except (urllib.error.URLError, OSError) as error:
        say(f"note: could not read {LISTING_URL}: {error}")
    if shutil.which("rsync"):
        for base in RSYNC_URLS:
            try:
                done = subprocess.run(["rsync", "--list-only", "--timeout=60", base], capture_output=True,
                                      text=True, timeout=180)
            except (OSError, subprocess.TimeoutExpired) as error:
                say(f"note: rsync listing of {base} failed: {error}")
                continue
            hit = newest_archive(done.stdout) if done.returncode == 0 else None
            if hit:
                return hit[0], hit[1], "rsync", base
    return None


def download_https(url, dest):
    """Downloads `url` to `dest`, resuming `dest + '.part'`. Returns the archive's size."""
    part = dest + ".part"
    tries = 0
    total = None
    while True:
        have = os.path.getsize(part) if os.path.exists(part) else 0
        try:
            with http_open(url, have) as response:
                if have and response.status != 206:
                    have = 0  # the server ignored the range: start over
                    os.remove(part)
                length = response.headers.get("Content-Length")
                if length is None:
                    raise OSError("the server did not say how long the archive is")
                total = have + int(length)
                if total - have > free_bytes() - 2 * 1000 ** 3:
                    raise SystemExit(f"abort: the archive needs {(total - have) / 1e9:.1f} GB and the disk has "
                                     f"{free_bytes() / 1e9:.1f} GB free")
                say(f"downloading {url} ({total / 1e9:.2f} GB" + (f", resuming at {have / 1e9:.2f} GB)" if have else ")"))
                started = time.time()
                last = started
                with open(part, "ab") as out:
                    while True:
                        block = response.read(CHUNK)
                        if not block:
                            break
                        out.write(block)
                        have += len(block)
                        now = time.time()
                        if now - last >= 30:
                            last = now
                            say(f"  {have / 1e9:6.2f} / {total / 1e9:.2f} GB  ({have / total:5.1%})")
            if have == total:
                os.replace(part, dest)
                say(f"downloaded {total / 1e9:.2f} GB in {time.time() - started:.0f} s")
                return total
            raise OSError(f"connection ended at {have} of {total} bytes")
        except (urllib.error.URLError, OSError) as error:
            tries += 1
            if tries > 8:
                raise SystemExit(f"abort: download failed after {tries} tries: {error}")
            say(f"  retrying after: {error}")
            time.sleep(5 * tries)


def download_rsync(base, name, dest):
    done = subprocess.run(["rsync", "--partial", "--timeout=120", base + name, dest])
    if done.returncode != 0:
        raise SystemExit(f"abort: rsync of {name} exited {done.returncode}")
    return os.path.getsize(dest)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(8 << 20)
            if not block:
                return digest.hexdigest()
            digest.update(block)


def looks_like_model(path):
    """True when `path` is a non-empty mmCIF data block that has an `_atom_site` table."""
    try:
        if os.path.getsize(path) == 0:
            return False
        with open(path, "rb") as handle:
            if not handle.read(64).startswith(b"data_"):
                return False
            tail = b""
            while True:
                block = handle.read(CHUNK)
                if not block:
                    return False
                if b"_atom_site." in tail + block:
                    return True
                tail = block[-16:]
    except OSError:
        return False


def extract(tar_path):
    """Reads the archive once and writes the F1 mmCIF models. Returns the counts."""
    os.makedirs(CIF_DIR, exist_ok=True)
    counts = {"members": 0, "f1_cif_extracted": 0, "fragment_cif_skipped": 0, "pdb_skipped": 0,
              "other_skipped": 0, "refused": 0}
    fragmented = set()
    other_names = []
    model_versions = set()
    started = time.time()
    with tarfile.open(tar_path, mode="r|") as archive:
        for member in archive:
            counts["members"] += 1
            name = member.name[2:] if member.name.startswith("./") else member.name
            match = MEMBER_NAME.match(name)
            if not match or not member.isreg():
                counts["other_skipped"] += 1
                if len(other_names) < 20:
                    other_names.append(name[:120])
                continue
            accession, fragment, version, kind = match.group(1), int(match.group(2)), match.group(3), match.group(4)
            if kind == "pdb":
                counts["pdb_skipped"] += 1
                continue
            if fragment != 1:
                counts["fragment_cif_skipped"] += 1
                fragmented.add(accession)
                continue
            model_versions.add(int(version))
            out_path = os.path.join(CIF_DIR, f"AF-{accession}-F1-model_v{version}.cif")
            source = archive.extractfile(member)
            written = 0
            try:
                with gzip.GzipFile(fileobj=source) as packed, open(out_path + ".tmp", "wb") as out:
                    while True:
                        block = packed.read(CHUNK)
                        if not block:
                            break
                        written += len(block)
                        if written > MAX_MODEL_BYTES:
                            raise OSError("larger than any AlphaFold model")
                        out.write(block)
            except (OSError, EOFError) as error:
                counts["refused"] += 1
                say(f"  refused {name}: {error}")
                if os.path.exists(out_path + ".tmp"):
                    os.remove(out_path + ".tmp")
                continue
            os.replace(out_path + ".tmp", out_path)
            counts["f1_cif_extracted"] += 1
            if counts["f1_cif_extracted"] % 2500 == 0:
                say(f"  extracted {counts['f1_cif_extracted']} models ({time.time() - started:.0f} s)")
    return counts, sorted(fragmented), other_names, sorted(model_versions)


def validate():
    """Checks every extracted file. Returns `(names and sizes, bad names)`."""
    files = []
    bad = []
    if not os.path.isdir(CIF_DIR):
        return files, ["(nothing extracted)"]
    for name in sorted(os.listdir(CIF_DIR)):
        path = os.path.join(CIF_DIR, name)
        if not re.match(r"^AF-[A-Z0-9-]+-F1-model_v\d+\.cif$", name) or os.path.islink(path):
            bad.append(name)
            continue
        if not looks_like_model(path):
            bad.append(name)
            continue
        files.append((name, os.path.getsize(path)))
    return files, bad


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--keep-tar", action="store_true", help="do not delete the archive afterwards")
    parser.add_argument("--check", action="store_true", help="only validate what is already extracted")
    args = parser.parse_args()

    if args.check:
        files, bad = validate()
        say(f"{len(files)} valid models in {CIF_DIR}, {len(bad)} invalid")
        return 1 if bad or not files else 0

    free_before = free_bytes()
    if free_before < MIN_FREE_BYTES:
        say(f"abort: {free_before / 1e9:.1f} GB free on the disk that holds {HERE}; this download needs at least "
            f"{MIN_FREE_BYTES / 1e9:.0f} GB. Nothing was downloaded.")
        return 3
    say(f"{free_before / 1e9:.1f} GB free")

    found = discover()
    if not found:
        say(f"abort: no {PROTEOME}_v*.tar found at {LISTING_URL} or by rsync")
        return 2
    name, version, how, base = found
    say(f"archive: {name} (version {version}, by {how})")
    tar_path = os.path.join(HERE, name)
    if os.path.exists(tar_path):
        say(f"using the archive already at {tar_path}")
        size = os.path.getsize(tar_path)
    elif how == "https":
        size = download_https(base + name, tar_path)
    else:
        size = download_rsync(base, name, tar_path)
    say("hashing the archive")
    digest = sha256_of(tar_path)

    say("extracting the F1 mmCIF models")
    counts, fragmented, other_names, model_versions = extract(tar_path)
    files, bad = validate()
    listing = hashlib.sha256("".join(f"{n}\t{b}\n" for n, b in files).encode()).hexdigest()
    manifest = {
        "proteome": PROTEOME,
        "source": base + name,
        "fetched_by": how,
        "fetched_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "archive": {"name": name, "version": version, "bytes": size, "sha256": digest},
        "model_file_versions": model_versions,
        "counts": dict(counts, fragmented_proteins=len(fragmented), valid_models_on_disk=len(files),
                       invalid_models_on_disk=len(bad)),
        "extracted": {"folder": os.path.relpath(CIF_DIR, HERE), "bytes": sum(b for _, b in files),
                      "listing_sha256": listing,
                      "listing_is": "SHA-256 of one 'name<TAB>bytes<LF>' line per model, names sorted"},
        "fragmented_proteins": {
            "what": "proteins the archive holds as overlapping 1,400-residue windows F1, F2, ...; "
                    "only F1 (the first 1,400 residues) is kept for each",
            "accessions": fragmented,
        },
        "other_members_sample": other_names,
        "free_gb_before": round(free_before / 1e9, 1),
    }
    ok = not bad and counts["refused"] == 0 and len(files) == counts["f1_cif_extracted"] and len(files) > 0
    manifest["validated"] = ok
    removed = False
    if ok and not args.keep_tar:
        os.remove(tar_path)
        removed = True
    manifest["archive_deleted"] = removed
    manifest["free_gb_after"] = round(free_bytes() / 1e9, 1)
    with open(MANIFEST, "w") as out:
        json.dump(manifest, out, indent=1)
        out.write("\n")
    say(f"{counts['f1_cif_extracted']} F1 models extracted ({manifest['extracted']['bytes'] / 1e9:.2f} GB); "
        f"{counts['fragment_cif_skipped']} F2+ window files of {len(fragmented)} long proteins skipped; "
        f"{counts['pdb_skipped']} .pdb.gz skipped; {counts['other_skipped']} other members skipped")
    if not ok:
        say(f"validation FAILED: {len(bad)} invalid files, {counts['refused']} refused members; the archive was kept")
        for name in bad[:10]:
            say(f"  invalid: {name}")
        return 1
    say(f"validated; archive {'deleted' if removed else 'kept'}; manifest at {MANIFEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
