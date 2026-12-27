#!/usr/bin/env python3
"""Assemble the holo protein-ligand benchmark of the split-leakage study.

    python3 -I bench/fetch_holo.py            # download what bench/holo_manifest.json pins
    python3 -I bench/fetch_holo.py --resolve  # choose the complexes again, then download

About a thousand crystal structures of a protein with a bound ligand, in nineteen ligand
classes (cofactors, nucleotides, drug families), land in `bench/data_holo/structures/<ID>.cif`.
Every complex has one class and one designated ligand; the pocket around the first copy of that
ligand in the file is the pocket the study looks at.

What a complex is comes from outside sources, never from a search tool under test:

    RCSB    which ligands (chemical components) an entry holds, its resolution, its release
            date, the Pfam family of its chains and their sequence clusters
    KLIFS   for protein kinases: the DFG conformation and which sub-pockets the inhibitor fills
            (klifs.net); this is what tells a type-I from a type-II inhibitor complex

How a class is filled (the same rule for every class, fixed before any search tool ran):
candidates are X-ray entries of proteins only, at 2.5 Å or better, of at most 1,500 residues,
released by the cut-off date, ordered by resolution. They are taken round by round: in round
one the best-resolved entry of every 50 %-identity sequence cluster, in round two a second entry
of each cluster, and so on, until the class holds its quota. A class whose ligand varies (kinase
inhibitors, sulfonamides, protease inhibitors) takes a different ligand each time it returns to
a cluster. An entry is used by one class only; the narrow classes choose first. After the
download an entry is kept only if the first copy of its ligand has at least six heavy atoms and
at least eight protein residues within 5 Å; one that fails is replaced by the next candidate.

Only the Python standard library is used. This script and the other `fetch_*.py` scripts are the
only places the benchmark talks to the network.
"""

import argparse
import concurrent.futures
import gzip
import hashlib
import importlib.util
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def sibling(name):
    """Loads `bench/<name>.py` as a module (`python3 -I` keeps this folder off the path)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fb = sibling("fetch_benchmark")

MANIFEST = os.path.join(HERE, "holo_manifest.json")
DATA_DIR = os.path.join(HERE, "data_holo", "structures")
KLIFS_KINASES = "https://klifs.net/api/kinase_names"
KLIFS_STRUCTURES = "https://klifs.net/api/structures_list?kinase_ID={ids}"

QUOTA = 60
MAX_PER_CLUSTER = 8
CLUSTER_IDENTITY = 50
MAX_RESOLUTION = 2.5
MAX_RESIDUES = 1500
CANDIDATE_ROWS = 1000
POCKET_RADIUS = 5.0
MIN_LIGAND_ATOMS = 6
MIN_POCKET_RESIDUES = 8

AA = {"ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE", "LEU", "LYS", "MET", "PHE",
      "PRO", "SER", "THR", "TRP", "TYR", "VAL", "MSE", "SEC", "PYL"}

# Never the designated ligand of a class that takes "whatever inhibitor is bound": additives,
# sugars of glycosylation, detergents, lipids and the cofactors that have a class of their own.
NOT_AN_INHIBITOR = set("""HOH WAT DOD GOL EDO PEG PGE PG4 1PE 2PE P6G PE4 15P MPD MRD TRS MES EPE BTB DMS ACT ACY
FMT SO4 PO4 SUL NO3 IPA EOH BME DTT IMD CIT FLC TLA MLI BOG LDA LMT SDS C8E HEZ NAG MAN BMA FUC GAL BGC GLC SIA
NDG OLC OLA PLM MYR STE CLR HEM ATP ADP ANP ACP AGS AMP ADN GTP GDP NAD NAP NDP FAD FMN SAM SAH COA PLP""".split())

# A zinc-binding primary sulfonamide, sulfamate or sulfamide group, as the archive's SMILES
# strings write it: a sulfonyl with a nitrogen that has no other neighbour.
PRIMARY_SULFONAMIDE = re.compile(
    r"^NS\(=O\)\(=O\)|S\(=O\)\(=O\)N(?:$|\))|S\(=O\)\(=O\)\[NH-\](?:$|\))|S\(N\)\(=O\)=O|S\(=O\)\(N\)=O")

# ── the classes ──────────────────────────────────────────────────────────────────────────────
#
# In the order they choose. `ligands` names the chemical components of a class outright; the
# other classes say which proteins they are about (`pfam`, or KLIFS for the kinases) and take the
# bound ligand that fits `rule`. Every id below was checked against the archive's name for it.

CLASSES = [
    {"name": "kinase_type2", "title": "protein kinase, type-II inhibitor (DFG-out, back pocket)", "kind": "klifs",
     "varied": True,
     "rule": "KLIFS: every chain DFG-out and its inhibitor reaches the back pocket; inhibitor of 250 Da or more"},
    {"name": "kinase_type1", "title": "protein kinase, type-I inhibitor (DFG-in, front cleft)", "kind": "klifs",
     "varied": True,
     "rule": "KLIFS: every chain DFG-in and alpha-C-in and its inhibitor stays out of the back pocket; "
             "inhibitor of 250 Da or more, not a nucleotide"},
    {"name": "ca_sulfonamide", "title": "carbonic anhydrase, sulfonamide inhibitor", "kind": "pfam",
     "pfam": ["PF00194"], "varied": True,
     "rule": "alpha-carbonic anhydrase (Pfam PF00194) with a ligand of 150 Da or more that carries a primary "
             "sulfonamide, sulfamate or sulfamide group"},
    {"name": "protease_inhibitor", "title": "aspartic protease, inhibitor", "kind": "pfam",
     "pfam": ["PF00026", "PF00077"], "varied": True,
     "rule": "pepsin-like or retroviral aspartic protease (Pfam PF00026, PF00077) with a non-polymer ligand "
             "of 300 to 1,000 Da that is not an additive, sugar, detergent or cofactor: the heaviest one"},
    {"name": "folate", "title": "folate and antifolates", "kind": "ligands",
     "ligands": ["MTX", "FOL", "DHF", "THG", "FFO", "C2F", "LYA", "D16", "TOP"]},
    {"name": "steroid", "title": "steroid hormones and bile acids", "kind": "ligands",
     "ligands": ["EST", "TES", "DHT", "STR", "HCY", "DEX", "AS4", "ASD", "AND", "PDN", "C0R", "1CA", "ANB",
                 "AE2", "CHD", "DXC"]},
    {"name": "nucleoside", "title": "nucleosides and nucleoside analogs", "kind": "ligands",
     "ligands": ["ADN", "THM", "URI", "CTN", "NOS", "GMP", "3D1", "DCZ", "DUR", "MTA", "TBN", "3AD", "FMC",
                 "5ID", "2FA", "CL9", "AR3", "GEO", "AC2", "GA2", "RBV", "AZZ", "3TC"]},
    {"name": "tpp", "title": "thiamine diphosphate", "kind": "ligands", "ligands": ["TPP"]},
    {"name": "glutathione", "title": "glutathione", "kind": "ligands", "ligands": ["GSH", "GTX"]},
    {"name": "coa", "title": "coenzyme A and acetyl-CoA", "kind": "ligands", "ligands": ["COA", "ACO"]},
    {"name": "plp", "title": "pyridoxal phosphate", "kind": "ligands", "ligands": ["PLP", "PMP"]},
    {"name": "sam_sah", "title": "S-adenosylmethionine and S-adenosylhomocysteine", "kind": "ligands",
     "ligands": ["SAM", "SAH"]},
    {"name": "fmn", "title": "flavin mononucleotide", "kind": "ligands", "ligands": ["FMN"]},
    {"name": "heme", "title": "heme", "kind": "ligands", "ligands": ["HEM"]},
    {"name": "gtp_gdp", "title": "GTP, GDP and analogs", "kind": "ligands", "ligands": ["GTP", "GDP", "GNP", "GSP"]},
    {"name": "nadp", "title": "NADP(H)", "kind": "ligands", "ligands": ["NAP", "NDP"]},
    {"name": "fad", "title": "flavin adenine dinucleotide", "kind": "ligands", "ligands": ["FAD"]},
    {"name": "nad", "title": "NAD(H)", "kind": "ligands", "ligands": ["NAD", "NAI"]},
    {"name": "atp_adp", "title": "ATP, ADP and analogs", "kind": "ligands",
     "ligands": ["ATP", "ADP", "ANP", "ACP", "AGS"]},
]

KINASE_NUCLEOTIDES = {"ATP", "ADP", "ANP", "ACP", "AGS", "AMP", "ADN"}


# ── what the archive says ────────────────────────────────────────────────────────────────────

ENTRY_FIELDS = """
  rcsb_id
  struct { title }
  exptl { method }
  rcsb_entry_info { resolution_combined deposited_polymer_monomer_count selected_polymer_entity_types }
  rcsb_accession_info { initial_release_date }
  polymer_entities {
    entity_poly { rcsb_entity_polymer_type rcsb_sample_sequence_length }
    rcsb_polymer_entity { pdbx_description }
    rcsb_polymer_entity_group_membership { group_id aggregation_method similarity_cutoff }
    rcsb_polymer_entity_annotation { annotation_id type }
  }
  nonpolymer_entities {
    nonpolymer_comp { chem_comp { id name formula_weight } rcsb_chem_comp_descriptor { SMILES } }
  }
"""


def facts_of(entry):
    info = entry.get("rcsb_entry_info") or {}
    longest, pfam = None, set()
    for entity in entry.get("polymer_entities") or []:
        poly = entity.get("entity_poly") or {}
        if poly.get("rcsb_entity_polymer_type") != "Protein":
            continue
        for note in entity.get("rcsb_polymer_entity_annotation") or []:
            if note.get("type") == "Pfam":
                pfam.add(note["annotation_id"])
        length = poly.get("rcsb_sample_sequence_length") or 0
        if longest is None or length > longest[0]:
            groups = {}
            for group in entity.get("rcsb_polymer_entity_group_membership") or []:
                if group.get("aggregation_method") == "sequence_identity":
                    groups[int(group["similarity_cutoff"])] = group["group_id"]
            longest = (length, (entity.get("rcsb_polymer_entity") or {}).get("pdbx_description") or "", groups)
    ligands = {}
    for entity in entry.get("nonpolymer_entities") or []:
        comp = entity.get("nonpolymer_comp") or {}
        chem = comp.get("chem_comp") or {}
        if chem.get("id"):
            ligands[chem["id"]] = {"name": (chem.get("name") or "").strip(), "weight": chem.get("formula_weight") or 0.0,
                                   "smiles": (comp.get("rcsb_chem_comp_descriptor") or {}).get("SMILES") or ""}
    return {
        "id": entry["rcsb_id"],
        "title": ((entry.get("struct") or {}).get("title") or "").strip().strip('"'),
        "method": ", ".join(m.get("method", "") for m in entry.get("exptl") or []),
        "resolution": (info.get("resolution_combined") or [None])[0],
        "residues": info.get("deposited_polymer_monomer_count"),
        "polymer_types": info.get("selected_polymer_entity_types"),
        "released": ((entry.get("rcsb_accession_info") or {}).get("initial_release_date") or "")[:10],
        "protein": longest[1] if longest else "",
        "clusters": longest[2] if longest else {},
        "pfam": sorted(pfam),
        "ligands": ligands,
    }


def describe(ids, log):
    out = {}
    ids = sorted(set(ids))
    for at in range(0, len(ids), 50):
        listed = ",".join(json.dumps(i) for i in ids[at:at + 50])
        raw = fb.http(fb.GRAPHQL_URL, {"query": "{ entries(entry_ids: [%s]) { %s } }" % (listed, ENTRY_FIELDS)})
        for entry in (json.loads(raw).get("data") or {}).get("entries") or []:
            out[entry["rcsb_id"]] = facts_of(entry)
        if (at // 50) % 10 == 9:
            log(f"    described {min(at + 50, len(ids))}/{len(ids)} entries")
    return out


def entry_search(nodes, rows):
    """The ids of the entries matching all of `nodes` and the corpus-wide conditions, best
    resolution first, at most `rows` of them; and how many there are in all."""
    nodes = nodes + [
        fb.term("exptl.method", "exact_match", "X-RAY DIFFRACTION"),
        fb.term("rcsb_entry_info.resolution_combined", "less_or_equal", MAX_RESOLUTION),
        fb.term("rcsb_entry_info.selected_polymer_entity_types", "exact_match", "Protein (only)"),
        fb.term("rcsb_entry_info.deposited_polymer_monomer_count", "less_or_equal", MAX_RESIDUES),
        fb.term("rcsb_accession_info.initial_release_date", "less_or_equal", fb.RELEASED_BY),
    ]
    ids, total, start = [], 0, 0
    while start < rows:
        body = {"query": fb.both(nodes), "return_type": "entry",
                "request_options": {
                    "paginate": {"start": start, "rows": min(500, rows - start)},
                    "sort": [{"sort_by": "rcsb_entry_info.resolution_combined", "direction": "asc"},
                             {"sort_by": "rcsb_entry_container_identifiers.entry_id", "direction": "asc"}],
                    "results_content_type": ["experimental"]}}
        raw = fb.http(fb.SEARCH_URL, body)
        if not raw:
            break
        answer = json.loads(raw)
        page = [row["identifier"] for row in answer.get("result_set", [])]
        total = answer.get("total_count", total)
        ids += page
        start += len(page)
        if not page or start >= total:
            break
    return ids, total


def suitable(facts):
    """Why an entry cannot be in the corpus at all, or None."""
    if facts is None:
        return "not in the archive"
    if "X-RAY" not in facts["method"]:
        return f"method {facts['method']}"
    if facts["resolution"] is None or facts["resolution"] > MAX_RESOLUTION:
        return f"resolution {facts['resolution']} Å"
    if facts["polymer_types"] != "Protein (only)":
        return f"polymers: {facts['polymer_types']}"
    if facts["residues"] is None or facts["residues"] > MAX_RESIDUES:
        return f"{facts['residues']} residues"
    if not facts["released"] or facts["released"] > fb.RELEASED_BY:
        return f"released {facts['released']}"
    if CLUSTER_IDENTITY not in facts["clusters"]:
        return "no sequence cluster"
    return None


# ── candidates of each kind of class ─────────────────────────────────────────────────────────

def candidate(facts, ligand, note=None):
    out = {"id": facts["id"], "ligand": ligand, "ligand_name": facts["ligands"][ligand]["name"],
           "ligand_weight": round(facts["ligands"][ligand]["weight"], 1),
           "title": facts["title"], "protein": facts["protein"], "resolution": facts["resolution"],
           "residues": facts["residues"], "released": facts["released"], "pfam": facts["pfam"],
           "cluster50": facts["clusters"][CLUSTER_IDENTITY], "cluster30": facts["clusters"].get(30, "")}
    if note:
        out["klifs"] = note
    return out


def in_order(candidates):
    return sorted(candidates, key=lambda c: (c["resolution"], c["id"]))


def ligand_candidates(spec, log):
    ids, total = entry_search([{"type": "terminal", "service": "text", "parameters": {
        "attribute": "rcsb_nonpolymer_entity_container_identifiers.nonpolymer_comp_id",
        "operator": "in", "value": spec["ligands"]}}], CANDIDATE_ROWS)
    known = describe(ids, log)
    out = []
    for pdb_id in ids:
        facts = known.get(pdb_id)
        if suitable(facts) is not None:
            continue
        held = [l for l in spec["ligands"] if l in facts["ligands"]]
        if held:
            out.append(candidate(facts, held[0]))
    return in_order(out), total


def pfam_candidates(spec, log):
    ids, total = entry_search([fb.either([fb.pfam_is(a) for a in spec["pfam"]])], 4000)
    known = describe(ids, log)
    out = []
    for pdb_id in ids:
        facts = known.get(pdb_id)
        if suitable(facts) is not None or not set(spec["pfam"]) & set(facts["pfam"]):
            continue
        if spec["name"] == "ca_sulfonamide":
            fits = [l for l, c in facts["ligands"].items() if c["weight"] >= 150 and PRIMARY_SULFONAMIDE.search(c["smiles"])]
        else:
            fits = [l for l, c in facts["ligands"].items()
                    if 300 <= c["weight"] <= 1000 and l not in NOT_AN_INHIBITOR and "C" in c["smiles"].upper()]
        if fits:
            fits.sort(key=lambda l: (-facts["ligands"][l]["weight"], l))
            out.append(candidate(facts, fits[0]))
    return in_order(out), total


def klifs_rows(log):
    """Every structure row of KLIFS: one per kinase chain (and alternate conformation)."""
    names = json.loads(fb.http(KLIFS_KINASES))
    ids = sorted({int(n["kinase_ID"]) for n in names})
    rows = []
    for at in range(0, len(ids), 40):
        chunk = ",".join(str(i) for i in ids[at:at + 40])
        try:
            page = json.loads(fb.http(KLIFS_STRUCTURES.format(ids=chunk)))
        except Exception:  # noqa: BLE001 - KLIFS answers 400 when none of the kinases has a structure
            page = []
        rows += page if isinstance(page, list) else []
    log(f"  KLIFS: {len(rows)} chain rows of {len(ids)} kinases")
    return rows


def kinase_type(row):
    """"type2", "type1" or None for one KLIFS chain row, by the rules of the two kinase classes."""
    ligand = row.get("ligand")
    if not ligand or not isinstance(ligand, str) or row.get("allosteric_ligand") not in (0, "0", None, ""):
        return None
    if row.get("DFG") == "out" and row.get("back"):
        return "type2"
    if row.get("DFG") == "in" and row.get("aC_helix") == "in" and not row.get("back") and ligand not in KINASE_NUCLEOTIDES:
        return "type1"
    return None


def klifs_candidates(rows, log):
    """{class name: candidates}: a structure is in a kinase class when KLIFS lists one inhibitor
    for it and every chain row gives the same type."""
    by_pdb = {}
    for row in rows:
        by_pdb.setdefault(str(row["pdb"]).upper(), []).append(row)
    wanted = {}
    for pdb_id, chains in by_pdb.items():
        ligands = {r.get("ligand") for r in chains if isinstance(r.get("ligand"), str) and r.get("ligand")}
        types = {kinase_type(r) for r in chains}
        if len(ligands) != 1 or len(types) != 1 or None in types:
            continue
        resolution = min((r.get("resolution") or 99.0) for r in chains)
        if resolution <= MAX_RESOLUTION:
            wanted[pdb_id] = (types.pop(), ligands.pop(), chains[0].get("kinase") or "", resolution)
    out = {"kinase_type1": [], "kinase_type2": []}
    totals = {"kinase_type1": 0, "kinase_type2": 0}
    listed = {"kinase_type1": [], "kinase_type2": []}
    for pdb_id, (kind, _, _, resolution) in wanted.items():
        listed["kinase_" + kind].append((resolution, pdb_id))
    asked = []
    for name, items in listed.items():
        totals[name] = len(items)
        asked += [pdb_id for _, pdb_id in sorted(items)[:CANDIDATE_ROWS]]
    known = describe(asked, log)
    for pdb_id in asked:
        kind, ligand, kinase, _ = wanted[pdb_id]
        facts = known.get(pdb_id)
        if suitable(facts) is not None or ligand not in facts["ligands"] or facts["ligands"][ligand]["weight"] < 250:
            continue
        out["kinase_" + kind].append(candidate(facts, ligand, {"kinase": kinase, "type": kind}))
    return {name: in_order(items) for name, items in out.items()}, totals


# ── files ────────────────────────────────────────────────────────────────────────────────────

def path_of(pdb_id):
    return os.path.join(DATA_DIR, pdb_id + ".cif")


def atoms_of(path):
    """(group, residue name, chain, number, insertion code, element, x, y, z) of every atom of
    the first model of an mmCIF file, in file order."""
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
            at = {name: i for i, name in enumerate(columns)}
            model = cells[at["pdbx_PDB_model_num"]] if "pdbx_PDB_model_num" in at else "1"
            if first_model is None:
                first_model = model
            if model != first_model:
                continue
            try:
                xyz = (float(cells[at["Cartn_x"]]), float(cells[at["Cartn_y"]]), float(cells[at["Cartn_z"]]))
            except (KeyError, ValueError):
                continue
            rows.append((cells[at["group_PDB"]], cells[at["label_comp_id"]],
                         cells[at.get("auth_asym_id", at.get("label_asym_id"))],
                         cells[at.get("auth_seq_id", at.get("label_seq_id"))],
                         cells[at["pdbx_PDB_ins_code"]] if "pdbx_PDB_ins_code" in at else "?",
                         cells[at["type_symbol"]].upper() if "type_symbol" in at else "") + xyz)
    return rows


def pocket_of(path, ligand):
    """(heavy atoms of the first copy of `ligand` in the file, protein residues with an atom
    within POCKET_RADIUS of it as sorted "chain:number" texts)."""
    rows = atoms_of(path)
    first, key = [], None
    for row in rows:
        if row[0] == "HETATM" and row[1] == ligand:
            this = (row[2], row[3], row[4])
            if key is None:
                key = this
            if this != key:
                break
            if row[5] not in ("H", "D"):
                first.append(row[6:9])
        elif key is not None:
            break
    near = set()
    limit = POCKET_RADIUS * POCKET_RADIUS
    for row in rows:
        if row[0] != "ATOM" or row[1] not in AA:
            continue
        x, y, z = row[6:9]
        for lx, ly, lz in first:
            if (x - lx) ** 2 + (y - ly) ** 2 + (z - lz) ** 2 <= limit:
                near.add((row[2], row[3] + ("" if row[4] in ("?", ".") else row[4])))
                break
    return len(first), sorted(f"{chain}:{number}" for chain, number in near)


def fetch_one(entry):
    """Makes sure the file of `entry` is on disk and says what its pocket looks like:
    (entry, SHA-256, bytes, ligand heavy atoms, pocket residues, downloaded now)."""
    path = path_of(entry["id"])
    fresh = False
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = gzip.decompress(fb.http(fb.DOWNLOAD_URL.format(id=entry["id"])))
        if b"_atom_site." not in text:
            raise RuntimeError(f"{entry['id']}: no atom records in the download")
        with open(path + ".part", "wb") as handle:
            handle.write(text)
        os.replace(path + ".part", path)
        fresh = True
    with open(path, "rb") as handle:
        data = handle.read()
    heavy, pocket = pocket_of(path, entry["ligand"])
    return entry, hashlib.sha256(data).hexdigest(), len(data), heavy, pocket, fresh


def fetch_all(entries, jobs):
    """`fetch_one` for every entry: ({id: result}, {id: error text})."""
    done, failed = {}, {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(fetch_one, entry): entry for entry in entries}
        for future in concurrent.futures.as_completed(futures):
            entry = futures[future]
            try:
                done[entry["id"]] = future.result()
            except Exception as err:  # noqa: BLE001 - every failure is reported, none hidden
                failed[entry["id"]] = str(err)
    return done, failed


def why_not_kept(heavy, pocket):
    if heavy < MIN_LIGAND_ATOMS:
        return f"the first copy of the ligand has {heavy} heavy atoms"
    if len(pocket) < MIN_POCKET_RESIDUES:
        return f"{len(pocket)} protein residues within {POCKET_RADIUS} Å of the ligand"
    return None


def choose_class(spec, candidates, taken, jobs, log):
    """Fills one class from its candidates, round by round over the sequence clusters."""
    kept, rejected, tried = [], [], set()
    count, ligands = {}, {}
    for turn in range(1, MAX_PER_CLUSTER + 1):
        while len(kept) < QUOTA:
            batch, seen = [], set()
            for item in candidates:
                cluster = item["cluster50"]
                if item["id"] in tried or item["id"] in taken or cluster in seen or count.get(cluster, 0) >= turn:
                    continue
                if spec.get("varied") and item["ligand"] in ligands.get(cluster, ()):
                    continue
                seen.add(cluster)
                batch.append(item)
                if len(batch) == QUOTA - len(kept):
                    break
            if not batch:
                break
            done, failed = fetch_all(batch, jobs)
            for item in batch:
                tried.add(item["id"])
                if item["id"] in failed:
                    rejected.append({"id": item["id"], "class": spec["name"], "why": "download: " + failed[item["id"]]})
                    continue
                _, digest, size, heavy, pocket, _ = done[item["id"]]
                why = why_not_kept(heavy, pocket)
                if why is not None:
                    rejected.append({"id": item["id"], "class": spec["name"], "why": why})
                    os.remove(path_of(item["id"]))
                    continue
                entry = dict(item)
                entry.update({"class": spec["name"], "ligand_atoms": heavy, "pocket_residues": len(pocket),
                              "pocket_chains": sorted({p.split(":")[0] for p in pocket}),
                              "path": os.path.relpath(path_of(item["id"]), HERE), "sha256": digest, "bytes": size})
                kept.append(entry)
                taken.add(item["id"])
                count[item["cluster50"]] = count.get(item["cluster50"], 0) + 1
                ligands.setdefault(item["cluster50"], set()).add(item["ligand"])
    log(f"  {spec['name']}: {len(kept)} of {QUOTA} from {len(candidates)} candidates, {len(count)} sequence clusters, "
        f"{len({e['ligand'] for e in kept})} ligands, {len(rejected)} rejected after download")
    return kept, rejected


def resolve(jobs, log):
    log("asking KLIFS which kinase complexes are type I and type II ...")
    kinase, kinase_totals = klifs_candidates(klifs_rows(log), log)
    structures, rejected, classes, taken = [], [], [], set()
    for spec in CLASSES:
        if spec["kind"] == "klifs":
            candidates, total = kinase[spec["name"]], kinase_totals[spec["name"]]
        elif spec["kind"] == "pfam":
            candidates, total = pfam_candidates(spec, log)
        else:
            candidates, total = ligand_candidates(spec, log)
        kept, dropped = choose_class(spec, candidates, taken, jobs, log)
        structures += kept
        rejected += dropped
        names = {}
        for entry in kept:
            names[entry["ligand"]] = entry["ligand_name"]
        classes.append({"name": spec["name"], "title": spec["title"], "kind": spec["kind"],
                        "rule": spec.get("rule") or "an entry that holds one of the listed chemical components; "
                                                    "the first listed one it holds is its ligand",
                        "ligands_listed": spec.get("ligands"), "pfam": spec.get("pfam"),
                        "entries_in_archive": total, "candidates": len(candidates), "chosen": len(kept),
                        "sequence_clusters": len({e["cluster50"] for e in kept}),
                        "ligands_chosen": dict(sorted(names.items()))})
    return structures, rejected, classes


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--resolve", action="store_true",
                        help="choose the complexes again, replacing holo_manifest.json")
    parser.add_argument("--jobs", type=int, default=8, help="concurrent downloads (default 8)")
    parser.add_argument("--strict", action="store_true",
                        help="fail when a file's SHA-256 differs from the manifest's")
    args = parser.parse_args()

    def log(message):
        print(message, flush=True)

    started = time.time()
    if args.resolve or not os.path.exists(MANIFEST):
        structures, rejected, classes = resolve(args.jobs, log)
    else:
        with open(MANIFEST, "r", encoding="utf-8") as handle:
            old = json.load(handle)
        structures, rejected, classes = old["structures"], old.get("rejected", []), old["classes"]
        log(f"using the {len(structures)} complexes pinned in {os.path.relpath(MANIFEST)}")
        done, failed = fetch_all(structures, args.jobs)
        for pdb_id, why in sorted(failed.items()):
            log(f"FAILED {pdb_id}: {why}")
        if failed:
            raise SystemExit(f"{len(failed)} downloads failed; run again to retry them")
        changed = sorted(e["id"] for e in structures if done[e["id"]][1] != e["sha256"])
        if changed:
            note = f"{len(changed)} files differ from the manifest's SHA-256: {' '.join(changed)}"
            if args.strict:
                raise SystemExit(note)
            log("warning: " + note)
        log(f"{sum(1 for item in done.values() if item[5])} downloaded now")

    order = [spec["name"] for spec in CLASSES]
    structures.sort(key=lambda e: (order.index(e["class"]), e["id"]))
    manifest = {
        "about": "Holo protein-ligand benchmark of the split-leakage study; written by bench/fetch_holo.py",
        "sources": {"structures, ligands, Pfam and sequence clusters": "RCSB PDB",
                    "kinase conformation and inhibitor sub-pockets": "KLIFS"},
        "released_by": fb.RELEASED_BY,
        "rule": {"method": "X-ray", "max_resolution": MAX_RESOLUTION, "max_residues": MAX_RESIDUES,
                 "polymers": "protein only", "order": "resolution, then id",
                 "rounds": f"one entry per {CLUSTER_IDENTITY} %-identity sequence cluster of the longest protein "
                           f"chain per round, at most {MAX_PER_CLUSTER} rounds, {QUOTA} entries a class; a class "
                           "whose ligand varies takes a different ligand each time it returns to a cluster",
                 "one_class_per_entry": "classes choose in the order listed; an entry taken is not offered again",
                 "pocket_check": f"the first copy of the ligand has at least {MIN_LIGAND_ATOMS} heavy atoms and at "
                                 f"least {MIN_POCKET_RESIDUES} protein residues within {POCKET_RADIUS} Å"},
        "classes": classes,
        "total_structures": len(structures),
        "structures": structures,
        "rejected": rejected,
    }
    with open(MANIFEST + ".part", "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1, sort_keys=False)
        handle.write("\n")
    os.replace(MANIFEST + ".part", MANIFEST)
    wanted = {os.path.abspath(path_of(entry["id"])) for entry in structures}
    stray = []
    for name in sorted(os.listdir(DATA_DIR)) if os.path.isdir(DATA_DIR) else []:
        path = os.path.abspath(os.path.join(DATA_DIR, name))
        if path not in wanted:
            os.remove(path)
            stray.append(name)
    if stray:
        log(f"removed {len(stray)} files the manifest does not name")
    log(f"{len(structures)} complexes in {len(classes)} classes; manifest written to {os.path.relpath(MANIFEST)} "
        f"in {time.time() - started:.0f} s")
    for item in classes:
        log(f"  {item['name']}: {item['chosen']} complexes, {item['sequence_clusters']} sequence clusters, "
            f"{len(item['ligands_chosen'])} ligands")


if __name__ == "__main__":
    main()
