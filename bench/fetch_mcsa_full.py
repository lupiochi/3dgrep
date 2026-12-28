#!/usr/bin/env python3
"""Assemble the full M-CSA corpus for the 3dgrep v2 paper benchmark (bench/PAPER_BENCHMARK.md).

    python3 -I bench/fetch_mcsa_full.py            # resolve, download, check, write the manifest
    python3 -I bench/fetch_mcsa_full.py --resolve  # choose the structures again first

Every decision here is taken from M-CSA and RCSB annotations and from the deposited coordinates.
No search tool is run, and no tool's output is read.

What a *site* is. For each M-CSA entry, the catalytic residues that act through their side chain
(M-CSA `function_location_abv` empty: main-chain, terminal and post-translationally modified
residues are left out) and are one of the twenty standard amino acids, as author residue numbers
of the entry's reference structure. An entry is used when at least three such residues remain,
all are found in the reference file under the residue name M-CSA gives, and they hold together in
the deposited coordinates (every residue has another of the site within 20 Å CA-CA, as one
connected set: a site completed by a symmetry copy that is not in the file cannot be searched for
by any tool here).

What a *positive* is. M-CSA's table of homologous structures (`homologues_residues.json`) maps
each catalytic residue of an entry onto the chains of the PDB entries homologous to its
reference. A PDB entry is a *conserved homologue* of an M-CSA entry when every site residue maps
onto a residue of the same amino acid in it. One that is mapped but differs in a residue (a
mutant, a natural variant, a residue not modelled) is *unconserved* and is never counted for or
against a tool.

What the corpus is. The reference structure of every usable entry, and up to four conserved
homologues of it: X-ray, 2.5 Å or better, at most 6,000 residues deposited, one per protein (the
set of UniProt accessions RCSB gives the entry), best resolution first, proteins other than the
reference's first; if that leaves fewer than two, other structures of the reference's own protein
are added until there are two (another crystal form or ligand state of the same enzyme). The
homologues looked at are at most 60 per entry, evenly spaced through the sorted PDB ids.

Labels. For every pair (entry, corpus structure) the manifest says: `positive` (conserved
homologue), `unconserved`, `fold` (shares a CATH superfamily or a Pfam family with the reference
but is in neither list: possibly an unannotated relative, counted neither way), `ec3` (not a
relative, but a conserved homologue of another entry whose EC number agrees to the third digit:
the same kind of reaction on another fold, counted neither way in the main figures and looked at
on its own), or nothing: a structure with no known relation to the site, where a match is a
false positive.

Strata, fixed here before any tool runs:

    convergent   the entry shares a four-digit EC number with an entry of another fold (no CATH
                 superfamily in common between the two references)
    hinge        protein tyrosine phosphatases (EC 3.1.3.48), lysozymes (EC 3.2.1.17) and kinases
                 (EC 2.7.-, enzyme name holding "kinase")
    metal        a ZN, MG, MN, FE, CU or CA ion in the reference file lies within 3.0 Å of
                 side-chain atoms of at least two site residues

Development and held-out halves: an entry is `dev` when its M-CSA id is divisible by 4, and
`held_out` otherwise. Anything tuned for 3dgrep v2 is tuned on `dev` entries only.

Only the Python standard library is used. Raw downloads go to bench/tmp/mcsa_full/ and are read
as data only.
"""

import argparse
import collections
import concurrent.futures
import gzip
import hashlib
import importlib.util
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def sibling(name):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fb = sibling("fetch_benchmark")

RAW = os.path.join(HERE, "tmp", "mcsa_full")
DATA_DIR = os.path.join(HERE, "data_mcsa", "structures")
MANIFEST = os.path.join(HERE, "mcsa_full_manifest.json")
RESOLVED = os.path.join(RAW, "resolved.json")
ENTRIES_URL = "https://www.ebi.ac.uk/thornton-srv/m-csa/api/entries/?format=json&page={page}"
HOMOLOGUES_URL = "https://www.ebi.ac.uk/thornton-srv/m-csa/api/homologues_residues.json"

STANDARD = {"ALA", "CYS", "ASP", "GLU", "PHE", "GLY", "HIS", "ILE", "LYS", "LEU", "MET", "ASN", "PRO",
            "GLN", "ARG", "SER", "THR", "VAL", "TRP", "TYR"}
METALS = {"ZN": "ZN", "MG": "MG", "MN": "MN", "MN3": "MN", "FE": "FE", "FE2": "FE", "CU": "CU", "CU1": "CU",
          "CA": "CA"}
BACKBONE = {"N", "CA", "C", "O", "OXT"}
MIN_SITE = 3
MEMBERS = 4
SAME_PROTEIN_FILL = 2
CANDIDATES = 60
MAX_RESOLUTION = 2.5
MAX_MEMBER_RESIDUES = 6000
MAX_REFERENCE_RESIDUES = 12000
SITE_LINK = 20.0
METAL_CONTACT = 3.0
DEV_EVERY = 4


def say(text):
    print(text, flush=True)


# ── M-CSA ────────────────────────────────────────────────────────────────────────────────────

def cached(name, url):
    path = os.path.join(RAW, name)
    if not os.path.exists(path):
        os.makedirs(RAW, exist_ok=True)
        raw = fb.http(url)
        with open(path + ".part", "wb") as out:
            out.write(raw)
        os.replace(path + ".part", path)
    with open(path, "rb") as handle:
        return handle.read()


def mcsa_entries():
    """{mcsa id: {name, ecs, uniprot}} from the paged entry list."""
    out = {}
    page = 1
    while True:
        data = json.loads(cached(f"entries_page_{page}.json", ENTRIES_URL.format(page=page)))
        for entry in data["results"]:
            out[int(entry["mcsa_id"])] = {
                "name": entry.get("enzyme_name") or "",
                "ecs": sorted(set(e for e in (entry.get("all_ecs") or []) if e)),
                "uniprot": entry.get("reference_uniprot_id") or "",
            }
        if not data.get("next"):
            return out
        page += 1


def mcsa_sites(log):
    """{mcsa id: site} for the usable entries, with the homologue mapping of each site residue."""
    table = json.loads(cached("homologues_residues.json", HOMOLOGUES_URL))
    by_entry = collections.defaultdict(list)
    for record in table:
        by_entry[int(record["mcsa_id"])].append(record)
    sites, dropped = {}, collections.Counter()
    for mcsa_id, records in sorted(by_entry.items()):
        residues = []
        for record in records:
            if record.get("function_location_abv"):
                continue
            reference = [c for c in record["residue_chains"] if c.get("is_reference")]
            if len(reference) != 1 or reference[0].get("auth_resid") is None:
                continue
            ref = reference[0]
            if (ref.get("code") or "").upper() not in STANDARD:
                continue
            mapped = collections.defaultdict(list)
            for chain in record["residue_chains"]:
                if chain.get("is_reference"):
                    continue
                mapped[chain["pdb_id"].upper()].append(
                    ((chain.get("chain_name") or ""), chain.get("auth_resid"), (chain.get("code") or "").upper()))
            residues.append({"pdb": ref["pdb_id"].upper(), "chain": ref["chain_name"], "number": int(ref["auth_resid"]),
                             "name": ref["code"].upper(), "cath": ref.get("domain_cath_id") or "",
                             "roles": record.get("roles_summary") or "", "mapped": mapped})
        seen, unique = set(), []
        for residue in residues:
            key = (residue["chain"], residue["number"])
            if key not in seen:
                seen.add(key)
                unique.append(residue)
        if len(unique) < MIN_SITE:
            dropped["fewer than 3 side-chain residues"] += 1
            continue
        if len({r["pdb"] for r in unique}) != 1:
            dropped["reference residues in more than one PDB entry"] += 1
            continue
        sites[mcsa_id] = {"pdb": unique[0]["pdb"], "residues": unique}
    log(f"M-CSA: {len(by_entry)} entries in the homologue table, {len(sites)} with a site of {MIN_SITE}+ "
        f"side-chain residues; left out: {dict(dropped)}")
    return sites


def homologues_of(site):
    """(conserved, unconserved): {pdb id: positions} where positions[i] is the list of
    `CHAIN:NUMBER` the i-th site residue maps onto with its amino acid kept."""
    every = set()
    for residue in site["residues"]:
        every.update(residue["mapped"])
    conserved, unconserved = {}, set()
    for pdb in every:
        positions = []
        for residue in site["residues"]:
            kept = sorted({f"{chain}:{number}" for chain, number, code in residue["mapped"].get(pdb, ())
                           if number is not None and code == residue["name"]})
            positions.append(kept)
        if all(positions):
            conserved[pdb] = positions
        else:
            unconserved.add(pdb)
    conserved.pop(site["pdb"], None)
    unconserved.discard(site["pdb"])
    return conserved, unconserved


# ── RCSB ─────────────────────────────────────────────────────────────────────────────────────

FIELDS = """
  rcsb_id
  struct { title }
  exptl { method }
  rcsb_entry_info { resolution_combined deposited_polymer_monomer_count polymer_entity_count_protein }
  rcsb_accession_info { initial_release_date }
  polymer_entities {
    rcsb_polymer_entity { pdbx_ec }
    rcsb_polymer_entity_container_identifiers { uniprot_ids }
    rcsb_polymer_entity_annotation { annotation_id type }
    polymer_entity_instances { rcsb_polymer_instance_annotation { type annotation_id } }
  }
"""


def facts_of(entry):
    info = entry.get("rcsb_entry_info") or {}
    cath, pfam, ec, uniprot = set(), set(), set(), set()
    for entity in entry.get("polymer_entities") or []:
        for number in ((entity.get("rcsb_polymer_entity") or {}).get("pdbx_ec") or "").split(","):
            if number.strip():
                ec.add(number.strip())
        uniprot.update((entity.get("rcsb_polymer_entity_container_identifiers") or {}).get("uniprot_ids") or [])
        for note in entity.get("rcsb_polymer_entity_annotation") or []:
            if note.get("type") == "Pfam":
                pfam.add(note["annotation_id"])
        for instance in entity.get("polymer_entity_instances") or []:
            for note in instance.get("rcsb_polymer_instance_annotation") or []:
                if note.get("type") == "CATH" and note.get("annotation_id"):
                    cath.add(note["annotation_id"])
    return {"id": entry["rcsb_id"], "title": ((entry.get("struct") or {}).get("title") or "").strip()[:160],
            "method": ", ".join(m.get("method", "") for m in entry.get("exptl") or []),
            "resolution": (info.get("resolution_combined") or [None])[0],
            "residues": info.get("deposited_polymer_monomer_count"),
            "released": ((entry.get("rcsb_accession_info") or {}).get("initial_release_date") or "")[:10],
            "cath": sorted(cath), "pfam": sorted(pfam), "ec": sorted(ec), "uniprot": sorted(uniprot)}


def describe(ids, log):
    """{id: facts} for every id RCSB still holds, kept in bench/tmp/mcsa_full/facts.json."""
    path = os.path.join(RAW, "facts.json")
    known = {}
    if os.path.exists(path):
        with open(path) as handle:
            known = json.load(handle)
    missing = sorted(set(ids) - set(known))
    for at in range(0, len(missing), 60):
        chunk = missing[at:at + 60]
        listed = ",".join(json.dumps(i) for i in chunk)
        raw = fb.http(fb.GRAPHQL_URL, {"query": "{ entries(entry_ids: [%s]) { %s } }" % (listed, FIELDS)})
        got = {e["rcsb_id"]: facts_of(e) for e in (json.loads(raw).get("data") or {}).get("entries") or []}
        for pdb in chunk:
            known[pdb] = got.get(pdb)  # None: obsolete or withdrawn
        if (at // 60) % 20 == 0:
            log(f"  RCSB annotations: {min(at + 60, len(missing))}/{len(missing)}")
            with open(path + ".part", "w") as out:
                json.dump(known, out)
            os.replace(path + ".part", path)
    with open(path + ".part", "w") as out:
        json.dump(known, out)
    os.replace(path + ".part", path)
    return {pdb: known[pdb] for pdb in ids if known.get(pdb)}


def evenly(ids, count):
    ids = sorted(ids)
    if len(ids) <= count:
        return ids
    return [ids[(i * len(ids)) // count] for i in range(count)]


def choose_members(site, conserved, facts):
    """Up to MEMBERS conserved homologues of one site; see the module text for the rule."""
    reference = facts.get(site["pdb"])
    own = frozenset(reference["uniprot"]) if reference else frozenset()
    usable = []
    for pdb in conserved:
        f = facts.get(pdb)
        if not f or "X-RAY" not in f["method"].upper() or f["resolution"] is None:
            continue
        if f["resolution"] > MAX_RESOLUTION or not f["residues"] or f["residues"] > MAX_MEMBER_RESIDUES:
            continue
        usable.append((f["resolution"], pdb, frozenset(f["uniprot"])))
    usable.sort()
    chosen, proteins = [], set()
    for _, pdb, protein in usable:
        if len(chosen) == MEMBERS:
            break
        if protein and protein != own and protein not in proteins:
            proteins.add(protein)
            chosen.append(pdb)
    for _, pdb, protein in usable:
        if len(chosen) >= SAME_PROTEIN_FILL:
            break
        if pdb not in chosen and (protein == own or not protein):
            chosen.append(pdb)
    return chosen


# ── coordinates ──────────────────────────────────────────────────────────────────────────────

def atoms_of(path):
    """The atoms of the first model: (group, atom, residue name, chain, number, x, y, z)."""
    columns, rows, first_model = [], [], None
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
            row = dict(zip(columns, cells))
            model = row.get("pdbx_PDB_model_num", "1")
            if first_model is None:
                first_model = model
            if model != first_model:
                continue
            try:
                number = int(row.get("auth_seq_id", ""))
                at = (float(row["Cartn_x"]), float(row["Cartn_y"]), float(row["Cartn_z"]))
            except (ValueError, KeyError):
                continue
            rows.append((row.get("group_PDB", ""), row.get("label_atom_id", "").strip("\"'"),
                         row.get("label_comp_id", ""), row.get("auth_asym_id", ""), number,
                         row.get("pdbx_PDB_ins_code", "?"), at))
    return rows


def check_site(site, path):
    """(problem or None, metals): the site as the reference file holds it."""
    atoms = atoms_of(path)
    ca, side = {}, collections.defaultdict(list)
    for group, atom, name, chain, number, ins, at in atoms:
        if group != "ATOM" or ins not in ("?", "."):
            continue
        if atom == "CA":
            ca.setdefault((chain, number), (name, at))
        if atom not in BACKBONE:
            side[(chain, number)].append(at)
    points = []
    for residue in site["residues"]:
        found = ca.get((residue["chain"], residue["number"]))
        if found is None or found[0] != residue["name"]:
            return (f"{residue['chain']}:{residue['number']} is {found[0] if found else None}, "
                    f"not {residue['name']}"), []
        points.append(found[1])
    linked, frontier = {0}, [0]
    while frontier:
        i = frontier.pop()
        for j in range(len(points)):
            if j not in linked and math.dist(points[i], points[j]) <= SITE_LINK:
                linked.add(j)
                frontier.append(j)
    if len(linked) != len(points):
        return f"the site is not one piece at {SITE_LINK:.0f} Å CA-CA in the deposited coordinates", []
    metals = []
    for group, atom, name, chain, number, ins, at in atoms:
        if group != "HETATM" or name not in METALS:
            continue
        holders = [f"{r['chain']}:{r['number']}" for r in site["residues"]
                   if any(math.dist(at, p) <= METAL_CONTACT for p in side.get((r["chain"], r["number"]), ()))]
        if len(holders) >= 2:
            metals.append({"element": METALS[name], "name": name, "chain": chain, "number": number,
                           "held_by": holders})
    return None, metals


# ── downloading ──────────────────────────────────────────────────────────────────────────────

def fetch_one(pdb):
    path = os.path.join(DATA_DIR, pdb + ".cif")
    if not os.path.exists(path):
        text = gzip.decompress(fb.http(fb.DOWNLOAD_URL.format(id=pdb)))
        if b"_atom_site." not in text:
            raise RuntimeError(f"{pdb}: no atom records in the download")
        with open(path + ".part", "wb") as out:
            out.write(text)
        os.replace(path + ".part", path)
    with open(path, "rb") as handle:
        data = handle.read()
    return pdb, hashlib.sha256(data).hexdigest(), len(data)


def download(ids, log, jobs=8):
    os.makedirs(DATA_DIR, exist_ok=True)
    done, failed = {}, {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(fetch_one, pdb): pdb for pdb in ids}
        for count, future in enumerate(concurrent.futures.as_completed(futures), 1):
            pdb = futures[future]
            try:
                _, digest, size = future.result()
                done[pdb] = {"sha256": digest, "bytes": size}
            except Exception as err:  # noqa: BLE001 - every failure is reported, none hidden
                failed[pdb] = str(err)
            if count % 200 == 0 or count == len(futures):
                log(f"  {count}/{len(futures)} structure files on disk")
    return done, failed


# ── putting it together ──────────────────────────────────────────────────────────────────────

def ec3(number):
    parts = number.split(".")
    return ".".join(parts[:3]) if len(parts) >= 3 and "-" not in parts[:3] else None


def stratum_hinge(entry):
    ecs = entry["ecs"]
    if any(e == "3.1.3.48" for e in ecs) or any(e == "3.2.1.17" for e in ecs):
        return True
    return any(e.startswith("2.7.") for e in ecs) and "kinase" in entry["name"].lower()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--resolve", action="store_true", help="choose the structures again")
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    started = time.time()
    log = say

    entries = mcsa_entries()
    sites = mcsa_sites(log)
    homologues = {mcsa_id: homologues_of(site) for mcsa_id, site in sites.items()}

    if args.resolve or not os.path.exists(RESOLVED):
        wanted = set()
        looked_at = {}
        for mcsa_id, site in sites.items():
            looked_at[mcsa_id] = evenly(homologues[mcsa_id][0], CANDIDATES)
            wanted.update(looked_at[mcsa_id])
            wanted.add(site["pdb"])
        log(f"asking RCSB about {len(wanted)} entries")
        facts = describe(sorted(wanted), log)
        chosen = {}
        for mcsa_id, site in sites.items():
            conserved = {pdb: homologues[mcsa_id][0][pdb] for pdb in looked_at[mcsa_id]}
            chosen[str(mcsa_id)] = choose_members(site, conserved, facts)
        with open(RESOLVED, "w") as out:
            json.dump({"chosen": chosen}, out)
    with open(RESOLVED) as handle:
        chosen = {int(k): v for k, v in json.load(handle)["chosen"].items()}

    # The references first: a site that cannot be read from its own file is not used at all.
    references = sorted({site["pdb"] for site in sites.values()})
    facts = describe(sorted(set(references) | {p for members in chosen.values() for p in members}), log)
    too_big = {pdb for pdb in references
               if facts.get(pdb) and (facts[pdb]["residues"] or 0) > MAX_REFERENCE_RESIDUES}
    log(f"downloading {len(references) - len(too_big)} reference structures")
    files, failed = download([p for p in references if p not in too_big], log, args.jobs)
    queries, rejected = {}, []
    for mcsa_id, site in sorted(sites.items()):
        pdb = site["pdb"]
        if pdb in too_big:
            rejected.append({"mcsa_id": mcsa_id, "pdb": pdb, "why": f"more than {MAX_REFERENCE_RESIDUES} residues"})
            continue
        if pdb not in files:
            rejected.append({"mcsa_id": mcsa_id, "pdb": pdb, "why": "no file: " + failed.get(pdb, "?")})
            continue
        problem, metals = check_site(site, os.path.join(DATA_DIR, pdb + ".cif"))
        if problem:
            rejected.append({"mcsa_id": mcsa_id, "pdb": pdb, "why": problem})
            continue
        queries[mcsa_id] = metals
    log(f"{len(queries)} sites read from their reference files; {len(rejected)} rejected")

    members = sorted({p for mcsa_id in queries for p in chosen.get(mcsa_id, [])} - set(files))
    log(f"downloading {len(members)} homologue structures")
    more, failed_more = download(members, log, args.jobs)
    files.update(more)
    corpus = sorted(pdb for pdb in files
                    if pdb in {sites[m]["pdb"] for m in queries} or pdb in more
                    or any(pdb in chosen.get(m, []) for m in queries))
    in_corpus = set(corpus)
    corpus_facts = {pdb: facts.get(pdb) or {"id": pdb, "cath": [], "pfam": [], "ec": [], "uniprot": []}
                    for pdb in corpus}

    # Which fold each entry's reference has (M-CSA's CATH domain of the residues, and RCSB's).
    entry_cath = {}
    for mcsa_id in queries:
        own = {r["cath"] for r in sites[mcsa_id]["residues"] if r["cath"]}
        own.update(corpus_facts[sites[mcsa_id]["pdb"]]["cath"])
        entry_cath[mcsa_id] = own
    ec4_entries, ec3_entries = collections.defaultdict(set), collections.defaultdict(set)
    for mcsa_id in queries:
        for number in entries.get(mcsa_id, {}).get("ecs", []):
            if "-" not in number and number.count(".") == 3:
                ec4_entries[number].add(mcsa_id)
            if ec3(number):
                ec3_entries[ec3(number)].add(mcsa_id)

    positives_of = {m: {p: pos for p, pos in homologues[m][0].items() if p in in_corpus} for m in queries}

    out_queries = []
    for mcsa_id in sorted(queries):
        site = sites[mcsa_id]
        entry = entries.get(mcsa_id, {"name": "", "ecs": [], "uniprot": ""})
        reference = corpus_facts[site["pdb"]]
        own_fold = set(reference["cath"]) | entry_cath[mcsa_id]
        own_pfam = set(reference["pfam"])
        positives = positives_of[mcsa_id]
        unconserved = sorted(homologues[mcsa_id][1] & in_corpus)
        fold = sorted(pdb for pdb in corpus
                      if pdb not in positives and pdb not in unconserved and pdb != site["pdb"]
                      and (own_fold & set(corpus_facts[pdb]["cath"]) or own_pfam & set(corpus_facts[pdb]["pfam"])))
        related = set(positives) | set(unconserved) | set(fold) | {site["pdb"]}
        same_ec4 = {other for number in entry["ecs"] for other in ec4_entries.get(number, ())
                    if other != mcsa_id and not (entry_cath[other] & entry_cath[mcsa_id])}
        same_ec3 = {other for number in entry["ecs"] if ec3(number) for other in ec3_entries.get(ec3(number), ())
                    if other != mcsa_id}
        ec4_structures = sorted({p for other in same_ec4 for p in list(positives_of[other]) + [sites[other]["pdb"]]}
                                - related)
        ec3_structures = sorted({p for other in same_ec3 for p in list(positives_of[other]) + [sites[other]["pdb"]]}
                                - related)
        strata = []
        if same_ec4:
            strata.append("convergent")
        if stratum_hinge(entry):
            strata.append("hinge")
        if queries[mcsa_id]:
            strata.append("metal")
        out_queries.append({
            "mcsa_id": mcsa_id, "name": entry["name"], "ecs": entry["ecs"], "uniprot": entry["uniprot"],
            "split": "dev" if mcsa_id % DEV_EVERY == 0 else "held_out",
            "structure": site["pdb"],
            "residues": [f"{r['chain']}:{r['number']}" for r in site["residues"]],
            "names": [r["name"] for r in site["residues"]],
            "cath": sorted(entry_cath[mcsa_id]),
            "strata": strata,
            "metals": queries[mcsa_id],
            "members_chosen": [p for p in chosen.get(mcsa_id, []) if p in in_corpus],
            "positives": {p: positives[p] for p in sorted(positives)},
            "unconserved": unconserved,
            "fold": fold,
            "ec4_other_fold": {"entries": sorted(same_ec4), "structures": ec4_structures},
            "ec3": [p for p in ec3_structures if p not in ec4_structures],
        })

    counts = collections.Counter()
    for q in out_queries:
        counts["queries"] += 1
        counts["with_positives"] += 1 if q["positives"] else 0
        counts[q["split"]] += 1
        for name in q["strata"]:
            counts["stratum_" + name] += 1
    manifest = {
        "about": "Full M-CSA corpus for bench/PAPER_BENCHMARK.md; written by bench/fetch_mcsa_full.py",
        "sources": {"sites and homologues": "M-CSA (api/entries, api/homologues_residues.json)",
                    "structures, CATH, Pfam, EC, UniProt": "RCSB PDB"},
        "rules": {"min_site": MIN_SITE, "members": MEMBERS, "same_protein_fill": SAME_PROTEIN_FILL,
                  "candidates_looked_at": CANDIDATES, "max_resolution": MAX_RESOLUTION,
                  "max_member_residues": MAX_MEMBER_RESIDUES, "site_link_A": SITE_LINK,
                  "metal_contact_A": METAL_CONTACT, "dev": f"mcsa_id % {DEV_EVERY} == 0"},
        "counts": dict(counts, structures=len(corpus), rejected=len(rejected),
                       download_failures=len(failed) + len(failed_more)),
        "homologue_table_sha256": hashlib.sha256(cached("homologues_residues.json", HOMOLOGUES_URL)).hexdigest(),
        "queries": out_queries,
        "rejected": rejected,
        "download_failures": dict(failed, **failed_more),
        "structures": [dict(corpus_facts[pdb], path=os.path.relpath(os.path.join(DATA_DIR, pdb + ".cif"), HERE),
                            **files[pdb]) for pdb in corpus],
    }
    with open(MANIFEST, "w") as out:
        json.dump(manifest, out, indent=1)
        out.write("\n")
    log(f"{len(corpus)} structures, {counts['queries']} sites ({counts['with_positives']} with a conserved "
        f"homologue in the corpus); strata: convergent {counts['stratum_convergent']}, hinge "
        f"{counts['stratum_hinge']}, metal {counts['stratum_metal']}; dev {counts['dev']}, held out "
        f"{counts['held_out']}; {time.time() - started:.0f} s; manifest at {MANIFEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
