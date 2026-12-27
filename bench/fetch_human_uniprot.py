#!/usr/bin/env python3
"""Fetches what UniProt says about the reviewed human proteins, as one TSV table.

    python3 -I bench/fetch_human_uniprot.py            # fetch (or keep the table that is there)
    python3 -I bench/fetch_human_uniprot.py --force    # fetch again

Writes `bench/human_uniprot_annotations.tsv` (one row per reviewed human entry: accession, gene,
name, length, EC numbers, protein family, keywords, zinc-finger and active-site features, MEROPS
and Pfam cross-references) and `bench/human_uniprot_annotations.meta.json` (the query, the
UniProt release the server reported, the row count and the table's SHA-256).

`bench/run_human_proteome_bench.py` reads the table to say which hits of a motif search are
members of the motif's enzyme family. This script is the only thing that talks to UniProt; the
table is data and is only ever read as text. Standard library only.
"""

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "human_uniprot_annotations.tsv")
META = os.path.join(HERE, "human_uniprot_annotations.meta.json")

STREAM_URL = "https://rest.uniprot.org/uniprotkb/stream"
QUERY = "(organism_id:9606) AND (reviewed:true)"
FIELDS = ["accession", "reviewed", "id", "gene_primary", "protein_name", "length", "ec",
          "protein_families", "keyword", "ft_zn_fing", "ft_act_site", "xref_merops", "xref_pfam"]
USER_AGENT = "3dgrep-bench/1.0 (python-urllib)"
# The reviewed human proteome is a little over 20,000 entries; far fewer means a cut-off answer.
MIN_ROWS = 19000
MAX_BYTES = 512 * 1024 * 1024


def fetch(path):
    """Streams the table to `path`. Returns the response headers that say which release it is."""
    url = STREAM_URL + "?" + urllib.parse.urlencode({"format": "tsv", "query": QUERY, "fields": ",".join(FIELDS)})
    last = None
    for attempt in range(5):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=300) as answer, open(path, "wb") as out:
                total = 0
                while True:
                    block = answer.read(1 << 20)
                    if not block:
                        break
                    total += len(block)
                    if total > MAX_BYTES:
                        raise OSError("the answer is larger than any table of the human proteome")
                    out.write(block)
                return {"release": answer.headers.get("X-UniProt-Release"),
                        "release_date": answer.headers.get("X-UniProt-Release-Date"), "url": url}
        except (urllib.error.URLError, OSError) as error:
            last = error
            time.sleep(5 * (attempt + 1))
    sys.exit(f"UniProt did not answer: {last}")


def check(path):
    """The row count and the accession column of a table that is whole, or an exit."""
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        if len(header) != len(FIELDS) or header[0] != "Entry":
            sys.exit(f"{path}: not the table that was asked for (columns: {header})")
        rows, seen = 0, set()
        for line in handle:
            cells = line.rstrip("\n").split("\t")
            if len(cells) != len(header):
                sys.exit(f"{path}: row {rows + 2} has {len(cells)} cells, not {len(header)}")
            seen.add(cells[0])
            rows += 1
    if rows < MIN_ROWS or len(seen) != rows:
        sys.exit(f"{path}: {rows} rows, {len(seen)} accessions: the table is cut short or repeats itself")
    return rows, header


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="fetch even when the table is there")
    args = parser.parse_args()
    if os.path.exists(TABLE) and os.path.exists(META) and not args.force:
        rows, _ = check(TABLE)
        print(f"{os.path.relpath(TABLE)}: {rows} rows, kept (use --force to fetch again)")
        return
    part = TABLE + ".part"
    source = fetch(part)
    rows, header = check(part)
    os.replace(part, TABLE)
    meta = {"about": "UniProtKB annotations of the reviewed human proteins; written by bench/fetch_human_uniprot.py",
            "query": QUERY, "fields": FIELDS, "columns": header, "url": source["url"],
            "uniprot_release": source["release"], "uniprot_release_date": source["release_date"],
            "fetched": time.strftime("%Y-%m-%d", time.gmtime()), "rows": rows,
            "bytes": os.path.getsize(TABLE), "sha256": sha256_of(TABLE)}
    with open(META, "w", encoding="utf-8") as handle:
        json.dump(meta, handle, indent=2)
        handle.write("\n")
    print(f"{os.path.relpath(TABLE)}: {rows} rows, {meta['bytes'] / 1e6:.1f} MB, UniProt release {meta['uniprot_release']}")


if __name__ == "__main__":
    main()
