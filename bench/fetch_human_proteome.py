#!/usr/bin/env python3
"""Download the AlphaFold models of the human reference proteome (UP000005640) for the benchmark.

    python3 -I bench/fetch_human_proteome.py              # download, extract, validate, clean up
    python3 -I bench/fetch_human_proteome.py --keep-tar   # the same, but leave the archive on disk
    python3 -I bench/fetch_human_proteome.py --check      # only validate what is already extracted
    python3 -I bench/fetch_human_proteome.py --fragments  # add the F2.. windows of the long proteins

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

`--fragments` (3dgrep v2) reads the same archive again and takes what step 4 leaves out: the
`-F2`, `-F3`, ... windows of the proteins longer than 2,700 residues, written to
`bench/human_afdb/cif_fragments/`. It then fills `bench/human_afdb/cif_multi/` with hard links to
every F1 model and every later window, which is the folder `3dgrep index` reads for the
multi-fragment proteome, and writes `bench/human_fragments_manifest.json`. The F1 folder and its
manifest are left as they are.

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
FRAGMENT_DIR = os.path.join(OUT_DIR, "cif_fragments")
MULTI_DIR = os.path.join(OUT_DIR, "cif_multi")
FRAGMENT_MANIFEST = os.path.join(HERE, "human_fragments_manifest.json")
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


def extract(tar_path, later_windows=False):
    """Reads the archive once and writes the F1 mmCIF models (or, with `later_windows`, the F2..
    windows of the long proteins instead). Returns the counts."""
    out_dir = FRAGMENT_DIR if later_windows else CIF_DIR
    os.makedirs(out_dir, exist_ok=True)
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
                fragmented.add(accession)
            if (fragment != 1) != later_windows:
                counts["fragment_cif_skipped" if fragment != 1 else "f1_cif_skipped"] = \
                    counts.get("fragment_cif_skipped" if fragment != 1 else "f1_cif_skipped", 0) + 1
                continue
            model_versions.add(int(version))
            out_path = os.path.join(out_dir, f"AF-{accession}-F{fragment}-model_v{version}.cif")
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


def validate(folder=None, pattern=r"^AF-[A-Z0-9-]+-F1-model_v\d+\.cif$"):
    """Checks every extracted file. Returns `(names and sizes, bad names)`."""
    folder = folder or CIF_DIR
    files = []
    bad = []
    if not os.path.isdir(folder):
        return files, ["(nothing extracted)"]
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not re.match(pattern, name) or os.path.islink(path):
            bad.append(name)
            continue
        if not looks_like_model(path):
            bad.append(name)
            continue
        files.append((name, os.path.getsize(path)))
    return files, bad


FILE_NAME = re.compile(r"^AF-([A-Z0-9]{6,10}(?:-\d+)?)-F(\d+)-model_v(\d+)\.cif$")


def link_multi():
    """Fills `cif_multi/` with hard links to every F1 model and every later window."""
    if os.path.isdir(MULTI_DIR):
        shutil.rmtree(MULTI_DIR)
    os.makedirs(MULTI_DIR)
    linked = 0
    for folder in (CIF_DIR, FRAGMENT_DIR):
        for name in sorted(os.listdir(folder)):
            if FILE_NAME.match(name) and not os.path.islink(os.path.join(folder, name)):
                os.link(os.path.join(folder, name), os.path.join(MULTI_DIR, name))
                linked += 1
    return linked


def fetch_fragments(keep_tar):
    """The `--fragments` run: the F2.. windows, the linked folder and their manifest."""
    free_before = free_bytes()
    if free_before < MIN_FREE_BYTES:
        say(f"abort: {free_before / 1e9:.1f} GB free; this needs at least {MIN_FREE_BYTES / 1e9:.0f} GB")
        return 3
    found = discover()
    if not found:
        say(f"abort: no {PROTEOME}_v*.tar found at {LISTING_URL} or by rsync")
        return 2
    name, version, how, base = found
    say(f"archive: {name} (version {version}, by {how})")
    tar_path = os.path.join(HERE, name)
    if os.path.exists(tar_path):
        size = os.path.getsize(tar_path)
    elif how == "https":
        size = download_https(base + name, tar_path)
    else:
        size = download_rsync(base, name, tar_path)
    digest = sha256_of(tar_path)
    with open(MANIFEST) as handle:
        first = json.load(handle)
    same = digest == first["archive"]["sha256"]
    say(f"archive sha256 {digest}: {'the archive the F1 models came from' if same else 'NOT the archive of the F1 models'}")
    counts, fragmented, _, model_versions = extract(tar_path, later_windows=True)
    files, bad = validate(FRAGMENT_DIR, r"^AF-[A-Z0-9-]+-F([2-9]|[1-9]\d+)-model_v\d+\.cif$")
    windows = {}
    for file_name, _ in files:
        match = FILE_NAME.match(file_name)
        windows[match.group(1)] = max(windows.get(match.group(1), 1), int(match.group(2)))
    linked = link_multi()
    ok = same and not bad and counts["refused"] == 0 and len(files) == counts["f1_cif_extracted"] and len(files) > 0
    manifest = {
        "proteome": PROTEOME, "source": base + name,
        "fetched_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "archive": {"name": name, "version": version, "bytes": size, "sha256": digest,
                    "same_as_f1_archive": same},
        "model_file_versions": model_versions,
        "later_windows_extracted": len(files), "later_windows_bytes": sum(b for _, b in files),
        "proteins_in_several_windows": len(windows),
        "windows_of": dict(sorted(windows.items())),
        "folder": os.path.relpath(FRAGMENT_DIR, HERE),
        "multi_folder": {"folder": os.path.relpath(MULTI_DIR, HERE), "hard_links": linked},
        "invalid": bad, "refused": counts["refused"], "validated": ok,
    }
    if ok and not keep_tar:
        os.remove(tar_path)
    manifest["archive_deleted"] = ok and not keep_tar
    with open(FRAGMENT_MANIFEST, "w") as out:
        json.dump(manifest, out, indent=1)
        out.write("\n")
    say(f"{len(files)} later windows of {len(windows)} proteins extracted ({manifest['later_windows_bytes'] / 1e9:.2f} GB); "
        f"{linked} models linked in {MULTI_DIR}; {'validated' if ok else 'validation FAILED'}")
    return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--fragments", action="store_true",
                        help="add the F2.. windows of the long proteins (after a first run)")
    parser.add_argument("--keep-tar", action="store_true", help="do not delete the archive afterwards")
    parser.add_argument("--check", action="store_true", help="only validate what is already extracted")
    args = parser.parse_args()

    if args.fragments:
        return fetch_fragments(args.keep_tar)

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
