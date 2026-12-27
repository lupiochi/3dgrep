#!/usr/bin/env python3
"""Checks what the seed limit does to a large pocket query on the human proteome index.

The query is the 28-residue imatinib pocket of 1IEP (`--ligand STI`). With `--group` its triangles
bring far more seeds than the limit of 4,000,000 allows. Up to Milestone 10 the search spent the
limit on the first structures of the index and stopped; it now leaves out the most common query
triangles and looks at every structure with the rare ones.

Runs the query with the binary under test and, when `bench/bin/3dgrep_m10` exists, with the binary
as it was at the end of Milestone 10:

  exact   `--ligand STI`           never reaches the limit: the two binaries must agree hit for hit
  group   `--ligand STI --group`   reaches it: proteins hit, kinases, and the kinases imatinib binds

Needs what `bench/run_human_proteome_bench.py` built (the two indexes, the pLDDT table, the UniProt
annotations). Makes no network request. Prints a summary and writes `bench/group_seeding.json`.

  python3 -I bench/check_group_seeding.py
"""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


H = sibling("run_human_proteome_bench")
C = H.C
BEFORE = os.path.join(HERE, "bin", "3dgrep_m10")
OUT = os.path.join(HERE, "group_seeding.json")
ARMS = [("exact", "3dgrep", []), ("group", "3dgrep_groups", ["--group"])]


def run_arm(binary, index, structure, extra, proteome, kinases, genes):
    result = C.grep3d_query(H.INDEX[index], structure, ligand="STI", extra=extra, binary=binary)
    if "error" in result:
        return {"error": result["error"], "command": result["command"]}, None
    matches, other = H.annotate(result, proteome)
    cell = H.kinase_summary(matches, proteome, kinases, genes)
    cell.update({"command": result["command"], "truncated": result["truncated"], "wall_s": result["wall_s"],
                 "search_ms": result["elapsed_ms"], "peak_rss": result["peak_rss"], "unreviewed_matches": other})
    # What the search itself reported, read again from a plain run of the same command.
    return cell, result["matches"]


def main():
    proteome = H.Proteome()
    structure = H.tier2_corpus().path["1IEP"]
    kinases = {acc for acc in proteome.known if H.is_kinase(proteome.rows[acc])}
    genes = {proteome.rows[acc]["Gene Names (primary)"]: acc for acc in proteome.known}
    binaries = [("after", C.GREP3D)] + ([("before", BEFORE)] if os.path.exists(BEFORE) else [])
    out = {"query": "1IEP --ligand STI", "kinases_modelled": len(kinases), "targets": H.IMATINIB_TARGETS, "arms": {}}
    raw = {}
    for key, index, extra in ARMS:
        for when, binary in binaries:
            cell, matches = run_arm(binary, index, structure, extra, proteome, kinases, genes)
            out["arms"][f"{key}_{when}"] = cell
            raw[(key, when)] = matches
            if "error" in cell:
                print(f"{key:6s} {when:6s} ERROR {cell['error']}")
                continue
            found = [gene for gene, hit in cell["targets"].items() if hit]
            print(f"{key:6s} {when:6s} proteins {cell['proteins']:5d}  kinases {cell['kinases']:4d}  "
                  f"before first non-kinase {cell['kinases_before_first_other']:4d}  targets {len(found)}/{len(H.IMATINIB_TARGETS)}  "
                  f"truncated {str(cell['truncated']):5s}  {cell['wall_s']:6.1f} s  {cell['peak_rss'] / 2**20:6.0f} MiB")
    if ("exact", "before") in raw and raw[("exact", "before")] is not None and raw[("exact", "after")] is not None:
        same = raw[("exact", "before")] == raw[("exact", "after")]
        out["exact_identical"] = same
        print(f"exact search, before and after: {'identical, hit for hit' if same else 'DIFFERENT'} "
              f"({len(raw[('exact', 'after')])} hits)")
    group = out["arms"].get("group_after", {})
    if "targets" in group:
        for gene, hit in group["targets"].items():
            print(f"  {gene:7s} " + (f"rank {hit['rank']:4d}  RMSD {hit['rmsd']:.2f} Å  {hit['matched']} residues" if hit else "not found"))
        other = group.get("first_other")
        if other:
            print(f"  first non-kinase: {other['gene']} at rank {other['rank']} ({other['families'] or 'no family'})")
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=1)
    return 0 if out.get("exact_identical", True) else 1


if __name__ == "__main__":
    sys.exit(main())
