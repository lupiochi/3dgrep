"""How a ranked list of matches is scored. Used by run_benchmark.py and run_folddisco_comparison.py,
so that 3dgrep, Folddisco and Foldseek are judged by one rule.

A *match* is (structure id, residues): the residues a tool says it matched, as a frozenset of
`CHAIN:NUMBER` strings, or None when the tool reports no residues (Foldseek aligns whole chains).
Matches arrive in the tool's own order, best first.

`truth` says what each structure is:

    positives   ids of the structures that hold the queried motif
    controls    ids of structures that hold a motif of the same kind in another arrangement and
                are expected not to match (the alpha/beta hydrolases, for the trypsin triad)
    neutral     ids that are neither right nor wrong for this query (a second family with the
                same catalytic motif); they are taken out of the ranking before it is scored
    sites       {id: [frozenset of CHAIN:NUMBER, ...]}: where the motif is in a structure, for
                the structures where that is known from something other than the tools

A match is judged like this:

    positive structure   true positive, unless its site is known and the match is elsewhere:
                         then it is a false positive ("off-site")
    control structure    false positive, unless the match is exactly on its known site: then it
                         is neutral (the tool found the real site of a look-alike; that is not
                         the answer asked for, and not a mistake either)
    neutral structure    neutral
    any other structure  false positive

Structure level: the first match of each structure, in the tool's order, stands for the
structure, and is judged as above. This is what `folddisco query --per-structure` prints and what
a Foldseek hit list becomes once several chains of one entry are merged.

Match level: every match is judged on its own.
"""

SITE_MIN = 2


def on_site(residues, sites):
    """True when `residues` lies within one of `sites` (and is at least two residues of it)."""
    if residues is None:
        return False
    return any(len(residues) >= min(SITE_MIN, len(site)) and residues <= site for site in sites)


def judge(sid, residues, truth):
    """'tp', 'neutral', or the kind of false positive: 'fp other', 'fp control', 'fp off-site'."""
    if sid in truth.get("neutral", ()):
        return "neutral"
    sites = truth.get("sites", {}).get(sid) or []
    if sid in truth["positives"]:
        if residues is not None and sites and not on_site(residues, sites):
            return "fp off-site"
        return "tp"
    if sid in truth.get("controls", ()):
        return "neutral" if on_site(residues, sites) else "fp control"
    return "fp other"


def per_structure(matches):
    """The first match of each structure, in order."""
    seen, out = set(), []
    for sid, residues in matches:
        if sid not in seen:
            seen.add(sid)
            out.append((sid, residues))
    return out


def rank_metrics(judged, positives):
    """`judged`: [(id, verdict)] best first, at most one per structure. Neutral entries are left
    out. ROC1 is the share of the positives ranked ahead of the first false positive."""
    ranked = [(sid, verdict) for sid, verdict in judged if verdict != "neutral"]
    n = len(positives)
    tp = sum(1 for _, verdict in ranked if verdict == "tp")
    fp = len(ranked) - tp
    precision = tp / len(ranked) if ranked else 0.0
    recall = tp / n if n else 0.0
    seen, precision_sum, before_first_fp, first_fp = 0, 0.0, None, None
    for rank, (sid, verdict) in enumerate(ranked, start=1):
        if verdict == "tp":
            seen += 1
            precision_sum += seen / rank
        elif first_fp is None:
            first_fp = {"id": sid, "rank": rank, "kind": verdict}
            before_first_fp = seen
    if before_first_fp is None:
        before_first_fp = tp
    return {
        "positives": n, "retrieved": len(ranked), "tp": tp, "fp": fp, "fn": n - tp,
        "neutral": [sid for sid, verdict in judged if verdict == "neutral"],
        "precision": precision, "recall": recall,
        "f1": (2 * precision * recall / (precision + recall)) if precision + recall > 0 else 0.0,
        "k": n,
        "precision_at_k": (sum(1 for _, verdict in ranked[:n] if verdict == "tp") / n) if n else 0.0,
        "average_precision": precision_sum / n if n else 0.0,
        "roc1": before_first_fp / n if n else 0.0,
        "tp_before_first_fp": before_first_fp,
        "first_fp": first_fp,
        "found": [sid for sid, verdict in ranked if verdict == "tp"],
        "wrong": [{"id": sid, "kind": verdict} for sid, verdict in ranked if verdict != "tp"],
    }


def structure_level(matches, truth):
    judged = [(sid, judge(sid, residues, truth)) for sid, residues in per_structure(matches)]
    return rank_metrics(judged, truth["positives"])


def match_level(matches, truth):
    """Counts over every match: how many are on a positive structure's site, how many of those
    are further matches of a structure already found (other chains of a homo-oligomer, a second
    site), and the false positives by kind."""
    out = {"matches": len(matches), "tp": 0, "tp_repeats": 0, "neutral": 0,
           "fp other": 0, "fp control": 0, "fp off-site": 0, "fp_list": []}
    found = set()
    first_fp_seen = False
    out["tp_before_first_fp"] = 0
    for rank, (sid, residues) in enumerate(matches, start=1):
        verdict = judge(sid, residues, truth)
        if verdict == "tp":
            out["tp"] += 1
            if sid in found:
                out["tp_repeats"] += 1
            found.add(sid)
            if not first_fp_seen:
                out["tp_before_first_fp"] += 1
        elif verdict == "neutral":
            out["neutral"] += 1
        else:
            out[verdict] += 1
            first_fp_seen = True
            out["fp_list"].append({"id": sid, "rank": rank, "kind": verdict,
                                   "residues": sorted(residues) if residues else None})
    out["fp"] = out["fp other"] + out["fp control"] + out["fp off-site"]
    judged = out["tp"] + out["fp"]
    out["precision"] = out["tp"] / judged if judged else 0.0
    out["structures_found"] = len(found)
    return out
