#!/usr/bin/env python3
"""Assemble the 3dgrep benchmark corpus from the RCSB PDB.

    python3 -I bench/fetch_benchmark.py            # download what bench/manifest.json pins
    python3 -I bench/fetch_benchmark.py --resolve  # choose the structures again, then download

Two files come out of it:

    bench/manifest.json                    which structures, why, and their SHA-256 (tracked)
    bench/data/structures/<set>/<ID>.cif   the coordinates (ignored by git)

The corpus has six sets. Three are positives for one query each, one is a control, one is
background:

    serine_pa     PA clan serine proteases (trypsin fold)        positives of the triad query
    serine_sb     SB clan serine proteases (subtilisin fold)     positives of the triad query
    hydrolase_sc  alpha/beta-hydrolases (lipases, esterases)     mirror-handed triad: control
    zinc_finger   Cys2His2 zinc fingers                          positives of the finger queries
    kinase        protein kinase domains                         positives of the pocket queries
    decoy         one structure per unrelated CATH superfamily   background

Membership is decided by annotation that does not come from 3dgrep: a structure belongs to a
set when the PDB's CATH superfamily or Pfam family for one of its chains says so. Hand-picked
ids are checked the same way and dropped when the annotation disagrees.

Only the Python standard library is used. This script is the only place the benchmark talks
to the network; the 3dgrep binary itself has no network capability at all.
"""

import argparse
import concurrent.futures
import gzip
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

SEARCH_URL = "https://search.rcsb.org/rcsbsearch/v2/query"
GRAPHQL_URL = "https://data.rcsb.org/graphql"
DOWNLOAD_URL = "https://files.rcsb.org/download/{id}.cif.gz"
USER_AGENT = "3dgrep-bench/1.0 (python-urllib)"

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(HERE, "manifest.json")
DATA_DIR = os.path.join(HERE, "data", "structures")

# Entries released after this day are never chosen, so `--resolve` asks the same question of
# the archive next year as it does today.
RELEASED_BY = "2023-12-31"

# ── what each set is ─────────────────────────────────────────────────────────────────────────
#
# `required` ids must be in the set (the run stops if the archive's annotation disagrees).
# `curated` ids are taken next, in order, when they pass the same check. `fill` is the search
# that tops the set up to `target`.

SETS = [
    {
        "name": "serine_pa",
        "title": "PA clan serine proteases (trypsin/chymotrypsin/elastase fold)",
        "role": "positive",
        "target": 13,
        "cath": ["2.40.10.10"],
        "pfam": ["PF00089"],
        "max_resolution": 2.8,
        "required": ["1SGT", "4CHA", "3EST", "2PTN"],
        "curated": ["1TON", "1HNE", "3RP2", "1PPB", "2ALP", "3SGB", "1ARB", "1HCG", "1TRN",
                    "5PTP", "1ELT", "1AZZ", "2SGA", "1A0L", "1FUJ", "1KLT", "1BRU"],
        "fill": {"pfam": ["PF00089"], "identity": 50, "max_resolution": 2.2},
    },
    {
        "name": "serine_sb",
        "title": "SB clan serine proteases (subtilisin/thermitase/proteinase K fold)",
        "role": "positive",
        "target": 12,
        "cath": ["3.40.50.200"],
        "pfam": ["PF00082"],
        "max_resolution": 2.8,
        "required": ["1CSE", "1SBT", "1THM", "1GCI", "2PRK"],
        "curated": ["1SCA", "1ST3", "1BH6", "1MEE", "1SVN", "1IC6", "2TEC", "1R6V", "1DBI",
                    "1WSD", "2SIC", "1SUP", "1S01", "1YJA"],
        "fill": {"pfam": ["PF00082"], "identity": 50, "max_resolution": 2.2},
    },
    {
        "name": "hydrolase_sc",
        "title": "SC clan alpha/beta-hydrolases (lipases, esterases, cutinases)",
        "role": "control",
        "target": 8,
        "cath": ["3.40.50.1820"],
        "pfam": ["PF00561", "PF01083", "PF01764", "PF00151", "PF00135", "PF07859", "PF12697"],
        "max_resolution": 2.8,
        "required": [],
        "curated": ["1TCA", "3TGL", "1CEX", "1THG", "1LPB", "1CRL", "1EA5", "1TAH", "1EX9",
                    "1I6W", "1JU3", "4TGL"],
        "fill": {"pfam": ["PF00561", "PF01083", "PF01764"], "identity": 50, "max_resolution": 2.2},
    },
    {
        "name": "zinc_finger",
        "title": "Cys2His2 zinc fingers",
        "role": "positive",
        "target": 25,
        "cath": ["3.30.160.60"],
        "pfam": ["PF00096"],
        "max_resolution": 3.0,
        "required": ["1G2F", "1AAY", "1ZAA", "1P47", "1UBD"],
        "curated": ["2GLI", "1TF6", "1MEY", "2DRP", "1LLM", "1F2I", "1JK1", "2I13", "2WBS",
                    "2PRT", "4R2A", "3UK3", "5KKQ", "4M9E", "5V3G", "4X9J", "1A1F", "1G2D"],
        "fill": {"pfam": ["PF00096"], "identity": 50, "max_resolution": 2.8},
    },
    {
        "name": "kinase",
        "title": "Protein kinase domains",
        "role": "positive",
        "target": 20,
        "cath": ["1.10.510.10"],
        "pfam": ["PF00069", "PF07714"],
        "max_resolution": 2.8,
        "required": ["1IEP", "1ATP", "2HYY", "2SRC", "1M17", "3PP0"],
        "curated": ["1QMZ", "1HCK", "1XKK", "1ERK", "1P38", "1IR3", "1FGK", "2GQG", "1OPJ",
                    "3CS9", "1UWH", "4ASD", "1JNK", "1CSN", "1A06", "3LCK", "1FIN", "2PHK"],
        "fill": {"pfam": ["PF00069", "PF07714"], "identity": 50, "max_resolution": 2.2,
                 "organism": "Homo sapiens"},
    },
]

DECOYS = {
    "name": "decoy",
    "title": "Background: one structure per CATH homologous superfamily, none of them a "
             "serine protease, alpha/beta-hydrolase, zinc finger or protein kinase",
    "role": "decoy",
    "target": 178,
    "max_resolution": 2.2,
    "min_residues": 100,
    "max_residues": 600,
    # Candidates are drawn from this many evenly spaced pages of the search result (which is
    # ordered by release date), so the sample spans five decades of deposits.
    "pages": 56,
    "rows": 25,
    # Chains at most this identical to one another may both be candidates.
    "identity": 30,
}

# CATH superfamilies no decoy may have: the positives' and the control's own folds.
EXCLUDED_CATH = ["2.40.10.10", "3.40.50.200", "3.40.50.1820", "3.30.160.60", "1.10.510.10",
                 "3.30.200.20"]
# Pfam families no decoy may have.
EXCLUDED_PFAM = ["PF00089", "PF00082", "PF00096", "PF00069", "PF07714", "PF00561", "PF01083",
                 "PF01764", "PF00151", "PF00135", "PF07859", "PF12697", "PF13365", "PF00326"]
# EC classes no decoy may have: every peptidase (3.4), every carboxylic-ester hydrolase (3.1.1,
# where the other Ser-His-Asp enzymes live) and the protein kinases, old numbers included.
EXCLUDED_EC = ["3.4", "3.1.1", "2.7.10", "2.7.11", "2.7.12", "2.7.1.37", "2.7.1.112"]
EXCLUDED_WORDS = re.compile(
    r"KINASE|ZINC[ -]?FINGER|SERINE[ -]PROTE|PROTEASE|PROTEINASE|PEPTIDASE|SUBTILISIN|TRYPSIN|"
    r"ELASTASE|THROMBIN|LIPASE|ESTERASE|CUTINASE", re.I)

# The queries the runner asks, with the residues each needs to find in its structure file.
QUERIES = [
    {"name": "serine_triad", "structure": "1SGT", "residues": "A:57,A:102,A:195",
     "expect": ["HIS", "ASP", "SER"], "positives": ["serine_pa", "serine_sb"],
     "control": ["hydrolase_sc"]},
    {"name": "zinc_finger_4", "structure": "1G2F", "residues": "F:207,F:212,F:225,F:229",
     "expect": ["CYS", "CYS", "HIS", "HIS"], "positives": ["zinc_finger"], "control": []},
    {"name": "zinc_finger_3", "structure": "1G2F", "residues": "F:207,F:225,F:229",
     "expect": ["CYS", "HIS", "HIS"], "positives": ["zinc_finger"], "control": []},
    {"name": "kinase_imatinib", "structure": "1IEP", "ligand": "STI",
     "positives": ["kinase"], "control": []},
    {"name": "kinase_atp", "structure": "1ATP", "ligand": "ATP",
     "positives": ["kinase"], "control": []},
]


# ── talking to the archive ───────────────────────────────────────────────────────────────────

def http(url, body=None, tries=4):
    """GET `url`, or POST `body` as JSON. Returns the response bytes."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=90) as response:
                return response.read()
        except urllib.error.HTTPError as err:
            if err.code in (400, 404):
                raise
            last = err
        except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
            last = err
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{url}: {last}")


def term(attribute, operator, value, negation=False):
    return {"type": "terminal", "service": "text",
            "parameters": {"attribute": attribute, "operator": operator, "value": value,
                           "negation": negation}}


def both(nodes):
    return {"type": "group", "logical_operator": "and", "nodes": nodes}


def either(nodes):
    return {"type": "group", "logical_operator": "or", "nodes": nodes}


def pfam_is(accession):
    return both([term("rcsb_polymer_entity_annotation.annotation_id", "exact_match", accession),
                 term("rcsb_polymer_entity_annotation.type", "exact_match", "Pfam")])


def search(nodes, start, rows, identity):
    """One page of polymer entities matching all of `nodes`: the best-resolved member of each
    sequence cluster at `identity` percent, oldest release first. Returns (entity ids, number of
    clusters)."""
    body = {
        "query": both(nodes),
        "return_type": "polymer_entity",
        "request_options": {
            "paginate": {"start": start, "rows": rows},
            "group_by": {
                "aggregation_method": "sequence_identity",
                "similarity_cutoff": identity,
                "ranking_criteria_type": {"sort_by": "rcsb_entry_info.resolution_combined",
                                          "direction": "asc"},
            },
            "group_by_return_type": "representatives",
            "sort": [{"sort_by": "rcsb_accession_info.initial_release_date", "direction": "asc"}],
            "results_content_type": ["experimental"],
        },
    }
    raw = http(SEARCH_URL, body)
    if not raw:
        return [], 0
    answer = json.loads(raw)
    ids = [row["identifier"] for row in answer.get("result_set", [])]
    return ids, answer.get("group_by_count", answer.get("total_count", len(ids)))


def crystal_nodes(max_resolution):
    return [
        term("exptl.method", "exact_match", "X-RAY DIFFRACTION"),
        term("rcsb_entry_info.resolution_combined", "less_or_equal", max_resolution),
        term("rcsb_accession_info.initial_release_date", "less_or_equal", RELEASED_BY),
    ]


ENTRY_FIELDS = """
  rcsb_id
  struct { title }
  struct_keywords { pdbx_keywords }
  exptl { method }
  rcsb_entry_info { resolution_combined deposited_polymer_monomer_count
                    polymer_entity_count_protein selected_polymer_entity_types }
  rcsb_accession_info { initial_release_date }
  polymer_entities {
    rcsb_polymer_entity { pdbx_ec }
    entity_poly { rcsb_entity_polymer_type rcsb_sample_sequence_length }
    rcsb_polymer_entity_annotation { annotation_id type }
    polymer_entity_instances {
      rcsb_polymer_instance_annotation { type annotation_id }
    }
  }
"""


def describe(ids):
    """What the archive says about each entry of `ids`: {id: facts}."""
    out = {}
    ids = sorted(set(ids))
    for at in range(0, len(ids), 60):
        chunk = ids[at:at + 60]
        listed = ",".join(json.dumps(i) for i in chunk)
        raw = http(GRAPHQL_URL, {"query": "{ entries(entry_ids: [%s]) { %s } }" % (listed, ENTRY_FIELDS)})
        for entry in (json.loads(raw).get("data") or {}).get("entries") or []:
            out[entry["rcsb_id"]] = facts_of(entry)
    return out


def facts_of(entry):
    info = entry.get("rcsb_entry_info") or {}
    resolution = (info.get("resolution_combined") or [None])[0]
    cath, pfam, ec = set(), set(), set()
    for entity in entry.get("polymer_entities") or []:
        for number in ((entity.get("rcsb_polymer_entity") or {}).get("pdbx_ec") or "").split(","):
            if number.strip():
                ec.add(number.strip())
        for note in entity.get("rcsb_polymer_entity_annotation") or []:
            if note.get("type") == "Pfam":
                pfam.add(note["annotation_id"])
        for instance in entity.get("polymer_entity_instances") or []:
            for note in instance.get("rcsb_polymer_instance_annotation") or []:
                if note.get("type") == "CATH" and note.get("annotation_id"):
                    cath.add(note["annotation_id"])
    return {
        "id": entry["rcsb_id"],
        "title": ((entry.get("struct") or {}).get("title") or "").strip(),
        "keywords": ((entry.get("struct_keywords") or {}).get("pdbx_keywords") or "").strip(),
        "method": ", ".join(m.get("method", "") for m in entry.get("exptl") or []),
        "resolution": resolution,
        "residues": info.get("deposited_polymer_monomer_count"),
        "protein_entities": info.get("polymer_entity_count_protein"),
        "polymer_types": info.get("selected_polymer_entity_types"),
        "released": ((entry.get("rcsb_accession_info") or {}).get("initial_release_date") or "")[:10],
        "cath": sorted(cath),
        "pfam": sorted(pfam),
        "ec": sorted(ec),
    }


# ── choosing ─────────────────────────────────────────────────────────────────────────────────

def marks_of(facts):
    """The names of the sets whose family annotation `facts` carries."""
    found = []
    for spec in SETS:
        if set(spec["cath"]) & set(facts["cath"]) or set(spec["pfam"]) & set(facts["pfam"]):
            found.append(spec["name"])
    return found


def why_not_member(spec, facts):
    """Why an entry cannot stand in set `spec`, or None when it can."""
    if facts is None:
        return "not in the archive"
    if "X-RAY" not in facts["method"].upper():
        return f"not a crystal structure ({facts['method']})"
    marks = marks_of(facts)
    if spec["name"] not in marks:
        return f"no {'/'.join(spec['cath'] + spec['pfam'])} annotation (CATH {facts['cath']}, Pfam {facts['pfam']})"
    others = [m for m in marks if m != spec["name"]]
    if others:
        return f"also annotated as {', '.join(others)}"
    if facts["resolution"] is None or facts["resolution"] > spec["max_resolution"]:
        return f"resolution {facts['resolution']} Å is past {spec['max_resolution']} Å"
    return None


def why_not_decoy(facts):
    if facts is None:
        return "not in the archive"
    if not facts["cath"]:
        return "no CATH annotation"
    if set(facts["cath"]) & set(EXCLUDED_CATH):
        return "has an excluded CATH superfamily"
    if set(facts["pfam"]) & set(EXCLUDED_PFAM):
        return "has an excluded Pfam family"
    for number in facts["ec"]:
        for prefix in EXCLUDED_EC:
            if number == prefix or number.startswith(prefix + "."):
                return f"EC {number} is excluded"
    if EXCLUDED_WORDS.search(facts["title"] + " " + facts["keywords"]):
        return "title or keywords name an excluded family"
    if marks_of(facts):
        return "annotated as one of the positive sets"
    return None


def choose_set(spec, taken, log):
    chosen, rejected = [], []
    hand = spec["required"] + [i for i in spec["curated"] if i not in spec["required"]]
    known = describe(hand)
    for pdb_id in hand:
        if len(chosen) >= spec["target"]:
            break
        reason = "already in another set" if pdb_id in taken else why_not_member(spec, known.get(pdb_id))
        if reason is None:
            chosen.append((known[pdb_id], "required" if pdb_id in spec["required"] else "curated"))
            taken.add(pdb_id)
        elif pdb_id in spec["required"]:
            raise SystemExit(f"{pdb_id} must be in {spec['name']} but: {reason}")
        else:
            rejected.append({"id": pdb_id, "set": spec["name"], "why": reason})
    start = 0
    fill = spec["fill"]
    while len(chosen) < spec["target"] and start < 400:
        nodes = crystal_nodes(fill["max_resolution"])
        nodes.append(either([pfam_is(p) for p in fill["pfam"]]))
        nodes.append(term("entity_poly.rcsb_mutation_count", "equals", 0))
        if "organism" in fill:
            nodes.append(term("rcsb_entity_source_organism.ncbi_scientific_name", "exact_match", fill["organism"]))
        entities, _ = search(nodes, start, 40, fill["identity"])
        if not entities:
            break
        start += 40
        ids = []
        for entity in entities:
            pdb_id = entity.split("_")[0]
            if pdb_id not in ids:
                ids.append(pdb_id)
        known = describe(ids)
        for pdb_id in ids:
            if len(chosen) >= spec["target"]:
                break
            if pdb_id in taken:
                continue
            if why_not_member(spec, known.get(pdb_id)) is None:
                chosen.append((known[pdb_id], "search"))
                taken.add(pdb_id)
    log(f"{spec['name']}: {len(chosen)} of {spec['target']} "
        f"({sum(1 for _, how in chosen if how != 'search')} hand-picked, {len(rejected)} hand-picked ids dropped)")
    return chosen, rejected


def choose_decoys(taken, log):
    spec = DECOYS
    nodes = crystal_nodes(spec["max_resolution"])
    nodes += [
        term("rcsb_entry_info.deposited_polymer_monomer_count", "range",
             {"from": spec["min_residues"], "to": spec["max_residues"],
              "include_lower": True, "include_upper": True}),
        term("rcsb_entry_info.selected_polymer_entity_types", "exact_match", "Protein (only)"),
        term("rcsb_entry_info.polymer_entity_count_protein", "equals", 1),
    ]
    # The families under test are filtered out by the query itself; the CATH check on each
    # candidate below catches the members the Pfam and EC annotation misses.
    for accession in EXCLUDED_PFAM:
        nodes.append(both([term("rcsb_polymer_entity_annotation.annotation_id", "exact_match", accession, True)]))
    for number in EXCLUDED_EC:
        nodes.append(term("rcsb_polymer_entity.rcsb_ec_lineage.id", "exact_match", number, True))
    _, clusters = search(nodes, 0, 1, spec["identity"])
    if clusters == 0:
        raise SystemExit("the decoy search returned nothing")
    step = max(1, clusters // spec["pages"])
    candidates = []
    for page in range(spec["pages"]):
        entities, _ = search(nodes, page * step, spec["rows"], spec["identity"])
        for entity in entities:
            pdb_id = entity.split("_")[0]
            if pdb_id not in candidates and pdb_id not in taken:
                candidates.append(pdb_id)
    log(f"decoy: {clusters} sequence clusters match; {len(candidates)} candidates from {spec['pages']} pages")
    known = describe(candidates)
    # A fixed shuffle: the order of the candidates' SHA-256, so neither the alphabet nor the
    # release date decides which member of a superfamily is kept.
    candidates.sort(key=lambda i: hashlib.sha256(i.encode()).hexdigest())
    chosen, used, reasons = [], set(), {}
    for pdb_id in candidates:
        if len(chosen) >= spec["target"]:
            break
        facts = known.get(pdb_id)
        reason = why_not_decoy(facts)
        if reason is None and used & set(facts["cath"]):
            reason = "its superfamily is already represented"
        if reason is None and not (spec["min_residues"] <= (facts["residues"] or 0) <= spec["max_residues"]):
            reason = "outside the size range"
        if reason is None and (facts["resolution"] is None or facts["resolution"] > spec["max_resolution"]):
            reason = "resolution"
        if reason is not None:
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        used |= set(facts["cath"])
        chosen.append((facts, "search"))
        taken.add(pdb_id)
    log(f"decoy: {len(chosen)} of {spec['target']} chosen, {len(used)} CATH superfamilies; "
        f"passed over: {json.dumps(reasons, sort_keys=True)}")
    return chosen


def resolve(log):
    taken = set()
    structures, rejected = [], []
    for spec in SETS:
        chosen, dropped = choose_set(spec, taken, log)
        rejected += dropped
        for facts, how in chosen:
            structures.append(dict(facts, set=spec["name"], role=spec["role"], chosen_by=how))
    for facts, how in choose_decoys(taken, log):
        structures.append(dict(facts, set="decoy", role="decoy", chosen_by=how))
    return structures, rejected


# ── reading a structure file ─────────────────────────────────────────────────────────────────

def atom_rows(path):
    """The rows of the `_atom_site` loop of an mmCIF file, as dicts of the columns needed."""
    wanted = {"group_PDB", "label_atom_id", "label_comp_id", "auth_asym_id", "auth_seq_id",
              "pdbx_PDB_ins_code", "pdbx_PDB_model_num", "label_alt_id"}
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
            row = {name: cells[i].strip("\"'") for i, name in enumerate(columns) if name in wanted}
            model = row.get("pdbx_PDB_model_num", "1")
            if first_model is None:
                first_model = model
            if model == first_model:
                rows.append(row)
    return rows


def residues_of(rows):
    """{(chain, number text): residue name} for the amino-acid residues that have a CA."""
    out = {}
    for row in rows:
        if row.get("group_PDB") == "ATOM" and row.get("label_atom_id") == "CA":
            ins = row.get("pdbx_PDB_ins_code", "?")
            number = row.get("auth_seq_id", "") + ("" if ins in ("?", ".") else ins)
            out.setdefault((row.get("auth_asym_id", ""), number), row.get("label_comp_id", ""))
    return out


def check_query(query, path):
    """Checks that `path` holds what `query` names. Returns a list of problems."""
    rows = atom_rows(path)
    if "ligand" in query:
        if not any(r.get("group_PDB") == "HETATM" and r.get("label_comp_id") == query["ligand"] for r in rows):
            return [f"{query['structure']} has no {query['ligand']} ligand"]
        return []
    residues = residues_of(rows)
    problems = []
    for selector, expect in zip(query["residues"].split(","), query["expect"]):
        chain, number = selector.split(":")
        found = residues.get((chain, number))
        if found != expect:
            problems.append(f"{query['structure']} {selector} is {found}, not {expect}")
    return problems


# ── downloading ──────────────────────────────────────────────────────────────────────────────

def path_of(entry):
    return os.path.join(DATA_DIR, entry["set"], entry["id"] + ".cif")


def fetch_one(entry):
    """Makes sure the structure file of `entry` is on disk. Returns (entry, sha256, bytes,
    protein residues modelled, whether it was downloaded now)."""
    path = path_of(entry)
    fresh = False
    if not os.path.exists(path):
        raw = http(DOWNLOAD_URL.format(id=entry["id"]))
        text = gzip.decompress(raw)
        if b"_atom_site." not in text:
            raise RuntimeError(f"{entry['id']}: no atom records in the download")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        partial = path + ".part"
        with open(partial, "wb") as handle:
            handle.write(text)
        os.replace(partial, path)
        fresh = True
    with open(path, "rb") as handle:
        data = handle.read()
    modelled = len(residues_of(atom_rows(path)))
    return entry, hashlib.sha256(data).hexdigest(), len(data), modelled, fresh


def download(structures, log, jobs):
    done, failed = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(fetch_one, entry): entry for entry in structures}
        for count, future in enumerate(concurrent.futures.as_completed(futures), 1):
            entry = futures[future]
            try:
                done.append(future.result())
            except Exception as err:  # noqa: BLE001 - every failure is reported, none hidden
                failed.append((entry, str(err)))
            if count % 50 == 0 or count == len(futures):
                log(f"  {count}/{len(futures)} structure files on disk")
    return done, failed


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--resolve", action="store_true",
                        help="choose the structures again from the RCSB search API, replacing manifest.json")
    parser.add_argument("--jobs", type=int, default=8, help="concurrent downloads (default 8)")
    parser.add_argument("--strict", action="store_true",
                        help="fail when a downloaded file's SHA-256 differs from the manifest's")
    args = parser.parse_args()

    def log(message):
        print(message, flush=True)

    started = time.time()
    if args.resolve or not os.path.exists(MANIFEST):
        log("choosing structures from the RCSB search API ...")
        structures, rejected = resolve(log)
        manifest = {"structures": structures, "rejected": rejected}
        pinned = False
    else:
        with open(MANIFEST, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        structures = manifest["structures"]
        rejected = manifest.get("rejected", [])
        pinned = True
        log(f"using the {len(structures)} structures pinned in {os.path.relpath(MANIFEST)}")

    done, failed = download(structures, log, args.jobs)
    for entry, why in failed:
        log(f"FAILED {entry['id']}: {why}")
    if failed:
        raise SystemExit(f"{len(failed)} downloads failed; run again to retry them")

    changed = []
    for entry, digest, size, modelled, _ in done:
        if pinned and entry.get("sha256") and entry["sha256"] != digest:
            changed.append(entry["id"])
        entry.update({"path": os.path.relpath(path_of(entry), HERE), "sha256": digest,
                      "bytes": size, "modelled_residues": modelled})
    if changed:
        note = f"{len(changed)} files differ from the manifest's SHA-256 (the archive re-issued them): {' '.join(sorted(changed))}"
        if args.strict:
            raise SystemExit(note)
        log("warning: " + note)

    by_id = {entry["id"]: entry for entry in structures}
    problems = []
    for query in QUERIES:
        entry = by_id.get(query["structure"])
        if entry is None:
            problems.append(f"query {query['name']}: {query['structure']} is not in the corpus")
        else:
            problems += check_query(query, path_of(entry))
    for problem in problems:
        log("PROBLEM " + problem)
    if problems:
        raise SystemExit("a query structure does not hold what the query names")

    order = {spec["name"]: at for at, spec in enumerate(SETS + [DECOYS])}
    structures.sort(key=lambda e: (order[e["set"]], e["id"]))
    counts = {}
    for entry in structures:
        counts[entry["set"]] = counts.get(entry["set"], 0) + 1
    manifest = {
        "about": "3dgrep benchmark corpus; written by bench/fetch_benchmark.py",
        "source": "RCSB PDB (search.rcsb.org, data.rcsb.org, files.rcsb.org)",
        "released_by": RELEASED_BY,
        "sets": [{"name": spec["name"], "title": spec["title"], "role": spec["role"],
                  "structures": counts.get(spec["name"], 0)} for spec in SETS + [DECOYS]],
        "decoy_rule": {
            "method": "X-RAY DIFFRACTION", "max_resolution": DECOYS["max_resolution"],
            "residues": [DECOYS["min_residues"], DECOYS["max_residues"]],
            "one_protein_entity": True, "sequence_identity_clusters": DECOYS["identity"],
            "one_per_cath_superfamily": True, "excluded_cath": EXCLUDED_CATH,
            "excluded_pfam": EXCLUDED_PFAM, "excluded_ec": EXCLUDED_EC,
            "excluded_words": EXCLUDED_WORDS.pattern,
        },
        "queries": QUERIES,
        "total_structures": len(structures),
        "structures": structures,
        "rejected": rejected,
    }
    with open(MANIFEST + ".part", "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1, sort_keys=False)
        handle.write("\n")
    os.replace(MANIFEST + ".part", MANIFEST)
    fresh = sum(1 for item in done if item[4])
    log(f"{len(structures)} structures ({', '.join(f'{k} {v}' for k, v in counts.items())}); "
        f"{fresh} downloaded now; manifest written to {os.path.relpath(MANIFEST)} "
        f"in {time.time() - started:.1f} s")


if __name__ == "__main__":
    main()
