"""Writes bench/HUMAN_PROTEOME.md from the results of bench/run_human_proteome_bench.py.

The tables come from `bench/human_results.json`; the summary at the top is written by hand and
kept when the report is written again. Standard library only; reads nothing but its arguments
and the existing report.
"""

import statistics

MIB = 1024.0 * 1024.0
GIB = 1024.0 * MIB
BEGIN = "<!-- hand:summary:begin (written by hand; human_report.py keeps this block) -->"
END = "<!-- hand:summary:end -->"


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(" --- " for _ in header) + "|"]
    out += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return out


def kept(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        text = ""
    start, stop = text.find(BEGIN), text.find(END)
    if start < 0 or stop < start:
        return BEGIN + "\n\n_Not written yet._\n\n" + END
    return text[start:stop + len(END)]


def power_text(power):
    text = f"drawing from {power['source']}"
    if power.get("charge") is not None:
        text += f" ({power['charge']} % charge)"
    if power.get("low_power_mode") is not None:
        text += ", Low Power Mode " + ("on" if power["low_power_mode"] else "off")
    return text


def num(value, digits=2):
    return "-" if value is None else f"{value:.{digits}f}"


def pct(part, whole):
    return "-" if not whole else f"{100.0 * part / whole:.1f} %"


def corpus_section(data):
    c, env = data["corpus"], data["environment"]
    archive, uniprot = c["archive"], c["uniprot"]
    counts = archive.get("counts") or {}
    lines = ["## 1. What was run", "",
             f"- date {env['date']}; {env['machine']}, {env['cpus']} logical CPUs, {env['memory_gib']} GiB of memory; "
             f"Python {env['python']}",
             f"- **3dgrep** {env['versions']['3dgrep']} (Blood, release build of this repository; {env['versions']['blood']})",
             f"- **Folddisco** `{env['versions']['folddisco']}` (official macOS universal binary, `bench/bin/folddisco/`)",
             f"- **Corpus**: `{archive.get('name')}` from the AlphaFold Protein Structure Database at EMBL-EBI "
             f"({(archive.get('bytes') or 0) / 1e9:.2f} GB, SHA-256 `{(archive.get('sha256') or '')[:16]}…`, fetched "
             f"{(archive.get('fetched_utc') or '')[:10]}), fetched and unpacked by `bench/fetch_human_proteome.py`, "
             "which records what it kept in `bench/human_proteome_manifest.json`. The archive has "
             f"{counts.get('members')} members: {counts.get('f1_cif_extracted')} first models in mmCIF "
             f"(`AF-<accession>-F1-model_v{archive.get('version')}.cif.gz`), which are the corpus; "
             f"{counts.get('fragment_cif_skipped')} further windows (`-F2`, `-F3`, ...) of the "
             f"{counts.get('fragmented_proteins')} proteins too long for one model, skipped; and the same "
             f"{counts.get('pdb_skipped')} models again in PDB format, skipped. For those "
             f"{counts.get('fragmented_proteins')} long proteins the corpus therefore holds the first 1,400 residues only.",
             f"- **{c['proteins']} proteins, {c['residues']:,} residues**, {c['bytes'] / GIB:.1f} GiB of mmCIF; median "
             f"length {c['median_length']}, longest {c['longest']}."
             + (f" {c['unread']} model files had no per-residue confidence loop and are not counted." if c["unread"] else ""),
             f"- **Annotations**: UniProtKB release {uniprot.get('uniprot_release')} ({uniprot.get('uniprot_release_date')}), "
             f"the {uniprot.get('rows')} reviewed human entries, fetched by `bench/fetch_human_uniprot.py`. "
             f"{c['reviewed']} of the modelled proteins are reviewed entries and can be judged; {c['unreviewed']} are not "
             f"(hits on them are counted but not ranked); {c['reviewed_without_model']} reviewed entries have no "
             "model in the archive and cannot be found by any search here.",
             f"- **Confidence**: {pct(c['residues_below_50'], c['residues'])} of all residues have pLDDT below 50 and "
             f"{pct(c['residues_below_70'], c['residues'])} below 70. The models keep pLDDT in two places, the "
             "`_ma_qa_metric_local` loop and the B-factor column of every atom (`_atom_site.B_iso_or_equiv`), which "
             f"3dgrep reads; on a sample of {c['plddt_check']['residues']:,} residues (every 400th protein) the two "
             f"differ on {c['plddt_check']['differing']}.", ""]
    return lines


def systems_section(data):
    s = data["systems"]
    proteins = s["proteins"]
    rows = []
    for row in s["rows"]:
        done = row["completed"] > 0
        last = row["runs"][-1]
        note = row.get("note") or ""
        if not done:
            note = last.get("stopped") or last.get("error") or "failed"
        elif last.get("runs"):
            note = f"{last['runs']} temporary runs of keys"
        elif row["tool"].startswith("3dgrep"):
            note = "all keys in memory"
        rows.append([row["label"], f"{row['wall_s']:.1f}" if done else "did not finish",
                     f"{row['peak_rss'] / GIB:.2f}", f"{row['bytes'] / MIB:.0f}" if done else "-",
                     f"{row['bytes'] / 1024.0 / proteins:.0f}" if done else "-",
                     f"{row['completed']} of {len(row['runs'])}", note])
    lines = ["## 2. Building the index", "",
             f"{proteins} proteins, {s['threads']} threads, {power_text(s['power'])}. Wall time is the median of the "
             "completed builds, peak memory the largest resident size of any of them (`wait4`, and sampled once a "
             "second by the runner, which stops a build that passes its memory limit).", ""]
    lines += table(["build", "wall s", "peak GiB", "index MiB", "KiB / protein", "builds", "note"], rows)
    lines.append("")
    main = next((r for r in s["rows"] if r["tool"] == "3dgrep"), None)
    if main and main["completed"]:
        last = main["runs"][-1]
        parts = last["parts"]
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep
        lines += [f"3dgrep's own account of the default build: `{last['summary'].replace(root, '')}`"
                  + (f"; {last['skipped']} files skipped" if last["skipped"] else "") + ".",
                  f"Wall times of the three default builds: {', '.join(f'{r['wall_s']:.1f}' for r in main['runs'])} s. "
                  f"Phases of the last: parse and hash {parts.get('hash_ms', 0) / 1000:.1f} s, encode shards "
                  f"{parts.get('shard_ms', 0) / 1000:.1f} s, write {parts.get('write_ms', 0) / 1000:.1f} s.", ""]
    if len(s.get("same_bytes", [])) == 1:
        lines += ["Every completed 3dgrep build without `--groups` (each memory limit, and the previous "
                  f"milestone's build where it finished) wrote the same bytes: SHA-256 `{s['same_bytes'][0][:16]}…`.", ""]
    elif s.get("same_bytes"):
        lines += ["**The 3dgrep builds did not all write the same bytes**: " + ", ".join(f"`{h[:16]}…`" for h in s["same_bytes"]) + ".", ""]
    return lines


def latency_section(data):
    l = data["latency"]
    rows = []
    for row in l["rows"]:
        if "error" in row:
            rows.append([row["label"], row["error"], "-", "-", "-", "-", "-", "-"])
            continue
        p, inner = row["process_ms"], row.get("search_ms")
        rows.append([row["label"], f"{p['p50']:.1f}", f"{p['p95']:.1f}", f"{p['max']:.1f}",
                     f"{inner['p50']:.1f}" if inner else "-", f"{inner['p95']:.1f}" if inner else "-",
                     f"{statistics.median(row['first_run_ms']):.0f}", f"{row['peak_rss'] / MIB:.0f}"])
    lines = ["## 3. Query latency", "",
             f"The 12 M-CSA catalytic-site queries against the whole proteome, {l['threads']} threads, "
             f"{power_text(l['power'])}. Each query is run once and then {l['warm']} more times; a query's time is the "
             "median of those warm runs, and the table gives the median (p50), the 95th percentile and the largest "
             "over the 12 queries. *Process* is the wall time of the whole command, start to exit; *search* is "
             "3dgrep's own timer around the search, without process start, argument parsing, reading the query "
             "structure or printing (Folddisco prints no such figure). *First run* is the median over the queries "
             "of the run that came first.", ""]
    lines += table(["tool", "process p50 ms", "p95 ms", "max ms", "search p50 ms", "search p95 ms", "first run ms", "peak MiB"], rows)
    names = l["queries"]
    detail = []
    for i, name in enumerate(names):
        cells = [name]
        for row in l["rows"]:
            if "error" in row:
                cells.append("-")
            else:
                cells.append(f"{row['per_query_ms'][i]:.0f} ({row['hits'][i]})")
        detail.append(cells)
    lines += ["", "Per query: process ms (matches printed).", ""]
    lines += table(["query"] + [row["tool"] for row in l["rows"]], detail)
    lines.append("")
    return lines


def dash(value):
    return "-" if value is None else value


def target_text(hit):
    if not hit:
        return "not found"
    return f"{hit['rank']} ({num(hit.get('rmsd'))} Å, {hit.get('matched')} res., pLDDT ≥ {hit['min_plddt']})"


def kinase_section(data):
    k = data["kinase"]
    arms = k["arms"]
    lines = ["## 4. The imatinib pocket of 1IEP against every human protein", "",
             "`3dgrep query <index> --structure 1IEP.cif --ligand STI`: the residues of ABL1 within reach of imatinib "
             "in the crystal structure 1IEP are the query. "
             + (f"The pocket 3dgrep takes is {len(arms['exact']['pocket'])} residues: `{', '.join(arms['exact']['pocket'])}`. "
                if "pocket" in arms.get("exact", {}) else "")
             + f"{k['kinases_modelled']} of the {k['proteins']} reviewed, modelled proteins belong to UniProt's "
             "protein kinase superfamily; those are counted as kinases below. A *protein hit* is a protein with at "
             "least one match; proteins are ranked by their best match. Times are the median of three runs after a "
             f"first one, {power_text(k['power'])}.", ""]
    rows = []
    for key, cell in arms.items():
        if "error" in cell:
            rows.append([cell["label"], cell["error"]] + ["-"] * 8)
            continue
        rows.append([cell["label"] + (" *" if cell.get("truncated") else ""), cell["proteins"], cell["kinases"],
                     pct(cell["kinases"], cell["proteins"]) if cell["proteins"] else "-",
                     cell["kinases_before_first_other"], dash(cell["kinases_in_top_50"]), dash(cell["kinases_in_top_100"]),
                     f"{sum(1 for hit in cell['targets'].values() if hit)} / {len(k['targets'])}",
                     f"{cell['process_ms']:.0f}", f"{cell['search_ms']:.0f}" if "search_ms" in cell else "-"])
    lines += table(["search", "proteins hit", "kinases", "share", "kinases before the first non-kinase",
                    "kinases in top 50", "in top 100", "known targets found", "process ms", "search ms"], rows)
    cut = [arms[key]["label"] for key in arms if arms[key].get("truncated")]
    if cut:
        lines += ["", "\\* " + " and ".join(cut) + ": the search stopped at its limit of 4,000,000 seeds before it had "
                  "looked at every structure, and says so on standard error. With residues matched by "
                  "physicochemical group, a pocket of this size produces more seeds than the limit across 20,550 "
                  "proteins, so what these rows show is an incomplete search, not a finding about kinases. This "
                  "was fixed after these tables were measured: see the Milestone 10B addendum at the end of the "
                  "summary."]
    lines += ["", "Rank of each kinase imatinib is known to bind (RMSD of its best match, residues matched, lowest "
              "pLDDT among them):", ""]
    shown = [key for key in arms if "error" not in arms[key]]
    lines += table(["gene"] + [arms[key]["label"] for key in shown],
                   [[gene] + [target_text(arms[key]["targets"].get(gene)) for key in shown] for gene in k["targets"]])
    for key in ("exact", "group"):
        cell = arms.get(key)
        if not cell or "error" in cell or not cell["top"]:
            continue
        lines += ["", f"The first 25 proteins of {cell['label']}:", ""]
        lines += table(["rank", "gene", "kinase", "RMSD Å", "residues matched", "lowest pLDDT", "family (UniProt)"],
                       [[i, hit["gene"], "yes" if hit["kinase"] else "no", num(hit["rmsd"]), hit["matched"], hit["min_plddt"],
                         (hit["family"] or "-")[:70]] for i, hit in enumerate(cell["top"][:25], start=1)])
        if cell.get("first_other"):
            other = cell["first_other"]
            lines += ["", f"First protein that is not a kinase: {other['gene']} at rank {other['rank']} "
                      f"({num(other['rmsd'])} Å, {other['matched']} residues, lowest pLDDT {other['min_plddt']}; "
                      f"{other['families'] or 'no family in UniProt'})."]
        rows = []
        for floor in (50, 70):
            kept_cell = cell.get(f"min_plddt_{floor}")
            if kept_cell:
                rows.append([f"only matches whose residues all have pLDDT ≥ {floor}", kept_cell["proteins"], kept_cell["kinases"],
                             pct(kept_cell["kinases"], kept_cell["proteins"]), kept_cell["kinases_before_first_other"],
                             f"{sum(1 for hit in kept_cell['targets'].values() if hit)} / {len(k['targets'])}"])
        if rows:
            lines += ["", f"{cell['label']}, with low-confidence matches removed afterwards:", ""]
            lines += table(["filter", "proteins hit", "kinases", "share", "kinases before the first non-kinase", "known targets found"],
                           [["none", cell["proteins"], cell["kinases"], pct(cell["kinases"], cell["proteins"]),
                             cell["kinases_before_first_other"],
                             f"{sum(1 for hit in cell['targets'].values() if hit)} / {len(k['targets'])}"]] + rows)
    lines.append("")
    return lines


ARM_NAMES = {"cacb": "`--atoms cacb`", "func": "`--atoms func`", "func_plddt": "`--atoms func --plddt-weight`",
             "func_min50": "`--atoms func`, pLDDT ≥ 50", "func_min70": "`--atoms func`, pLDDT ≥ 70",
             "func_plddt_min50": "`--atoms func --plddt-weight`, pLDDT ≥ 50",
             "func_floor50": "`--atoms func --min-plddt 50`", "auto_floor50": "`--partial auto --min-plddt 50`",
             "auto": "`--partial auto`", "auto_plddt": "`--partial auto --plddt-weight`",
             "auto_min50": "`--partial auto`, pLDDT ≥ 50", "auto_min70": "`--partial auto`, pLDDT ≥ 70",
             "folddisco": "Folddisco, default"}
STRICT = ["cacb", "func", "func_plddt", "func_floor50", "func_min50", "func_min70"]
LOOSE = ["auto", "auto_plddt", "auto_floor50", "auto_min50", "auto_min70", "folddisco"]


def arm_cell(arm):
    if arm is None:
        return "-"
    if "error" in arm:
        return "error"
    first = arm["first_fp"]
    return (f"{arm['tp']}/{arm['positives']} · {arm['fp']} ({arm['fp_below_50']}) · "
            f"{arm['roc1']:.2f} · {arm['precision_at_k']:.2f}"
            + (f" · {first['rank']}" if first else " · none"))


def totals(queries, names, key):
    """Sums and means of one arm over `names`."""
    cells = [queries[name]["arms"].get(key) for name in names]
    cells = [cell for cell in cells if cell and "error" not in cell]
    if not cells:
        return None
    scored = [cell for cell in cells if cell["positives"]]
    return {"queries": len(cells), "tp": sum(c["tp"] for c in cells), "positives": sum(c["positives"] for c in cells),
            "fp": sum(c["fp"] for c in cells), "fp_below_50": sum(c["fp_below_50"] for c in cells),
            "fp_below_70": sum(c["fp_below_70"] for c in cells),
            "tp_below_50": sum(c.get("tp_below_50", 0) for c in cells),
            "roc1": statistics.fmean(c["roc1"] for c in scored) if scored else None,
            "precision_at_k": statistics.fmean(c["precision_at_k"] for c in scored) if scored else None,
            "precision": (sum(c["tp"] for c in cells) / max(1, sum(c["tp"] + c["fp"] for c in cells)))}


def plddt_section(data):
    p = data["plddt"]
    queries, order = p["queries"], p["order"]
    lines = ["## 5. Confidence weighting on predicted structures", "",
             "The catalytic triad, the zinc finger (four ligands, and three of the four) and the reference site of "
             f"each of the 12 M-CSA families, searched against all {p['proteins']} reviewed, modelled human "
             "proteins. Every 3dgrep run uses the constants frozen in Milestone 9; `--atoms cacb`, `--atoms func` and "
             "`--atoms func --plddt-weight` require every query residue to be matched (`--partial strict`, the "
             "default), and the `--partial auto` runs are the calibrated partial mode. `--plddt-weight` gives a "
             "residue pair a weight between 0.25 (pLDDT ≤ 50) and 1 (pLDDT ≥ 95) in the superposition. The rows "
             "marked *pLDDT ≥ 50* and *≥ 70* are not separate searches: they are the hits of the run named, with "
             "every match dropped in which any matched residue has a lower pLDDT. Those two floors were named "
             "before any search. `--min-plddt 50` is the option added to 3dgrep after those rows were read, at the "
             "floor that lost no positive: residues of the indexed structures below the floor are never matched. "
             "It can differ from the filter applied afterwards in two ways: where a match is dropped, the search "
             "may find another match of the same protein on confident residues, and a partial match may leave the "
             "low-confidence residue out instead of being dropped.", "",
             "### How a hit is judged", "",
             "Fixed before the first search of the proteome, from UniProt alone:", "",
             "- **Positives** of a family: reviewed human proteins that carry the family's Pfam accession (the "
             "membership rule of the Milestone 8 corpus) and have an active site annotated (`ACT_SITE`).",
             "- **Neutral** (left out of the ranking): family members with no annotated active site (pseudo-enzymes "
             "and unannotated members: the residues may not be there to find), and members of the family UniProt "
             "puts the same motif in (trypsin and subtilisin for each other).",
             "- **Triad queries** (the 1SGT triad, and the trypsin family's three-residue reference site): a hit on a "
             "positive counts only on its annotated charge-relay residues; a hit on any other protein with an "
             "annotated charge-relay triad is neutral when it lies on that triad and a false positive when not.",
             "- **Zinc finger**: positives are the proteins with a C2H2-type zinc finger annotated, and a hit counts "
             "only inside one annotated finger; proteins with another kind of zinc finger, or the keyword `Zinc`, "
             "are neutral.",
             "- **Everything else is a false positive**, including every hit of a family with no human member.",
             "- A hit is **low-confidence** when the lowest pLDDT among the residues it matched is below 50.", "",
             "Cells: positives found / positives · false positives (of which low-confidence) · sensitivity up to "
             "the first false positive · precision at K (K = number of positives) · rank of the first false positive.", ""]
    for title, arms in (("Every query residue matched", STRICT), ("Partial matches allowed, and Folddisco", LOOSE)):
        rows = []
        for name in order:
            cell = queries[name]
            rows.append([name, cell["split"], cell["positives"]] + [arm_cell(cell["arms"].get(key)) for key in arms])
        lines += [f"**{title}**", ""]
        lines += table(["query", "split", "positives"] + [ARM_NAMES[key] for key in arms], rows)
        lines.append("")
    families = [name for name in order if queries[name]["kind"] == "family"]
    groups = [("the 3 motif queries", [name for name in order if queries[name]["kind"] == "motif"]),
              ("development families", [n for n in families if queries[n]["split"] == "development"]),
              ("held-out families", [n for n in families if queries[n]["split"] == "held out"]),
              ("all 12 families", families), ("all 15 queries", order)]
    lines += ["### Totals", "",
              "Sums over the queries of a group; the two means are over the queries of the group that have at "
              "least one positive (a family with no human member has no sensitivity to measure).", ""]
    for label, names in groups:
        rows = []
        for key in STRICT + ["func_plddt_min50"] + LOOSE:
            t = totals(queries, names, key)
            if t is None:
                continue
            rows.append([ARM_NAMES[key], f"{t['tp']} / {t['positives']}", t["fp"], t["fp_below_50"], t["fp_below_70"],
                         t["tp_below_50"], f"{t['precision']:.3f}", num(t["roc1"], 3), num(t["precision_at_k"], 3)])
        lines += [f"**{label[0].upper() + label[1:]}** ({len(names)})", ""]
        lines += table(["search", "positives found", "false positives", "of which pLDDT < 50", "pLDDT < 70",
                        "positives found on pLDDT < 50", "precision", "mean sensitivity to first FP", "mean precision at K"], rows)
        lines.append("")
    # What the weight changed, hit by hit.
    changed = []
    for name in order:
        a, b = queries[name]["arms"].get("func"), queries[name]["arms"].get("func_plddt")
        if not a or not b or "error" in a or "error" in b:
            continue
        if (a["tp"], a["fp"], a["roc1"], a["precision_at_k"]) != (b["tp"], b["fp"], b["roc1"], b["precision_at_k"]):
            changed.append(f"{name} ({a['tp']}/{a['fp']} → {b['tp']}/{b['fp']} positives/false positives, "
                           f"sensitivity to first FP {a['roc1']:.2f} → {b['roc1']:.2f})")
    lines += ["Queries where `--plddt-weight` changed the count of positives, of false positives, or either metric "
              "under `--atoms func`: " + ("; ".join(changed) if changed else "none") + ".", ""]
    unreviewed = sum((cell["arms"].get("func") or {}).get("unreviewed_matches", 0) for cell in queries.values())
    lines += [f"Matches on proteins UniProt has not reviewed, left out above: {unreviewed} over the 15 `--atoms func` runs.", ""]
    first = []
    for name in order:
        arm = queries[name]["arms"].get("func")
        if arm and "error" not in arm and arm["first_fp"]:
            f = arm["first_fp"]
            first.append([name, f["rank"], f["id"], f["kind"], num(f.get("rmsd")), f.get("min_plddt")])
    if first:
        lines += ["First false positive of each `--atoms func` run:", ""]
        lines += table(["query", "rank", "protein", "kind", "RMSD Å", "lowest pLDDT"], first)
        lines.append("")
    return lines


def write_report(data, path):
    lines = ["# 3dgrep on the whole human AlphaFold proteome", "",
             "Tables written by `python3 -I bench/run_human_proteome_bench.py`; the summary is written by hand and kept "
             "by the script. Raw numbers: `bench/human_results.json` (not tracked).", "", kept(path), ""]
    lines += corpus_section(data) + systems_section(data) + latency_section(data) + kinase_section(data) + plddt_section(data)
    lines += ["## 6. Commands", "", "Index:", ""]
    for row in data["systems"]["rows"]:
        lines.append(f"    {row['runs'][-1]['command']}")
    lines += ["", "Queries (one of each kind):", ""]
    for row in data["latency"]["rows"]:
        if "example" in row:
            lines.append(f"    {row['example']}")
    for cell in data["kinase"]["arms"].values():
        if "command" in cell:
            lines.append(f"    {cell['command']}")
    lines.append("")
    with open(path + ".part", "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    import os
    os.replace(path + ".part", path)
