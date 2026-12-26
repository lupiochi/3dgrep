#!/usr/bin/env python3
"""Assemble the 1,000-structure corpus (Tier 2) for the Folddisco / Foldseek comparison.

    python3 -I bench/fetch_tier2.py            # download what bench/mcsa_manifest.json pins
    python3 -I bench/fetch_tier2.py --resolve  # choose the structures again, then download
    python3 -I bench/fetch_tier2.py --sources  # also fetch the source of Folddisco and Foldseek

Tier 1 is the 256-structure corpus of `bench/manifest.json`, taken over unchanged (the files are
copied from `bench/data/structures/`). Tier 2 adds, in `bench/data_1k/structures/<set>/<ID>.cif`:

    mcsa_<family>     enzymes of twelve families whose catalytic site is in M-CSA
    kinase_dfg_out    protein kinases crystallised in the DFG-out state
    decoy_t2          more background structures, until the corpus holds 1,000

Three outside sources decide what a structure is, and none of them is a search tool under test:

    M-CSA   the reference structure and the catalytic residues of each family
            (www.ebi.ac.uk/thornton-srv/m-csa)
    RCSB    Pfam family, CATH superfamily and EC number of every structure; a structure is a
            member of a family when it carries the family's Pfam accession
    KLIFS   the DFG conformation (in / out) of every kinase structure (klifs.net)

Only the Python standard library is used, and this script and `fetch_benchmark.py` are the only
places the benchmark talks to the network.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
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

TIER1_MANIFEST = fb.MANIFEST
MANIFEST = os.path.join(HERE, "mcsa_manifest.json")
DATA_DIR = os.path.join(HERE, "data_1k", "structures")
MCSA_ENTRY = "https://www.ebi.ac.uk/thornton-srv/m-csa/api/entries/?format=json&entries.mcsa_ids={id}"
KLIFS_URL = "https://klifs.net/api/structures_pdb_list?pdb-codes={ids}"

RESOLVED = os.path.join(HERE, "tmp", "tier2_resolved.json")
TOTAL = 1000
MEMBERS_PER_FAMILY = 10
MAX_RESOLUTION = 2.2
MAX_MEMBER_RESIDUES = 1500

# ── the twelve families ──────────────────────────────────────────────────────────────────────
#
# Chosen, with their residues, before any search tool was run on them, and none was dropped or
# swapped afterwards. `residues` are author residue numbers on `chain` of the M-CSA reference
# structure; every one of them must be a residue M-CSA lists for that entry with a side-chain
# role (main-chain-only roles are left out: no tool here matches backbone atoms alone). M-CSA
# lists more than five residues for some entries; `kept` says which were taken and why.
# `pfam` is the Pfam annotation of the reference's catalytic domain and defines membership.
# `ec` narrows the search for members to enzymes (lysozyme's Pfam also holds alpha-lactalbumin).

FAMILIES = [
    {"name": "trypsin", "title": "PA clan serine peptidase (trypsin)", "mcsa_id": 173,
     "reference": "1PQ5", "chain": "A", "residues": [56, 99, 195],
     "kept": "the Ser-His-Asp triad",
     "pfam": ["PF00089"], "cath": ["2.40.10.10"], "ec": ["3.4.21"], "tier1_set": "serine_pa",
     "neutral": ["subtilisin"]},
    {"name": "subtilisin", "title": "SB clan serine peptidase (subtilisin)", "mcsa_id": 723,
     "reference": "1S01", "chain": "A", "residues": [32, 64, 155, 221],
     "kept": "the triad and the oxyanion-hole Asn155",
     "pfam": ["PF00082"], "cath": ["3.40.50.200"], "ec": ["3.4.21"], "tier1_set": "serine_sb",
     "neutral": ["trypsin"]},
    {"name": "papain", "title": "Papain-family cysteine peptidase", "mcsa_id": 174,
     "reference": "9PAP", "chain": "A", "residues": [19, 25, 159, 175],
     "kept": "Cys-His-Asn and the oxyanion-hole Gln19",
     "pfam": ["PF00112"], "cath": ["3.90.70.10"], "ec": ["3.4.22"],
     # 9PAP was deposited with Cys25 oxidised (residue OCS, a HETATM record), so no tool that
     # matches residue types can be given it as a query. See `same_protein_query`.
     "query_from": {"uniprot": "P00784",
                    "why": "M-CSA's reference 9PAP has the catalytic Cys25 oxidised to cysteinesulfonic "
                           "acid (OCS); the query is taken from the best-resolved crystal structure of "
                           "the same protein (same residue numbers) in which the four residues are "
                           "unmodified"}},
    {"name": "carbonic_anhydrase", "title": "Alpha carbonic anhydrase", "mcsa_id": 216,
     "reference": "1CA2", "chain": "A", "residues": [94, 96, 106, 119, 199],
     "kept": "the three zinc histidines, Thr199 and Glu106; the proton shuttle His64, which "
             "flips between two positions, is left out",
     "pfam": ["PF00194"], "cath": ["3.10.200.10"], "ec": ["4.2.1.1"], "also": ["3HS4"]},
    {"name": "thermolysin", "title": "Thermolysin-like zinc metallopeptidase", "mcsa_id": 176,
     "reference": "1KEI", "chain": "A", "residues": [142, 143, 146, 166, 231],
     "kept": "the zinc ligands His142, His146, Glu166, the base Glu143 and His231; Tyr157 and "
             "Asp226 are left out",
     "pfam": ["PF01447", "PF02868"], "cath": ["1.10.390.10", "3.10.170.10"], "ec": ["3.4.24"]},
    {"name": "carboxypeptidase_a", "title": "Carboxypeptidase A zinc peptidase", "mcsa_id": 171,
     "reference": "1M4L", "chain": "A", "residues": [69, 72, 127, 196, 270],
     "kept": "all five M-CSA residues",
     "pfam": ["PF00246"], "cath": ["3.40.630.10"], "ec": ["3.4.17"]},
    {"name": "lysozyme_c", "title": "C-type lysozyme (glycoside hydrolase family 22)", "mcsa_id": 203,
     "reference": "1DPX", "chain": "A", "residues": [35, 46, 52, 59],
     "kept": "the acid Glu35, the nucleophile Asp52 and Asn46, Asn59; Asp48 and Ser50 are "
             "left out",
     "pfam": ["PF00062"], "cath": ["1.10.530.10"], "ec": ["3.2.1.17"]},
    {"name": "rnase_a", "title": "Pancreatic ribonuclease (RNase A)", "mcsa_id": 164,
     "reference": "1RUV", "chain": "A", "residues": [12, 41, 119, 121],
     "kept": "His12, Lys41, His119 and Asp121; Phe120 acts through its main chain only",
     "pfam": ["PF00074"], "cath": ["3.10.130.10"], "ec": ["3.1.27", "4.6.1.18"]},
    {"name": "enolase", "title": "Enolase", "mcsa_id": 311,
     "reference": "7ENL", "chain": "A", "residues": [168, 211, 345, 373, 396],
     "kept": "the acid/base residues Glu168, Glu211, Lys345, His373, Lys396; the metal "
             "ligands and the loop residues Ser39, His159 are left out",
     "pfam": ["PF00113", "PF03952"], "cath": ["3.20.20.120", "3.30.390.10"], "ec": ["4.2.1.11"]},
    {"name": "beta_lactamase_a", "title": "Class A serine beta-lactamase", "mcsa_id": 2,
     "reference": "1BTL", "chain": "A", "residues": [70, 73, 130, 166, 234],
     "kept": "all five side-chain residues",
     "pfam": ["PF13354"], "cath": ["3.40.710.10"], "ec": ["3.5.2.6"]},
    {"name": "triosephosphate_isomerase", "title": "Triosephosphate isomerase", "mcsa_id": 324,
     "reference": "1TPH", "chain": "1", "residues": [11, 13, 95, 97, 165],
     "kept": "all five side-chain residues",
     "pfam": ["PF00121"], "cath": ["3.20.20.70"], "ec": ["5.3.1.1"]},
    {"name": "tyrosine_phosphatase", "title": "Protein tyrosine phosphatase (PTP1B)", "mcsa_id": 469,
     "reference": "1BZC", "chain": "A", "residues": [181, 215, 221, 222, 262],
     "kept": "all five M-CSA residues",
     "pfam": ["PF00102"], "cath": ["3.90.190.10"], "ec": ["3.1.3.48"]},
]

# ── kinase conformations ─────────────────────────────────────────────────────────────────────
#
# Kinases crystallised with a type-II inhibitor or otherwise reported DFG-out, in the order
# they are tried; one is taken when KLIFS calls every one of its chains DFG-out. At most one new
# structure per kinase, so that the set is not four more copies of Abl.
DFG_OUT_CANDIDATES = ["1T46", "4BKJ", "2OG8", "1W82", "2OO8", "3BEA", "3F82", "1IRK", "4AG8", "3LQ8"]
DFG_OUT_NEW = 7
KINASE_PFAM = ["PF00069", "PF07714"]
KINASE_MAX_RESOLUTION = 2.8

# The switch motif: the beta-3 lysine, the alpha-C glutamate it pairs with, and Asp-Phe-Gly.
DFG_QUERIES = [
    {"name": "dfg_out", "structure": "1IEP", "state": "out", "residues": "A:271,A:286,A:381,A:382,A:383",
     "expect": ["LYS", "GLU", "ASP", "PHE", "GLY"]},
    {"name": "dfg_in", "structure": "1ATP", "state": "in", "residues": "E:72,E:91,E:184,E:185,E:186",
     "expect": ["LYS", "GLU", "ASP", "PHE", "GLY"]},
]

# A ligand pocket of a family the pocket defaults were never looked at with.
POCKET_HOLDOUT = {"name": "ca_sulfonamide", "structure": "3HS4", "ligand": "AZM",
                  "family": "carbonic_anhydrase"}

# ── more background ──────────────────────────────────────────────────────────────────────────
DECOY_PAGES = 420
DECOY_ROWS = 25
EXTRA_EXCLUDED_EC = ["3.2.1.17", "4.2.1.1", "3.5.2.6", "5.3.1.1", "3.1.3.48", "4.2.1.11", "3.1.27",
                     "4.6.1.18"]
EXTRA_EXCLUDED_WORDS = re.compile(
    r"LYSOZYME|LACTALBUMIN|ANHYDRASE|LACTAMASE|ENOLASE|RIBONUCLEASE|PHOSPHATASE|TRIOSE|THERMOLYSIN|"
    r"CARBOXYPEPTIDASE|PAPAIN|CATHEPSIN", re.I)


def family_pfam():
    return sorted({p for family in FAMILIES for p in family["pfam"]})


def family_cath():
    return sorted({c for family in FAMILIES for c in family["cath"]})


def families_of(facts):
    """The names of the families whose Pfam accession (for the two Tier 1 clans: Pfam or CATH
    superfamily, as Tier 1 decided it) `facts` carries."""
    found = []
    for family in FAMILIES:
        if set(family["pfam"]) & set(facts["pfam"]):
            found.append(family["name"])
        elif "tier1_set" in family and set(family["cath"]) & set(facts["cath"]):
            found.append(family["name"])
    return found


# ── M-CSA and KLIFS ──────────────────────────────────────────────────────────────────────────

def mcsa_site(family):
    """What M-CSA says about the reference site of `family`, checked against the residues this
    script names for it."""
    # The filter is by M-CSA id; `/entries/<n>/` is by an internal key that is a different entry.
    found = [e for e in json.loads(fb.http(MCSA_ENTRY.format(id=family["mcsa_id"])))["results"]
             if e["mcsa_id"] == family["mcsa_id"]]
    if len(found) != 1:
        raise SystemExit(f"{family['name']}: M-CSA returned {len(found)} entries for id {family['mcsa_id']}")
    entry = found[0]
    listed = {}
    for residue in entry["residues"]:
        for chain in residue["residue_chains"]:
            if not chain.get("is_reference"):
                continue
            if chain["pdb_id"].upper() != family["reference"] or chain["chain_name"] != family["chain"]:
                continue
            main_chain_only = (residue.get("function_location_abv") or "").startswith("main")
            key = chain["auth_resid"]
            if key not in listed or not main_chain_only:
                listed[key] = {"number": key, "name": chain["code"].upper(),
                               "roles": residue.get("roles_summary", ""),
                               "main_chain_only": main_chain_only}
    residues = []
    for number in family["residues"]:
        found = listed.get(number)
        if found is None or found["main_chain_only"]:
            raise SystemExit(f"{family['name']}: M-CSA {family['mcsa_id']} has no side-chain residue "
                             f"{family['chain']}:{number} in {family['reference']}")
        residues.append({"chain": family["chain"], "number": number, "name": found["name"],
                         "roles": found["roles"]})
    left_out = [f"{v['name']}{k}" + (" (main chain)" if v["main_chain_only"] else "")
                for k, v in sorted(listed.items()) if k not in family["residues"]]
    return {"enzyme_name": entry["enzyme_name"], "ec": entry["all_ecs"],
            "uniprot": entry["reference_uniprot_id"],
            "url": "https://" + entry["url"] if not entry["url"].startswith("http") else entry["url"],
            "residues": residues, "listed_but_not_used": left_out}


def klifs_labels(ids):
    """{PDB id: {"dfg": in|out|mixed, "kinase": name, "chains": {chain: label}}} for the ids
    KLIFS knows."""
    out = {}
    ids = sorted(set(ids))
    for at in range(0, len(ids), 20):
        chunk = ",".join(i.lower() for i in ids[at:at + 20])
        try:
            rows = json.loads(fb.http(KLIFS_URL.format(ids=chunk)))
        except Exception:  # noqa: BLE001 - KLIFS answers 400 when it knows none of the ids
            rows = []
        for row in rows if isinstance(rows, list) else []:
            entry = out.setdefault(row["pdb"].upper(), {"kinase": row["kinase"], "chains": {}})
            entry["chains"][row["chain"]] = row["DFG"]
    for entry in out.values():
        states = set(entry["chains"].values())
        entry["dfg"] = states.pop() if len(states) == 1 else "mixed"
    return out


# ── choosing ─────────────────────────────────────────────────────────────────────────────────

def ec_under(facts, prefixes):
    return any(number == p or number.startswith(p + ".") for number in facts["ec"] for p in prefixes)


def why_not_family_member(family, facts):
    if facts is None:
        return "not in the archive"
    if "X-RAY" not in facts["method"].upper():
        return f"not a crystal structure ({facts['method']})"
    marks = families_of(facts)
    if family["name"] not in marks:
        return f"no {'/'.join(family['pfam'])} annotation (Pfam {facts['pfam']})"
    if len(marks) > 1 or fb.marks_of(facts) and "tier1_set" not in family:
        return "also annotated as another family or Tier 1 set"
    if not ec_under(facts, family["ec"]):
        return f"EC {facts['ec']} is not under {family['ec']}"
    if (facts["residues"] or 0) > MAX_MEMBER_RESIDUES:
        return f"{facts['residues']} residues deposited"
    return None


REFERENCE_CHECK_DIR = os.path.join(HERE, "tmp", "reference_check")
UNIPROT_ATTRIBUTE = ("rcsb_polymer_entity_container_identifiers.reference_sequence_identifiers."
                     "database_accession")


def same_protein_query(family, site, taken, log):
    """For a family whose M-CSA reference structure cannot be the query (`query_from`): the
    best-resolved crystal structure of the same UniProt entry, without mutations, in which every
    residue of the site has the name M-CSA gives it. Candidates are tried in order of resolution,
    then id, and nothing about any search tool's output enters the choice."""
    import gzip
    rule = family["query_from"]
    nodes = fb.crystal_nodes(MAX_RESOLUTION)
    nodes.append(fb.term(UNIPROT_ATTRIBUTE, "exact_match", rule["uniprot"]))
    nodes.append(fb.term("entity_poly.rcsb_mutation_count", "equals", 0))
    body = {"query": fb.both(nodes), "return_type": "entry",
            "request_options": {"paginate": {"start": 0, "rows": 200},
                                "results_content_type": ["experimental"]}}
    raw = fb.http(fb.SEARCH_URL, body)
    ids = [row["identifier"] for row in json.loads(raw).get("result_set", [])] if raw else []
    known = fb.describe(ids)
    order = sorted((i for i in ids if i in known and known[i]["resolution"] is not None),
                   key=lambda i: (known[i]["resolution"], i))
    selectors = [f"{r['chain']}:{r['number']}" for r in site["residues"]]
    expect = [r["name"] for r in site["residues"]]
    os.makedirs(REFERENCE_CHECK_DIR, exist_ok=True)
    tried = []
    for pdb_id in order:
        if pdb_id in taken:
            tried.append({"id": pdb_id, "why": "already in the corpus"})
            continue
        reason = why_not_family_member(family, known[pdb_id])
        if reason is None:
            path = os.path.join(REFERENCE_CHECK_DIR, pdb_id + ".cif")
            if not os.path.exists(path):
                text = gzip.decompress(fb.http(fb.DOWNLOAD_URL.format(id=pdb_id)))
                with open(path + ".part", "wb") as handle:
                    handle.write(text)
                os.replace(path + ".part", path)
            problems = check_residues(pdb_id, selectors, expect, path)
            reason = "; ".join(problems) or None
        if reason is None:
            log(f"{family['name']}: query structure {pdb_id} ({known[pdb_id]['resolution']} Å) stands in for "
                f"{family['reference']}; passed over: {json.dumps(tried)}")
            return known[pdb_id], tried
        tried.append({"id": pdb_id, "why": reason})
    raise SystemExit(f"{family['name']}: no structure of {rule['uniprot']} holds the site unmodified: {tried}")


def choose_family(family, site, taken, tier1_ids, log):
    """The new members of `family`: its M-CSA reference, any hand-named structure, then the
    best-resolved member of each sequence cluster, widening the clusters until there are enough."""
    chosen, rejected = [], []
    hand = [family["reference"]] + family.get("also", [])
    known = fb.describe(hand)
    for pdb_id in hand:
        if pdb_id in tier1_ids:
            continue
        reason = why_not_family_member(family, known.get(pdb_id))
        if reason is not None:
            raise SystemExit(f"{pdb_id} must be in {family['name']} but: {reason}")
        chosen.append((known[pdb_id], "reference" if pdb_id == family["reference"] else "hand"))
        taken.add(pdb_id)
    query = family["reference"]
    if "query_from" in family:
        facts, tried = same_protein_query(family, site, taken, log)
        chosen.append((facts, f"query structure: best-resolved unmodified structure of UniProt "
                              f"{family['query_from']['uniprot']}"))
        taken.add(facts["id"])
        query = facts["id"]
        rejected += [dict(item, set="mcsa_" + family["name"] + " (query structure)") for item in tried]
    if "tier1_set" in family:
        return chosen, rejected, query
    for identity in (50, 70, 95):
        start = 0
        while len(chosen) < MEMBERS_PER_FAMILY and start < 200:
            nodes = fb.crystal_nodes(MAX_RESOLUTION)
            nodes.append(fb.either([fb.pfam_is(p) for p in family["pfam"]]))
            nodes.append(fb.either([fb.term("rcsb_polymer_entity.rcsb_ec_lineage.id", "exact_match", ec)
                                    for ec in family["ec"]]))
            nodes.append(fb.term("entity_poly.rcsb_mutation_count", "equals", 0))
            entities, _ = fb.search(nodes, start, 40, identity)
            if not entities:
                break
            start += 40
            ids = []
            for entity in entities:
                pdb_id = entity.split("_")[0]
                if pdb_id not in ids:
                    ids.append(pdb_id)
            known = fb.describe(ids)
            for pdb_id in ids:
                if len(chosen) >= MEMBERS_PER_FAMILY:
                    break
                if pdb_id in taken:
                    continue
                reason = why_not_family_member(family, known.get(pdb_id))
                if reason is None:
                    chosen.append((known[pdb_id], f"search, {identity}% identity clusters"))
                    taken.add(pdb_id)
        if len(chosen) >= MEMBERS_PER_FAMILY:
            break
    log(f"{family['name']}: {len(chosen)} new members")
    return chosen, rejected, query


def choose_dfg_out(taken, labels, log):
    chosen, rejected, kinases = [], [], set()
    known = fb.describe(DFG_OUT_CANDIDATES)
    for pdb_id in DFG_OUT_CANDIDATES:
        if len(chosen) >= DFG_OUT_NEW:
            break
        facts, label = known.get(pdb_id), labels.get(pdb_id)
        reason = None
        if pdb_id in taken:
            reason = "already in the corpus"
        elif facts is None:
            reason = "not in the archive"
        elif label is None or label["dfg"] != "out":
            reason = f"KLIFS does not call every chain DFG-out ({label and label['chains']})"
        elif not set(KINASE_PFAM) & set(facts["pfam"]):
            reason = f"no protein-kinase Pfam annotation ({facts['pfam']})"
        elif facts["resolution"] is None or facts["resolution"] > KINASE_MAX_RESOLUTION:
            reason = f"resolution {facts['resolution']} Å"
        elif families_of(facts):
            reason = "also annotated as an enzyme family"
        elif label["kinase"] in kinases:
            reason = f"a {label['kinase']} structure is already taken"
        if reason is None:
            chosen.append((facts, "hand, KLIFS DFG-out"))
            kinases.add(label["kinase"])
            taken.add(pdb_id)
        else:
            rejected.append({"id": pdb_id, "set": "kinase_dfg_out", "why": reason})
    log(f"kinase_dfg_out: {len(chosen)} of {DFG_OUT_NEW}")
    return chosen, rejected


def why_not_new_decoy(facts):
    reason = fb.why_not_decoy(facts)
    if reason is not None:
        return reason
    if set(facts["cath"]) & set(family_cath()):
        return "has the CATH superfamily of an enzyme family"
    if families_of(facts):
        return "annotated as one of the enzyme families"
    if ec_under(facts, EXTRA_EXCLUDED_EC):
        return "EC number of an enzyme family"
    if EXTRA_EXCLUDED_WORDS.search(facts["title"] + " " + facts["keywords"]):
        return "title or keywords name an enzyme family"
    return None


def choose_decoys(taken, used_cath, target, log):
    """`target` more background structures. A CATH superfamily that already has a decoy is used
    again only once every superfamily among the candidates has one."""
    spec = fb.DECOYS
    nodes = fb.crystal_nodes(spec["max_resolution"])
    nodes += [
        fb.term("rcsb_entry_info.deposited_polymer_monomer_count", "range",
                {"from": spec["min_residues"], "to": spec["max_residues"],
                 "include_lower": True, "include_upper": True}),
        fb.term("rcsb_entry_info.selected_polymer_entity_types", "exact_match", "Protein (only)"),
        fb.term("rcsb_entry_info.polymer_entity_count_protein", "equals", 1),
    ]
    for accession in fb.EXCLUDED_PFAM + family_pfam():
        nodes.append(fb.both([fb.term("rcsb_polymer_entity_annotation.annotation_id", "exact_match",
                                      accession, True)]))
    for number in fb.EXCLUDED_EC + EXTRA_EXCLUDED_EC:
        nodes.append(fb.term("rcsb_polymer_entity.rcsb_ec_lineage.id", "exact_match", number, True))
    _, clusters = fb.search(nodes, 0, 1, spec["identity"])
    if clusters == 0:
        raise SystemExit("the decoy search returned nothing")
    step = max(1, clusters // DECOY_PAGES)
    import concurrent.futures
    candidates, seen = [], set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        # `map` gives the pages back in page order, so the list is the same however they finish.
        pages = pool.map(lambda page: fb.search(nodes, page * step, DECOY_ROWS, spec["identity"])[0],
                         range(DECOY_PAGES))
        for page, entities in enumerate(pages):
            for entity in entities:
                pdb_id = entity.split("_")[0]
                if pdb_id not in seen and pdb_id not in taken:
                    seen.add(pdb_id)
                    candidates.append(pdb_id)
            if (page + 1) % 100 == 0:
                log(f"  decoy candidates: page {page + 1}/{DECOY_PAGES}, {len(candidates)} so far")
    log(f"decoy_t2: {clusters} sequence clusters match; {len(candidates)} candidates")
    known = fb.describe(candidates)
    candidates.sort(key=lambda i: hashlib.sha256(i.encode()).hexdigest())
    usable, reasons = [], {}
    for pdb_id in candidates:
        facts = known.get(pdb_id)
        reason = why_not_new_decoy(facts)
        if reason is None and not (spec["min_residues"] <= (facts["residues"] or 0) <= spec["max_residues"]):
            reason = "outside the size range"
        if reason is None and (facts["resolution"] is None or facts["resolution"] > spec["max_resolution"]):
            reason = "resolution"
        if reason is None:
            usable.append(facts)
        else:
            reasons[reason] = reasons.get(reason, 0) + 1
    count = {name: 1 for name in used_cath}
    chosen, picked = [], set()
    cap = 1
    while len(chosen) < target and cap <= 6:
        for facts in usable:
            if len(chosen) >= target:
                break
            if facts["id"] in picked:
                continue
            if any(count.get(name, 0) >= cap for name in facts["cath"]):
                continue
            for name in facts["cath"]:
                count[name] = count.get(name, 0) + 1
            picked.add(facts["id"])
            taken.add(facts["id"])
            chosen.append((facts, f"search, at most {cap} per CATH superfamily"))
        cap += 1
    log(f"decoy_t2: {len(chosen)} of {target} chosen from {len(usable)} usable candidates; "
        f"passed over: {json.dumps(reasons, sort_keys=True)}")
    return chosen


def resolve(tier1, sites, log):
    tier1_ids = {entry["id"] for entry in tier1["structures"]}
    taken = set(tier1_ids)
    structures, rejected, queries = [], [], {}
    for entry in tier1["structures"]:
        structures.append(dict(entry, tier=1))
    for family in FAMILIES:
        chosen, dropped, queries[family["name"]] = choose_family(family, sites[family["name"]], taken,
                                                                 tier1_ids, log)
        rejected += dropped
        for facts, how in chosen:
            structures.append(dict(facts, set="mcsa_" + family["name"], role="positive", chosen_by=how, tier=2))
    kinase_ids = [e["id"] for e in tier1["structures"] if e["set"] == "kinase"]
    labels = klifs_labels(kinase_ids + DFG_OUT_CANDIDATES)
    chosen, dropped = choose_dfg_out(taken, labels, log)
    rejected += dropped
    for facts, how in chosen:
        structures.append(dict(facts, set="kinase_dfg_out", role="positive", chosen_by=how, tier=2))
    used_cath = {name for e in tier1["structures"] if e["set"] == "decoy" for name in e["cath"]}
    for facts, how in choose_decoys(taken, used_cath, TOTAL - len(structures), log):
        structures.append(dict(facts, set="decoy_t2", role="decoy", chosen_by=how, tier=2))
    return structures, rejected, labels, queries


# ── files ────────────────────────────────────────────────────────────────────────────────────

def path_of(entry):
    return os.path.join(DATA_DIR, entry["set"], entry["id"] + ".cif")


def fetch_one(entry):
    """Makes sure the structure file of `entry` is in the Tier 2 folder: copied from Tier 1 when
    it is there, downloaded otherwise."""
    path = path_of(entry)
    fresh = False
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tier1_path = os.path.join(fb.DATA_DIR, entry["set"], entry["id"] + ".cif")
        if entry.get("tier") == 1 and os.path.exists(tier1_path):
            shutil.copyfile(tier1_path, path + ".part")
        else:
            import gzip
            text = gzip.decompress(fb.http(fb.DOWNLOAD_URL.format(id=entry["id"])))
            if b"_atom_site." not in text:
                raise RuntimeError(f"{entry['id']}: no atom records in the download")
            with open(path + ".part", "wb") as handle:
                handle.write(text)
            fresh = True
        os.replace(path + ".part", path)
    with open(path, "rb") as handle:
        data = handle.read()
    modelled = len(fb.residues_of(fb.atom_rows(path)))
    return entry, hashlib.sha256(data).hexdigest(), len(data), modelled, fresh


def download(structures, log, jobs):
    import concurrent.futures
    done, failed = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(fetch_one, entry): entry for entry in structures}
        for count, future in enumerate(concurrent.futures.as_completed(futures), 1):
            entry = futures[future]
            try:
                done.append(future.result())
            except Exception as err:  # noqa: BLE001 - every failure is reported, none hidden
                failed.append((entry, str(err)))
            if count % 100 == 0 or count == len(futures):
                log(f"  {count}/{len(futures)} structure files on disk")
    return done, failed


def check_residues(structure, selectors, expect, path):
    residues = fb.residues_of(fb.atom_rows(path))
    problems = []
    for selector, name in zip(selectors, expect):
        chain, number = selector.split(":")
        found = residues.get((chain, number))
        if found != name:
            problems.append(f"{structure} {selector} is {found}, not {name}")
    return problems


SOURCE_URL = "https://github.com/steineggerlab/{name}/archive/{commit}.tar.gz"
SOURCE_DIR = os.path.join(HERE, "tmp", "src")


def fetch_sources(log):
    """The source of the exact Folddisco and Foldseek commits in bench/bin/, unpacked under
    bench/tmp/src/<name>/ (not tracked). Only run_folddisco_comparison.py's line counts use it."""
    import io
    import subprocess
    import tarfile
    for name in ("folddisco", "foldseek"):
        binary = os.path.join(HERE, "bin", name, "bin", name)
        commit = subprocess.run([binary, "version"], capture_output=True, text=True, timeout=30).stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            log(f"{name}: version `{commit}` is not a commit id; source not fetched")
            continue
        target = os.path.join(SOURCE_DIR, name)
        if os.path.isdir(target) and any(commit in entry for entry in os.listdir(target)):
            log(f"{name}: source of {commit} is already there")
            continue
        data = fb.http(SOURCE_URL.format(name=name, commit=commit))
        shutil.rmtree(target, ignore_errors=True)
        os.makedirs(target)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            archive.extractall(target, filter="data")
        log(f"{name}: {len(data):,} bytes of source for {commit}, sha256 {hashlib.sha256(data).hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--sources", action="store_true",
                        help="only fetch the Folddisco and Foldseek source into bench/tmp/src/")
    parser.add_argument("--resolve", action="store_true",
                        help="choose the Tier 2 structures again, replacing mcsa_manifest.json")
    parser.add_argument("--jobs", type=int, default=8, help="concurrent downloads (default 8)")
    parser.add_argument("--reuse-resolved", action="store_true",
                        help="with --resolve: take the choice the last --resolve run made (kept in "
                             "bench/tmp/) instead of searching again")
    parser.add_argument("--strict", action="store_true",
                        help="fail when a file's SHA-256 differs from the manifest's")
    args = parser.parse_args()

    def log(message):
        print(message, flush=True)

    if args.sources:
        fetch_sources(log)
        return
    started = time.time()
    with open(TIER1_MANIFEST, "r", encoding="utf-8") as handle:
        tier1 = json.load(handle)
    if args.resolve and args.reuse_resolved and os.path.exists(RESOLVED):
        with open(RESOLVED, "r", encoding="utf-8") as handle:
            kept = json.load(handle)
        structures, rejected, labels = kept["structures"], kept["rejected"], kept["labels"]
        sites, queries = kept["sites"], kept["queries"]
        log(f"using the choice kept in {os.path.relpath(RESOLVED)}")
    elif args.resolve or not os.path.exists(MANIFEST):
        log("reading the twelve reference sites from M-CSA ...")
        sites = {family["name"]: mcsa_site(family) for family in FAMILIES}
        log("choosing structures from the RCSB search API and KLIFS ...")
        structures, rejected, labels, queries = resolve(tier1, sites, log)
        # Kept so that a failed check further down does not cost the search again.
        os.makedirs(os.path.dirname(RESOLVED), exist_ok=True)
        with open(RESOLVED, "w", encoding="utf-8") as handle:
            json.dump({"structures": structures, "rejected": rejected, "labels": labels,
                       "sites": sites, "queries": queries}, handle)
    else:
        with open(MANIFEST, "r", encoding="utf-8") as handle:
            old = json.load(handle)
        structures, rejected = old["structures"], old.get("rejected", [])
        sites = {f["name"]: f["mcsa"] for f in old["families"]}
        queries = {f["name"]: f["reference"] for f in old["families"]}
        labels = old["kinase_states"]["labels"]
        log(f"using the {len(structures)} structures pinned in {os.path.relpath(MANIFEST)}")

    done, failed = download(structures, log, args.jobs)
    for entry, why in failed:
        log(f"FAILED {entry['id']}: {why}")
    if failed:
        raise SystemExit(f"{len(failed)} downloads failed; run again to retry them")

    changed = []
    for entry, digest, size, modelled, _ in done:
        if entry.get("sha256") and entry["sha256"] != digest:
            changed.append(entry["id"])
        entry.update({"path": os.path.relpath(path_of(entry), HERE), "sha256": digest,
                      "bytes": size, "modelled_residues": modelled,
                      "families": families_of(entry)})
        label = labels.get(entry["id"])
        if label is not None:
            entry["dfg"] = label["dfg"]
            entry["klifs_kinase"] = label["kinase"]
    if changed:
        note = f"{len(changed)} files differ from a manifest's SHA-256: {' '.join(sorted(changed))}"
        if args.strict:
            raise SystemExit(note)
        log("warning: " + note)

    by_id = {entry["id"]: entry for entry in structures}
    problems = []
    families = []
    for family in FAMILIES:
        site = sites[family["name"]]
        selectors = [f"{r['chain']}:{r['number']}" for r in site["residues"]]
        query = queries[family["name"]]
        reference = by_id.get(query)
        if reference is None:
            problems.append(f"{family['name']}: query structure {query} is not in the corpus")
        else:
            problems += check_residues(query, selectors, [r["name"] for r in site["residues"]],
                                       path_of(reference))
        members = sorted(e["id"] for e in structures if family["name"] in e["families"])
        families.append({
            "name": family["name"], "title": family["title"], "mcsa_id": family["mcsa_id"],
            "mcsa": site, "reference": query, "mcsa_reference": family["reference"],
            "reference_note": family["query_from"]["why"] if query != family["reference"] else None,
            "query": ",".join(selectors),
            "residues_kept": family["kept"], "pfam": family["pfam"], "ec_searched": family["ec"],
            "neutral_families": family.get("neutral", []),
            "members": members,
            "members_tier1": sorted(i for i in members if by_id[i]["tier"] == 1),
        })
    for query in DFG_QUERIES:
        entry = by_id.get(query["structure"])
        if entry is None:
            problems.append(f"{query['name']}: {query['structure']} is not in the corpus")
        else:
            problems += check_residues(query["structure"], query["residues"].split(","), query["expect"],
                                       path_of(entry))
    holder = by_id.get(POCKET_HOLDOUT["structure"])
    if holder is None or not any(r.get("group_PDB") == "HETATM" and r.get("label_comp_id") == POCKET_HOLDOUT["ligand"]
                                 for r in fb.atom_rows(path_of(holder))):
        problems.append(f"{POCKET_HOLDOUT['structure']} has no {POCKET_HOLDOUT['ligand']} ligand")
    for problem in problems:
        log("PROBLEM " + problem)
    if problems:
        raise SystemExit("a query structure does not hold what the query names")

    relabelled = [e["id"] for e in structures if e["tier"] == 1 and e["role"] == "decoy" and e["families"]]
    order = ["serine_pa", "serine_sb", "hydrolase_sc", "zinc_finger", "kinase", "decoy"]
    order += ["mcsa_" + f["name"] for f in FAMILIES] + ["kinase_dfg_out", "decoy_t2"]
    structures.sort(key=lambda e: (order.index(e["set"]), e["id"]))
    counts = {}
    for entry in structures:
        counts[entry["set"]] = counts.get(entry["set"], 0) + 1
    states = {"in": [], "out": [], "other": []}
    for entry in structures:
        if entry["set"] in ("kinase", "kinase_dfg_out"):
            states[entry.get("dfg") if entry.get("dfg") in ("in", "out") else "other"].append(entry["id"])
    manifest = {
        "about": "Tier 2 corpus for the Folddisco / Foldseek comparison; written by bench/fetch_tier2.py",
        "sources": {"structures and Pfam/CATH/EC": "RCSB PDB", "catalytic sites": "M-CSA",
                    "kinase conformations": "KLIFS"},
        "released_by": fb.RELEASED_BY,
        "tiers": {"1": sum(1 for e in structures if e["tier"] == 1), "2": len(structures)},
        "sets": counts,
        "member_rule": {"pfam": "a structure is a member of a family when it carries the family's Pfam accession",
                        "search": {"max_resolution": MAX_RESOLUTION, "mutations": 0,
                                   "ec": "under the family's EC class",
                                   "sequence_identity_clusters": [50, 70, 95],
                                   "members_per_family": MEMBERS_PER_FAMILY}},
        "families": families,
        "kinase_states": {"source": "KLIFS structures_pdb_list, field DFG; a structure has a state "
                                    "when every chain KLIFS lists agrees",
                          "dfg_in": states["in"], "dfg_out": states["out"], "unlabelled": states["other"],
                          "queries": DFG_QUERIES, "labels": labels},
        "pocket_holdout": POCKET_HOLDOUT,
        "tier1_decoys_that_are_family_members": relabelled,
        "decoy_rule_added": {"excluded_cath": family_cath(), "excluded_pfam": family_pfam(),
                             "excluded_ec": EXTRA_EXCLUDED_EC, "excluded_words": EXTRA_EXCLUDED_WORDS.pattern},
        "total_structures": len(structures),
        "structures": structures,
        "rejected": rejected,
    }
    with open(MANIFEST + ".part", "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1, sort_keys=False)
        handle.write("\n")
    os.replace(MANIFEST + ".part", MANIFEST)
    # Files of an earlier choice that this manifest no longer names would be indexed by nothing
    # and only confuse; they are removed.
    wanted = {os.path.abspath(path_of(entry)) for entry in structures}
    stray = []
    for folder, _, names in os.walk(DATA_DIR):
        for name in names:
            path = os.path.abspath(os.path.join(folder, name))
            if name.endswith(".cif") and path not in wanted:
                os.remove(path)
                stray.append(os.path.relpath(path, DATA_DIR))
    if stray:
        log(f"removed {len(stray)} files the manifest does not name: {' '.join(sorted(stray))}")
    fresh = sum(1 for item in done if item[4])
    log(f"{len(structures)} structures ({', '.join(f'{k} {v}' for k, v in counts.items())}); "
        f"{fresh} downloaded now; kinases: {len(states['in'])} DFG-in, {len(states['out'])} DFG-out, "
        f"{len(states['other'])} without a state; Tier 1 decoys that are family members: {relabelled}; "
        f"manifest written to {os.path.relpath(MANIFEST)} in {time.time() - started:.1f} s")
    for family in families:
        log(f"  {family['name']}: {len(family['members'])} members, query {family['reference']} {family['query']}")


if __name__ == "__main__":
    main()
